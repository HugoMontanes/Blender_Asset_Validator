import os
import re
from functools import partial
from pathlib import Path
from typing import List

import bpy
import numpy as np

from ..core.mesh_utils import read_array
from ..core.registry import register_check
from ..core.result import CheckResult, Severity

_ON_DISK_SOURCES = {"FILE", "TILED", "SEQUENCE", "MOVIE"}
_FEEDS = {"normal": "a Normal Map", "color": "a colour input", "data": "a data input"}


@register_check
def check_materials(objects: List[bpy.types.Object], config: dict) -> List[CheckResult]:
    results = []
    cfg = config.get("materials", {})
    require_material = cfg.get("require_material", True)
    check_textures = cfg.get("check_textures", True)

    for obj in objects:
        if not obj.material_slots:
            if require_material:
                results.append(CheckResult(
                    severity=Severity.ERROR,
                    message=f"'{obj.name}' has no material slots",
                    object_name=obj.name,
                    fix_hint="Select object → Properties > Material > New",
                    check_name="materials",
                ))
            continue

        slots = obj.material_slots
        # Counted on what exports: a Solidify's rim or a Geometry Nodes tree can be a slot's only user
        faces = obj.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.polygons
        if faces:  # a face's index past the last slot draws with the last slot
            used = np.bincount(np.minimum(read_array(faces, "material_index", dtype=np.int64), len(slots) - 1),
                               minlength=len(slots))
            unused = [f"'{slots[i].material.name}'" if slots[i].material else f"slot {i}" for i in np.flatnonzero(used == 0)]
            if unused:
                results.append(CheckResult(
                    severity=Severity.WARNING,
                    message=f"'{obj.name}' has {len(unused)} material slot(s) no face uses: {', '.join(unused[:5])}"
                            + (", ..." if len(unused) > 5 else ""),
                    object_name=obj.name,
                    fix_hint="Properties > Material > ⌄ > Remove Unused Slots",
                    check_name="materials",
                ))
            drawn = {slots[i].material for i in np.flatnonzero(used)} - {None}  # one material in two slots: one draw call
            budget = cfg.get("max_materials", 0)
            if budget and len(drawn) > budget:
                results.append(CheckResult(
                    severity=Severity.WARNING,
                    message=f"'{obj.name}' uses {len(drawn)} materials (each one a draw call), over the profile's {budget} "
                            "(materials.max_materials)",
                    object_name=obj.name,
                    fix_hint="Merge them into one texture set (an atlas or a trim sheet), or raise the budget for a hero asset",
                    check_name="materials",
                ))

        uses = {}  # image -> what its Color feeds, over every node of every slot: each image judged once
        wanted = config.get("naming", {}).get("prefixes", {}).get("material")
        for slot_idx, slot in enumerate(obj.material_slots):
            if slot.material is None:
                results.append(CheckResult(
                    severity=Severity.ERROR,
                    message=f"'{obj.name}' slot {slot_idx} is empty",
                    object_name=obj.name,
                    fix_hint="Assign a material or remove the empty slot",
                    check_name="materials",
                ))
                continue
            if wanted and not slot.material.name.startswith(tuple(wanted)) and slot.material not in [s.material for s in slots[:slot_idx]]:
                results.append(CheckResult(
                    severity=Severity.WARNING,
                    message=f"material '{slot.material.name}' (on '{obj.name}') has no {' or '.join(wanted)} prefix (naming.prefixes)",
                    object_name=obj.name,
                    fix_hint=f"Fix renames it {wanted[0]}{slot.material.name}",
                    check_name="materials",
                    fix=partial(_prefix_material, slot.material, tuple(wanted)),
                ))

            if not check_textures:
                continue

            mat = slot.material
            if not mat.use_nodes or mat.node_tree is None:
                continue

            for node in mat.node_tree.nodes:
                if node.type != "TEX_IMAGE":
                    continue

                if node.image is None:
                    results.append(CheckResult(
                        severity=Severity.WARNING,
                        message=f"'{mat.name}' (on '{obj.name}') has an Image Texture node with no image assigned",
                        object_name=obj.name,
                        fix_hint="Open an image in the Image Texture node",
                        check_name="materials",
                    ))
                    continue

                image = node.image
                uses.setdefault(image, set()).update(_image_use(node))
                if image.packed_file:
                    continue

                if image.source not in _ON_DISK_SOURCES or not image.filepath:
                    results.append(CheckResult(
                        severity=Severity.ERROR,
                        message=f"'{mat.name}' uses image '{image.name}' that has no file on disk",
                        object_name=obj.name,
                        fix_hint="Save the image to a file or pack it into the blend file",
                        check_name="materials",
                    ))
                    continue

                filepath = bpy.path.abspath(image.filepath, library=image.library)
                if image.source == "TILED":
                    # ponytail: checks the first UDIM tile only (and not the <UVTILE> token); per-tile check if missing tiles bite
                    filepath = filepath.replace("<UDIM>", str(image.tiles[0].number))
                texture_path = Path(filepath)
                if not texture_path.exists():
                    results.append(CheckResult(
                        severity=Severity.ERROR,
                        message=f"'{mat.name}' references a missing file: {texture_path.name}",
                        object_name=obj.name,
                        fix_hint="Relink the texture file or pack it into the blend file",
                        check_name="materials",
                    ))
        results += _texture_results(obj, uses, config)

    return results


def _texture_results(obj, uses: dict, config: dict) -> list:
    results = []
    max_size = config.get("materials", {}).get("max_texture_size", 0)
    prefix = config.get("naming", {}).get("prefixes", {}).get("texture")
    suffixes = config.get("naming", {}).get("texture_suffixes", {})
    def warn(message, hint, fix=None):
        results.append(CheckResult(severity=Severity.WARNING, message=f"'{obj.name}': {message}", object_name=obj.name,
                                   fix_hint=hint, check_name="materials", fix=fix))
    for image, kinds in uses.items():
        w, h = image.size
        if w and h and (w & (w - 1) or h & (h - 1)):
            warn(f"image '{image.name}' is {w}×{h}: a side that isn't a power of 2 gets no mipmaps or streaming"
                 " in the engine",
                 "Resize it to powers of 2 (e.g. 1024×1024 or 2048×1024) in an image editor")
        if max_size and max(w, h) > max_size:
            warn(f"image '{image.name}' is {w}×{h}, over the profile's {max_size} px (materials.max_texture_size)",
                 f"Export it at {max_size} px or less")
        name = _texture_name(image)
        if prefix and not name.startswith(tuple(prefix)):
            warn(f"texture '{name}' has no {' or '.join(prefix)} prefix (naming.prefixes)",
                 "Rename the image file (the engine names the texture after it) and relink it")
        kind = next(iter(kinds)) if len(kinds) == 1 else None  # both kinds, or a node group: not judged
        if suffixes.get(kind) and not name.upper().endswith(tuple(s.upper() for s in suffixes[kind])):
            warn(f"texture '{name}' feeds {_FEEDS[kind]}: its name should end in {' or '.join(suffixes[kind])} "
                 "(naming.texture_suffixes)", "Rename the image file and relink it")
        kinds = {"data" if k == "normal" else k for k in kinds}  # for its colour space a normal map is data
        space = image.colorspace_settings
        if kinds == {"data"} and not space.is_data:
            warn(f"image '{image.name}' feeds a data input (normal, roughness, mask) but its Color Space is {space.name}, "
                 "not Non-Color: it shades wrong", "Fix sets its Color Space to Non-Color",
                 partial(_set_colorspace, image, "Non-Color"))
        elif kinds == {"color"} and space.is_data:
            warn(f"image '{image.name}' feeds a colour input (Base Color, Emission) but its Color Space is {space.name}, "
                 "not sRGB: it looks washed out", "Fix sets its Color Space to sRGB",
                 partial(_set_colorspace, image, "sRGB"))
    return results


def _prefix_material(material, prefixes: tuple):
    if material.name.startswith(prefixes):  # one material on several objects: their Fixes after the first do nothing
        return None
    old, material.name = material.name, prefixes[0] + material.name
    return f"renamed material '{old}' to '{material.name}'"


def _set_colorspace(image, name: str) -> str:
    image.colorspace_settings.name = name
    return f"set image '{image.name}' to {name}"


def _texture_name(image) -> str:
    """The name the engine gives the texture: its file's, without the extension or a UDIM mark."""
    stem = os.path.splitext(bpy.path.basename(image.filepath or image.name))[0]
    return re.sub(r"\.(<UDIM>|<UVTILE>|\d{4})$", "", stem)


def _image_use(node) -> set:
    """What the Image Texture's Color feeds: "normal" (a Normal Map), "data" (a value or vector input), "color" (any
    other shader input), None (a node group: unknown)."""
    kinds, seen, todo = set(), set(), [node.outputs["Color"]]
    while todo:
        for link in todo.pop().links:
            to, socket = link.to_node, link.to_socket
            if to.type == "GROUP":
                kinds.add(None)
            elif to.type == "NORMAL_MAP":
                kinds.add("normal")
            elif socket.type in ("VALUE", "VECTOR"):
                kinds.add("data")
            elif any(o.type == "SHADER" for o in to.outputs):
                kinds.add("color")
            elif to.name not in seen:  # Mix, Hue/Saturation, Separate Color, Reroute: follow what it feeds
                seen.add(to.name)
                todo += list(to.outputs)
    return kinds

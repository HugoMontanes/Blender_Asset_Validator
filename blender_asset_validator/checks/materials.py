from functools import partial
from pathlib import Path
from typing import List

import bpy
import numpy as np

from ..core.mesh_utils import read_array
from ..core.registry import register_check
from ..core.result import CheckResult, Severity

_ON_DISK_SOURCES = {"FILE", "TILED", "SEQUENCE", "MOVIE"}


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

        uses = {}  # image -> what its Color feeds, over every node of every slot: each image judged once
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
        results += _texture_results(obj, uses, cfg.get("max_texture_size", 0))

    return results


def _texture_results(obj, uses: dict, max_size: int) -> list:
    results = []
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
        space = image.colorspace_settings  # both kinds, or a node group: not judged
        if kinds == {"data"} and not space.is_data:
            warn(f"image '{image.name}' feeds a data input (normal, roughness, mask) but its Color Space is {space.name}, "
                 "not Non-Color: it shades wrong", "Fix sets its Color Space to Non-Color",
                 partial(_set_colorspace, image, "Non-Color"))
        elif kinds == {"color"} and space.is_data:
            warn(f"image '{image.name}' feeds a colour input (Base Color, Emission) but its Color Space is {space.name}, "
                 "not sRGB: it looks washed out", "Fix sets its Color Space to sRGB",
                 partial(_set_colorspace, image, "sRGB"))
    return results


def _set_colorspace(image, name: str) -> str:
    image.colorspace_settings.name = name
    return f"set image '{image.name}' to {name}"


def _image_use(node) -> set:
    """What the Image Texture's Color feeds: "data" (a value or vector input, also past a Normal Map), "color" (any
    other shader input), None (a node group: unknown)."""
    kinds, seen, todo = set(), set(), [node.outputs["Color"]]
    while todo:
        for link in todo.pop().links:
            to, socket = link.to_node, link.to_socket
            if to.type == "GROUP":
                kinds.add(None)
            elif socket.type in ("VALUE", "VECTOR"):
                kinds.add("data")
            elif any(o.type == "SHADER" for o in to.outputs):
                kinds.add("color")
            elif to.name not in seen:  # Mix, Hue/Saturation, Separate Color, Normal Map, Reroute: follow what it feeds
                seen.add(to.name)
                todo += list(to.outputs)
    return kinds

import re
from functools import partial
from typing import List

import bmesh
import bpy

from ..core.registry import register_check
from ..core.result import CheckResult, Severity
from ..operations.lod import lods_of
from ..core.roles import LOD_MARKER, bake_base, collision_owner, collisions_of, high_owner, highs_of, renamed_collision, role


@register_check
def check_naming(objects: List[bpy.types.Object], config: dict) -> List[CheckResult]:
    results = []
    pattern = config.get("naming", {}).get("pattern", r"^[A-Z][a-zA-Z0-9_]+$")
    description = config.get("naming", {}).get("description", pattern)
    compiled = re.compile(pattern)

    for obj in objects:
        name = obj.name if compiled.match(obj.name) else _sanitized(obj.name)
        if not compiled.match(obj.name):
            results.append(CheckResult(
                severity=Severity.ERROR,
                message=f"'{obj.name}' violates naming convention",
                object_name=obj.name,
                fix_hint=f"Rename to match: {description}",
                check_name="naming",
                fix=partial(_rename_object, obj, name, config) if compiled.match(name) else None,
            ))

        if obj.data and not compiled.match(obj.data.name):
            results.append(CheckResult(
                severity=Severity.WARNING,
                message=f"Mesh data '{obj.data.name}' on '{obj.name}' violates naming convention",
                object_name=obj.name,
                fix_hint=f"Rename mesh data to match: {description}",
                check_name="naming",
                fix=partial(_rename_data, obj, compiled) if compiled.match(name) else None,
            ))

        prefixes = config.get("naming", {}).get("prefixes", {})
        kind = "skeletal_mesh" if obj.find_armature() else "static_mesh"
        wanted = prefixes.get(kind)
        if wanted and role(obj, config) == "asset" and not obj.name.startswith(tuple(wanted)):  # a LOD carries its asset's
            results.append(CheckResult(
                severity=Severity.WARNING,
                message=f"'{obj.name}' has no {wanted[0]} prefix ({kind.replace('_', ' ')}, naming.prefixes)",
                object_name=obj.name,
                fix_hint=f"Fix renames it {wanted[0]}..., with its collisions, LODs and high-poly meshes",
                check_name="naming",
                fix=partial(_add_prefix, obj, wanted[0], prefixes, config),
            ))

    return results


def _add_prefix(obj, prefix: str, prefixes: dict, config: dict) -> str:
    """Read at Fix time, after the name Fix may have run: a mesh prefix of the other kind is swapped, not stacked."""
    others = [p for kind in ("static_mesh", "skeletal_mesh") for p in prefixes.get(kind, [])]
    bare = next((obj.name[len(p):] for p in others if obj.name.startswith(p)), obj.name)
    return _rename_object(obj, prefix + bare, config)


def _sanitized(name: str) -> str:
    """An import name brought to the default pattern: body_panel.001 -> Body_panel_001. Only separators
    change: other characters stay, so the pattern refuses the name rather than losing letters."""
    name = re.sub(r"[\s.\-]+", "_", name).strip("_")
    return name[:1].upper() + name[1:]


def _free(name: str, taken) -> str:
    candidate, n = name, 2
    while candidate in taken:
        candidate, n = f"{name}_{n}", n + 1
    return candidate


def _rename_object(obj, name: str, config: dict) -> str:
    """The collisions, highs and hand-made LODs named after obj follow it, or they'd lose their asset."""
    old, old_base = obj.name, bake_base(obj, config)
    followers = [(c, None) for c in collisions_of(obj, config)] + [(h, old_base) for h in highs_of(obj, config)]
    lods = [lod for lod in lods_of(obj) if not lod.get(LOD_MARKER)]  # generated ones point at obj, whatever its name
    obj.name = _free(name, bpy.data.objects)
    for other, base in followers:
        other.name = (bake_base(obj, config) + other.name[len(base):] if base is not None
                      else renamed_collision(other, obj.name, config))
    for lod in lods:
        lod.name = obj.name + lod.name[len(old):]
    moved = len(followers) + len(lods)
    return f"renamed '{old}' to '{obj.name}'" + (f" and {moved} object(s) named after it" if moved else "")


def _rename_data(obj, compiled) -> str:
    """After obj's own Fix in the same Fix All, it takes the new name; else the one that Fix would give."""
    old = obj.data.name
    name = obj.name if compiled.match(obj.name) else _sanitized(obj.name)
    obj.data.name = _free(name, {m.name for m in bpy.data.meshes if m != obj.data})
    return f"renamed mesh data '{old}' to '{obj.data.name}'"


@register_check(roles=("collision",))
def check_collisions(objects: List[bpy.types.Object], config: dict) -> List[CheckResult]:
    """A collision is exported with the mesh its name points at; with no such
    mesh it's left out, and engines skip a misnamed one without a word."""
    results = []
    for obj in objects:
        owner = collision_owner(obj, config)
        target = bpy.context.scene.objects.get(owner)
        if target is None or target.type != "MESH":
            results.append(CheckResult(
                severity=Severity.WARNING,
                message=f"Collision '{obj.name}' is named after '{owner}', but the scene has no mesh called that: it won't be exported",
                object_name=obj.name,
                fix_hint=f"Rename it after its mesh (pattern: {config.get('roles', {}).get('collision')})",
                check_name="collisions",
            ))
        empty = _concave_share(obj.data)
        if empty > 0.01:
            results.append(CheckResult(
                severity=Severity.WARNING,
                message=f"Collision '{obj.name}' is concave ({empty:.0%} of its convex hull is empty): Unreal collides "
                        "with the hull, so things stop in mid-air over the dents",
                object_name=obj.name,
                fix_hint="Split it into convex pieces, one UCX_ mesh each (UCX_Name_01, UCX_Name_02...)",
                check_name="collisions",
            ))
    return results


def _concave_share(mesh: bpy.types.Mesh) -> float:
    """How much of the convex hull a closed mesh leaves empty (0 = convex); 0 for an open one, which has no volume."""
    bm = bmesh.new()
    bm.from_mesh(mesh)
    hull = bmesh.new()
    try:
        if not bm.faces or not all(e.is_manifold for e in bm.edges):
            return 0.0
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])  # a flipped face would subtract its share of the volume
        volume = abs(bm.calc_volume())
        for v in bm.verts:
            hull.verts.new(v.co)
        bmesh.ops.convex_hull(hull, input=hull.verts[:])
        hull_volume = abs(hull.calc_volume())
        return 1 - volume / hull_volume if hull_volume > 0 else 0.0
    finally:
        bm.free()
        hull.free()


@register_check(roles=("socket",))
def check_sockets(objects: List[bpy.types.Object], config: dict) -> List[CheckResult]:
    """A socket rides in its parent asset's file: with no asset above it, no export has it."""
    return [CheckResult(
        severity=Severity.WARNING,
        message=f"Socket '{obj.name}' isn't parented to an asset: no export includes it",
        object_name=obj.name,
        fix_hint="Parent it to its mesh: select the socket, then the mesh, Ctrl+P > Object (Keep Transform)",
        check_name="sockets",
    ) for obj in objects if not (obj.parent and obj.parent.type == "MESH" and role(obj.parent, config) == "asset")]


@register_check(roles=("high",))
def check_bake_pairs(objects: List[bpy.types.Object], config: dict) -> List[CheckResult]:
    """A high-poly mesh skips the checks and the export; with no low to bake onto it's
    a typo, or an asset whose name happens to end in the suffix."""
    results = []
    cfg = config.get("bake", {})
    low_suffix, high_suffix = cfg.get("low_suffix", "_low"), cfg.get("high_suffix", "_high")
    for obj in objects:
        base = high_owner(obj.name, config)
        # The lows highs_of pairs it with: Chair_low_high goes with Chair_low_low, not with Chair_low
        names = (base + low_suffix,) if not low_suffix or base.endswith(low_suffix) else (base, base + low_suffix)
        lows = [o for o in map(bpy.context.scene.objects.get, names)
                if o is not None and o.type == "MESH" and role(o, config) == "asset"]
        if len(lows) > 1:
            results.append(CheckResult(
                severity=Severity.WARNING,
                message=f"'{obj.name}' bakes onto both '{base}' and '{base}{low_suffix}': they'd share the "
                        f"normal map {base}_N, and Export Bake Pairs can't name both {base}{low_suffix}",
                object_name=obj.name,
                fix_hint="Rename one of the two low-poly meshes",
                check_name="bake_pairs",
            ))
        elif not lows:
            results.append(CheckResult(
                severity=Severity.WARNING,
                message=f"'{obj.name}' is a high-poly mesh (its name has {high_suffix}), but there's no "
                        f"{' or '.join(repr(n) for n in names)} to bake onto: it won't be checked or exported",
                object_name=obj.name,
                fix_hint=f"Rename it after its low-poly, or drop {high_suffix} from the name if it's an asset",
                check_name="bake_pairs",
            ))
    return results

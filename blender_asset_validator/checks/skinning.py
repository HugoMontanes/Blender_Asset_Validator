from functools import partial
from typing import List

import bpy

from ..core.mesh_utils import select_in_edit_mode
from ..core.registry import register_check
from ..core.result import CheckResult, Severity

_KEEP_GROUPS = {"uv_importance"}  # Auto Unwrap's weights
# Above the Armature these write the weights it gets; a Solidify or Subdivision only carries obj's along
_WEIGHT_WRITERS = {"DATA_TRANSFER", "MIRROR", "VERTEX_WEIGHT_EDIT", "VERTEX_WEIGHT_MIX", "VERTEX_WEIGHT_PROXIMITY", "NODES"}


def _skinning(m) -> bool:
    return m.type == "ARMATURE" and m.object is not None and m.object.type == "ARMATURE" and m.use_vertex_groups


def _bones(obj, config):
    """(names of the bones that export, all bone names) of the Armatures that deform obj by vertex groups, or None.
    The FBX carries the weights of bones that don't deform in Blender too, unless use_armature_deform_only."""
    rigs = [m.object for m in obj.modifiers if _skinning(m)]
    if not rigs:
        return None
    export = config.get("export", {})
    deform_only = export.get("use_armature_deform_only", False) and export.get("format", "fbx") == "fbx"
    bones = [b for rig in rigs for b in rig.data.bones]
    return {b.name for b in bones if b.use_deform or not deform_only}, {b.name for b in bones}


def _read_elsewhere(obj) -> set:
    """Vertex groups something besides the skin reads: modifiers (Cloth and Soft Body in their settings), shape keys, particle systems."""
    # ponytail: Geometry Nodes inputs name their attributes elsewhere; add them if a rig with GN shows up
    keys = obj.data.shape_keys.key_blocks if obj.data.shape_keys else ()
    nested = [getattr(m, attr) for m in obj.modifiers for attr in ("settings", "collision_settings") if getattr(m, attr, None) is not None]
    return _KEEP_GROUPS | {getattr(owner, p.identifier) for owner in (*obj.modifiers, *nested, *keys, *obj.particle_systems)
                           for p in owner.bl_rna.properties if "vertex_group" in p.identifier and p.type == "STRING"}


def _weights_of(obj, read):
    """read(vertices) on the weights the Armature receives: obj's own, or, with modifiers above the Armature
    (a Data Transfer filling the groups, a Mirror), the mesh those give. (result, evaluated?)."""
    first = next(i for i, m in enumerate(obj.modifiers) if _skinning(m))
    if not any(m.show_viewport and m.type in _WEIGHT_WRITERS for m in obj.modifiers[:first]):
        return read(obj.data.vertices), False
    off = [m for m in obj.modifiers[first:] if m.show_viewport]
    for m in off:
        m.show_viewport = False
    try:
        evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        try:
            return read(evaluated.to_mesh().vertices), True
        finally:
            evaluated.to_mesh_clear()
    finally:
        for m in off:
            m.show_viewport = True


def _skin(obj, deform_bones, vertices):
    """(vertex -> its exported-bone weights > 0, sorted largest first; indices of the groups holding any weight > 0)."""
    deform = {g.index for g in obj.vertex_groups if g.name in deform_bones}
    skin, weighted = {}, set()
    for v in vertices:
        ws = []
        for g in v.groups:
            if g.weight > 0:
                weighted.add(g.group)
                if g.group in deform:
                    ws.append((g.weight, g.group))
        skin[v.index] = sorted(ws, reverse=True)
    return skin, weighted


def _stray_groups(obj, bones, weighted) -> dict:
    """Group name -> why it deforms nothing: weights under a name no bone has, or an exported bone's empty group."""
    exported, all_bones = bones
    kept = _read_elsewhere(obj)
    stray = {}
    for g in obj.vertex_groups:
        if g.name in kept:
            continue
        if g.name not in all_bones and g.index in weighted:
            stray[g.name] = "weights, but no bone of that name: misspelt?"
        elif g.name in exported and g.index not in weighted:
            stray[g.name] = "a bone's group with no weights"
    return stray


def _vertices(n: int) -> str:
    return f"{n:,} vert{'ex' if n == 1 else 'ices'}"


def fix_influences(obj, config) -> str:
    if _bones(obj, config) is None:
        return f"'{obj.name}' has no Armature deforming it"
    limit = config.get("skinning", {}).get("max_influences", 4)
    return f"'{obj.name}': kept the {limit} largest bone weights on {_vertices(limit_influences(obj, config))}"


def limit_influences(obj, config) -> int:
    """Each vertex over the limit keeps its largest deforming weights, normalized to 1; the rest are left alone.
    How many vertices were cut. Reads obj's own weights: Fix is only offered when the Armature gets those."""
    limit = config.get("skinning", {}).get("max_influences", 4)
    bones = _bones(obj, config)
    if bones is None:
        return 0
    skin, _ = _skin(obj, bones[0], obj.data.vertices)
    fixed = 0
    for v, ws in skin.items():
        if len(ws) <= limit:
            continue
        total = sum(w for w, _ in ws[:limit])
        for _, group in ws[limit:]:
            obj.vertex_groups[group].remove([v])
        for w, group in ws[:limit]:
            obj.vertex_groups[group].add([v], w / total, "REPLACE")
        fixed += 1
    return fixed


def fix_stray_groups(obj, config) -> str:
    bones = _bones(obj, config)
    stray = _stray_groups(obj, bones, _weights_of(obj, lambda vs: _skin(obj, bones[0], vs))[0][1]) if bones else {}
    for name in stray:
        obj.vertex_groups.remove(obj.vertex_groups[name])
    return f"'{obj.name}': removed vertex group(s) {', '.join(map(repr, stray))}" if stray else f"'{obj.name}': nothing to remove"


@register_check
def check_skin_weights(objects: List[bpy.types.Object], config: dict) -> List[CheckResult]:
    """On meshes an Armature deforms: more bone influences than the engine keeps, vertices no bone moves,
    and vertex groups that deform nothing. Blender, the engines and the glTF exporter normalize on their own."""
    results = []
    limit = config.get("skinning", {}).get("max_influences", 4)
    for obj in objects:
        bones = _bones(obj, config)
        if bones is None:
            continue
        (skin, weighted), evaluated = _weights_of(obj, lambda vs: _skin(obj, bones[0], vs))
        # Weights a modifier makes: their vertices may not be obj's, and editing obj's wouldn't change them
        where = " (as the modifiers above its Armature leave them)" if evaluated else ""
        over = [v for v, ws in skin.items() if len(ws) > limit]
        bare = [v for v, ws in skin.items() if not ws]
        if over:
            results.append(CheckResult(
                severity=Severity.WARNING,
                message=f"'{obj.name}': {_vertices(len(over))} with more than {limit} bone influences{where} "
                        f"(up to {max(len(skin[v]) for v in over)}): the engine drops the smallest and the deformation changes",
                object_name=obj.name,
                fix_hint=f"Fix keeps each one's {limit} largest weights, normalized; by hand: Weight Paint > Weights > Limit Total"
                         if not evaluated else "Limit the weights where they come from (the Data Transfer source, the mirrored side)",
                check_name="skin_weights",
                fix=None if evaluated else partial(fix_influences, obj, config),
                select=None if evaluated else partial(select_in_edit_mode, obj, "VERT", over),
            ))
        if bare:
            results.append(CheckResult(
                severity=Severity.WARNING,
                message=f"'{obj.name}': {_vertices(len(bare))} with no bone weight{where}: they don't follow the skeleton",
                object_name=obj.name,
                fix_hint="Show selects them; paint them onto the bones that should carry them",
                check_name="skin_weights",
                select=None if evaluated else partial(select_in_edit_mode, obj, "VERT", bare),
            ))
        stray = _stray_groups(obj, bones, weighted)
        if stray:
            results.append(CheckResult(
                severity=Severity.WARNING,
                message=f"'{obj.name}': vertex group(s) that deform nothing: " + "; ".join(f"'{n}' ({why})" for n, why in stray.items()),
                object_name=obj.name,
                fix_hint="Fix removes them; a misspelt bone's group: rename it to the bone instead",
                check_name="skin_weights",
                fix=partial(fix_stray_groups, obj, config),
            ))
    return results

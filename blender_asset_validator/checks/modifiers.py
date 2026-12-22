import re
from typing import List

import bpy

from ..core.registry import get_checks, register_check
from ..core.result import CheckResult, Severity
from .geometry import modifiers_off

# The checks that read obj.data; polycount, ngons and shading already read what exports
_MESH_CHECKS = ("check_degenerate_faces", "check_normals", "check_manifold", "check_materials", "check_topology",
                "check_quad_planarity", "check_uvs", "check_uv_layout", "check_lightmap_uv")
# Left out: Prep's and bake's own (a Bevel ending on an unbevelled edge leaves planar ngons and poles, a
# Triangulate triangles: not damage), and the Armature, whose rest mesh exports with the skin, not the pose
_OWN = ("BEVEL", "TRIANGULATE", "WEIGHTED_NORMAL", "ARMATURE")
_COPIES = ("ARRAY", "MIRROR")  # only repeat the mesh: obj.data's own findings come back with bigger counts


@register_check
def check_modifiers(objects: List[bpy.types.Object], config: dict) -> List[CheckResult]:
    """The mesh checks on what exports, for an object with modifiers; reported only where they find what
    obj.data doesn't show. No Fix or selection: both work on obj.data, the modifiers make the problem."""
    results = []
    checks = [c for c in get_checks() if c.__name__ in _MESH_CHECKS]
    for obj in objects:
        stack = [m for m in obj.modifiers if m.show_viewport and m.type not in _OWN]
        if not stack:
            continue
        counts = any(m.type not in _COPIES for m in stack)
        seen = {_key(r, counts) for r in _run(checks, obj, config)}
        # The evaluated object, not a baked copy: its data is the exported mesh, its material slots and name are
        # obj's, and no ID is made (each new ID rebuilds the scene graph). The modifiers stay off while it's read
        with modifiers_off(obj, _OWN):
            exported = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
            found = [r for r in _run(checks, exported, config) if _key(r, counts) not in seen]
        names, quoted = ", ".join(m.name for m in stack), f"'{obj.name}'"
        results += [CheckResult(
            severity=r.severity,
            message=f"'{obj.name}' as exported ({names}): {r.message.replace(quoted, '', 1).lstrip(': ')}",
            object_name=obj.name,
            fix_hint=f"The modifiers make it ({r.check_name}): adjust them, or apply them and use that check's Fix",
            check_name="modifiers",
        ) for r in found]
    return results


def _run(checks, obj, config) -> list:
    return [r for c in checks for r in c([obj], config) if r.severity != Severity.INFO]


def _key(result: CheckResult, counts: bool) -> tuple:
    """Without the counts when the stack only repeats the mesh: an Array tripling a warning adds nothing."""
    return result.check_name, result.severity, result.message if counts else re.sub(r"\d+", "#", result.message)

import re
from typing import List

import bpy
import numpy as np

from ..core.mesh_utils import modifiers_off, read_array
from ..core.registry import found as found_now, get_checks, register_check
from ..core.result import CheckResult, Severity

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
    obj.data doesn't show, with no Fix or selection (both work on obj.data); and a Mirror left open (_open_mirrors)."""
    results = []
    checks = [c for c in get_checks() if c.__name__ in _MESH_CHECKS]
    for obj in objects:
        stack = [m for m in obj.modifiers if m.show_viewport and m.type not in _OWN]
        if not stack:
            continue
        results += _open_mirrors(obj, stack)
        counts = any(m.type not in _COPIES for m in stack)
        seen = {_key(r, counts) for r in _run(checks, obj, config, reuse=True)}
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


def _open_mirrors(obj, stack) -> list:
    """A Mirror with Merge off doubles the vertices on its plane: the exported mesh is open down the middle.
    ponytail: reads obj.data, not the mesh the modifiers before the Mirror make, and skips a mirror object."""
    results = []
    for m in (m for m in stack if m.type == "MIRROR" and not m.use_mirror_merge and m.mirror_object is None):
        axes = [i for i in range(3) if m.use_axis[i]]
        co = read_array(obj.data.vertices, "co", 3, np.float64)[:, axes]
        on_plane = int((np.abs(co) <= m.merge_threshold).any(axis=1).sum())
        if on_plane:
            def merge(m=m):
                m.use_mirror_merge = True
                return f"turned on Merge in '{m.name}'"
            results.append(CheckResult(
                severity=Severity.WARNING,
                message=f"'{obj.name}': Mirror '{m.name}' has Merge off, so its {on_plane} vertex(es) on the mirror plane "
                        "are doubled and the exported mesh is open down the middle",
                object_name=obj.name,
                fix_hint="Fix turns on Merge in the Mirror modifier",
                check_name="modifiers",
                fix=merge,
            ))
    return results


def _run(checks, obj, config, reuse=False) -> list:
    """reuse: what this validation's checks already found on obj, where they ran (a guided step may skip them)."""
    def results(check):
        key = (check.__name__, obj.session_uid)
        return found_now[key] if reuse and key in found_now else check([obj], config)
    return [r for c in checks for r in results(c) if r.severity != Severity.INFO]


def _key(result: CheckResult, counts: bool) -> tuple:
    """Without the counts when the stack only repeats the mesh: an Array tripling a warning adds nothing."""
    return result.check_name, result.severity, result.message if counts else re.sub(r"\d+", "#", result.message)

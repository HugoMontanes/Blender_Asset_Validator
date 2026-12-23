from functools import partial
from typing import List, Optional

import bpy
import numpy as np
from mathutils import Matrix

from ..core.mesh_utils import read_array
from ..core.registry import register_check
from ..core.result import CheckResult, Severity
from ..core.roles import role
from ..operations.lod import lods_of


@register_check(roles=("asset",))
def check_pivot(objects: List[bpy.types.Object], config: dict) -> List[CheckResult]:
    """The origin further from the bounding box than the object's largest side: the engine places,
    rotates and scales it around a point off the asset (a pivot at its base or a corner is fine)."""
    results = []
    for obj in objects:
        corners = np.array(obj.bound_box)  # object space: the origin is (0, 0, 0)
        gap = float(np.linalg.norm(np.maximum(np.maximum(corners.min(0), -corners.max(0)), 0) * np.abs(obj.scale)))
        size = max(obj.dimensions)
        if gap > size:
            results.append(CheckResult(
                severity=Severity.WARNING,
                message=f"'{obj.name}' has its origin {gap:.3g} m from its geometry ({size:.3g} m across): "
                        "the engine places and rotates it around that point",
                object_name=obj.name,
                fix_hint="Object > Set Origin > Origin to Geometry (or to the 3D cursor at its base), then Alt+G: "
                         "the asset moves to the world origin and its location stays applied",
                check_name="pivot",
            ))
    return results


@register_check(roles=("asset", "lod", "collision"), whole_set=True)  # a collision must sit where its mesh does; parents in the set
def check_transforms(objects: List[bpy.types.Object], config: dict) -> List[CheckResult]:
    results = []
    cfg = config.get("transforms", {})
    loc_thr = cfg.get("location_threshold", 0.001)
    rot_thr = cfg.get("rotation_threshold", 0.001)
    sca_thr = cfg.get("scale_threshold", 0.001)
    one_file_each = config.get("export", {}).get("individual_files", True)
    lod_groups = config.get("lod", {}).get("export_target", "none") == "unreal"

    for obj in objects:
        # LODs and collisions ride in their asset's file. Any other parent link survives only in one
        # shared file that holds the parent too, and not where an Unreal LOD group takes its place
        why = None
        if obj.parent is not None and role(obj, config) == "asset":
            if one_file_each:
                why = "each asset goes to its own file"
            elif obj.parent not in objects:
                why = f"'{obj.parent.name}' isn't exported with it"
            elif lod_groups and lods_of(obj):
                why = "its Unreal LOD group takes the parent's place"
        if why:
            results.append(CheckResult(
                severity=Severity.WARNING,
                message=f"'{obj.name}' is parented to '{obj.parent.name}', but the export drops that link: {why}",
                object_name=obj.name,
                fix_hint="Join the parts into one mesh (Ctrl+J) or Clear Parent and Keep Transform (Alt+P); "
                         "or accept this and rebuild the hierarchy in the engine",
                check_name="transforms",
            ))

        if cfg.get("check_location", True):
            loc = obj.location
            if not all(abs(v) <= loc_thr for v in loc):  # written so a NaN counts as unapplied
                rounded = tuple(round(v, 4) for v in loc)
                results.append(CheckResult(
                    severity=Severity.ERROR,
                    message=f"'{obj.name}' has unapplied location {rounded}",
                    object_name=obj.name,
                    fix_hint="Object > Apply > Location  (Ctrl+A → Location)",
                    check_name="transforms",
                ))

        fix = partial(_apply_transforms, obj, rot_thr) if obj.parent is None and _fixable(obj) else None
        if cfg.get("check_rotation", True) and _rotated(obj, rot_thr):
            results.append(CheckResult(
                severity=Severity.ERROR,
                message=f"'{obj.name}' has unapplied rotation",
                object_name=obj.name,
                fix_hint="Object > Apply > Rotation  (Ctrl+A → Rotation)" if obj.parent is None else
                         "A child's rotation is usually the pivot of a moving part: keep it and rebuild the hierarchy "
                         "in the engine, or apply it (Ctrl+A → Rotation) if the part doesn't move",
                check_name="transforms",
                fix=fix,
            ))

        if cfg.get("check_scale", True):
            scale = obj.scale
            if not all(abs(v - 1.0) <= sca_thr for v in scale):
                rounded = tuple(round(v, 4) for v in scale)
                results.append(CheckResult(
                    severity=Severity.ERROR,
                    message=f"'{obj.name}' has unapplied scale {rounded}",
                    object_name=obj.name,
                    fix_hint="Object > Apply > Scale  (Ctrl+A → Scale)",
                    check_name="transforms",
                    fix=fix,
                ))

    return results


def _rotated(obj, thr) -> bool:
    if obj.rotation_mode == "QUATERNION":
        q = obj.rotation_quaternion
        return not (abs(q.w - 1.0) <= thr and all(abs(v) <= thr for v in (q.x, q.y, q.z)))
    if obj.rotation_mode == "AXIS_ANGLE":
        return not abs(obj.rotation_axis_angle[0]) <= thr
    return not all(abs(v) <= thr for v in obj.rotation_euler)


def _fixable(obj) -> bool:
    """Apply refuses a mesh other objects share or linked data (raising), and an animation or driver would put
    the transform back on the baked mesh."""
    ad = obj.animation_data
    return (obj.type == "MESH" and obj.data.users == 1 and obj.is_editable and obj.data.is_editable
            and not (ad and (ad.action or ad.drivers or ad.nla_tracks)))


def _apply_transforms(obj, rot_thr) -> Optional[str]:
    """Fix for a root's rotation and scale; Apply keeps its children in place by handing them both. A child with
    no rotation of its own shared the root's axes, so its inherited one is applied too; a rotated one is a pivot."""
    if obj.matrix_basis.to_3x3() == Matrix.Identity(3):
        return None  # Fix All calls it again for the scale result
    descendants = obj.children_recursive  # parents first: applying one hands its transform to its own children
    unrotated = {child for child in descendants if not _rotated(child, rot_thr)}
    _apply(obj, rotation=True)
    children = sum(_apply(child, rotation=child in unrotated) for child in descendants if _fixable(child))
    lods = sum(_apply(lod, rotation=True) for lod in lods_of(obj) if _fixable(lod))  # copies of its transform: left, they block the export
    extra = [f"{n} {what}" for n, what in ((children, "child(ren)"), (lods, "LOD(s)")) if n]
    return f"applied the rotation and scale of '{obj.name}'" + (f" and of {' and '.join(extra)}" if extra else "")


def _apply(obj, rotation: bool) -> bool:
    baked = obj.matrix_basis.to_3x3() if rotation else Matrix.Diagonal(obj.scale)
    if baked == Matrix.Identity(3):
        return False
    mesh = obj.data
    custom = mesh.has_custom_normals
    if custom:  # under a negative scale Apply reads them in the flipped corners' space (measured: 0 of 24 kept)
        normals = read_array(mesh.corner_normals, "vector", 3) @ np.array(baked.inverted_safe())
        normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-12)  # unnormalized, the setter skews them (0.6 came back 0.707)
        old = _corner_keys(mesh)
    with bpy.context.temp_override(object=obj, active_object=obj, selected_objects=[obj], selected_editable_objects=[obj]):
        bpy.ops.object.transform_apply(location=False, rotation=rotation, scale=True)
    if custom:
        order = np.argsort(old)
        mesh.normals_split_custom_set(normals[order[np.searchsorted(old[order], _corner_keys(mesh))]].tolist())
    return True


def _corner_keys(mesh) -> np.ndarray:
    """One key per corner, its face and vertex: the flip under a negative scale reorders corners inside a face."""
    face = np.repeat(np.arange(len(mesh.polygons)), read_array(mesh.polygons, "loop_total", dtype=np.int64))
    return face * len(mesh.vertices) + read_array(mesh.loops, "vertex_index", dtype=np.int64)

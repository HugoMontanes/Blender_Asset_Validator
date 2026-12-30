import math
import re
from functools import partial
from typing import List

import bpy
import numpy as np

from ..core.mesh_utils import evaluated_triangle_count, invalid_mesh, modifiers_off, read_array, select_in_edit_mode, to_world
from ..core.registry import register_check
from ..core.result import CheckResult, Severity
from ..operations.cleanup import fix_degenerate_faces as _fix_degenerate_faces
from ..operations.decimate import fix_polycount as _fix_polycount
from ..operations.lod import lod_strays, lods_of, screen_size, shown_down_to, world_diagonal


@register_check
def check_polycount(objects: List[bpy.types.Object], config: dict) -> List[CheckResult]:
    results = []
    budget = config.get("geometry", {}).get("max_triangles", 50000)

    for obj in objects:
        tri_count = evaluated_triangle_count(obj)  # modifiers applied — what actually exports

        if tri_count > budget:
            results.append(CheckResult(
                severity=Severity.ERROR,
                message=f"'{obj.name}' has {tri_count:,} triangles with modifiers applied (budget: {budget:,})",
                object_name=obj.name,
                fix_hint=f"Reduce geometry. Target: ≤{budget:,} triangles",
                check_name="polycount",
                fix=partial(_fix_polycount, obj, config),
            ))

    return results


@register_check(roles=("asset",))
def check_lod_deform(objects: List[bpy.types.Object], config: dict) -> List[CheckResult]:
    """LODs that don't deform or morph as their asset does stay still in the engine: Generate LODs keeps the
    Armature but bakes the shape keys, and hand-made or older LODs may have neither."""
    results = []
    for obj in objects:
        lods = lods_of(obj)
        for what, has in (("deforms with an Armature", _skinned), ("has shape keys", _morphs)):
            still = [lod.name for lod in lods if has(obj) and not has(lod)]
            if still:
                results.append(CheckResult(
                    severity=Severity.WARNING,
                    message=f"'{obj.name}' {what}, but its LOD(s) {', '.join(still)} don't: "
                            "in the engine they stay in the shape they were baked in",
                    object_name=obj.name,
                    fix_hint="Generate LODs again (it keeps the Armature), make them by hand with the shape keys, "
                             "or accept this if they're only seen still",
                    check_name="lod_deform",
                ))
    return results


@register_check(roles=("asset",))
def check_lod_error(objects: List[bpy.types.Object], config: dict) -> List[CheckResult]:
    """How far each LOD (generated or hand-made) strays from its asset, and the screen size from which that's
    under a pixel: Unreal's, the bounding sphere's diameter over the screen height, so 100 / (% x screen_height)."""
    results = []
    cfg = config.get("lod", {})
    limit, height = cfg.get("max_deviation", 1.0), cfg.get("screen_height", 1080)
    for obj in objects:
        lods = lods_of(obj)
        if not lods:
            continue
        lods, broken = _measurable(lods)
        strays, size = lod_strays(obj, lods)
        summary = "; ".join([f"{lod.name} {s:.1f} % ({s * size * 10:.1f} mm), "
                             + (_screen_size(s, height) if s <= limit else "past lod.max_deviation, no screen size")
                             for lod, s in zip(lods, strays)] + [f"{name} can't be measured: its mesh is invalid" for name in broken])
        results.append(CheckResult(
            severity=Severity.INFO,
            message=f"'{obj.name}' LODs (99% of the surface within; same as the asset when under 1 px): {summary}",
            object_name=obj.name,
            fix_hint=f"Set those screen sizes in the engine (or larger ones, to save more). lod.screen_height: {height} px",
            check_name="lod_error",
        ))
        for lod, s in zip(lods, strays):
            if s > limit:
                # Origins, not boxes: a LOD that lost a part moves its box. The export keeps it there
                apart = (lod.matrix_world.translation - obj.matrix_world.translation).length
                moved = size and apart / size * 100 > limit
                results.append(CheckResult(
                    severity=Severity.WARNING,
                    message=f"'{lod.name}' strays {s:.1f} % of its asset's size from '{obj.name}' (limit lod.max_deviation {limit:g} %)"
                            + (f": it sits {apart:.2f} m from it, and jumps there in the engine when it switches" if moved else ""),
                    object_name=lod.name,
                    fix_hint="Move it onto its asset" if moved else
                             "Heatmap > LOD Error on it shows where. Generated: a higher ratio. Hand-made: fix it there",
                    check_name="lod_error",
                ))
        for (a, sa), (b, sb) in zip(zip(lods, strays), zip(lods[1:], strays[1:])):
            # As shown: noise between two good LODs doesn't count. One past the limit already has its own warning
            if round(sa, 1) > round(sb, 1) and sa <= limit:
                results.append(CheckResult(
                    severity=Severity.WARNING,
                    message=f"'{a.name}' strays more ({sa:.1f} %) than the next LOD, '{b.name}' ({sb:.1f} %): "
                            "it spends more triangles to look worse",
                    object_name=a.name,
                    fix_hint="Regenerate the LODs, or remake that one by hand",
                    check_name="lod_error",
                ))
    return results


@register_check(roles=("asset",))
def check_micro_triangles(objects: List[bpy.types.Object], config: dict) -> List[CheckResult]:
    """Triangles under a 2x2-pixel shading block at the smallest screen size each mesh (the asset, each LOD) is
    shown at (operations.lod.shown_down_to). One metre covers s x screen_height / the asset's diagonal pixels there
    (screen size is of the asset's sphere); a triangle is taken facing the camera, the most it can cover."""
    results = []
    cfg, lod = config.get("geometry", {}), config.get("lod", {})
    px, most, least = cfg.get("min_triangle_px", 4.0), cfg.get("max_micro_triangles", 0.1), cfg.get("min_micro_triangles", 1000)
    height, floor = lod.get("screen_height", 1080), lod.get("min_screen_size", 0.1)
    exported = lod.get("export_target", "none") != "none"  # else the engine gets the asset alone, at every size
    for obj in objects:
        lods = _measurable(lods_of(obj))[0] if exported else []
        meshes = [obj, *lods]
        areas = [_triangle_areas(m) for m in meshes]
        diagonal = areas[0][2]

        def micro(area, s):
            return area * (s * height / diagonal) ** 2 < px

        def too_many(m):  # a share, and a count: a bevelled cube's 48 corner triangles are 44 % and cost nothing
            return len(m) and m.mean() > most and m.sum() >= least

        # Nothing is shown smaller than lod.min_screen_size and micro only grows as it shrinks: most assets end here,
        # without measuring the LODs' strays
        if not any(too_many(micro(area, floor)) for area, _, _ in areas):
            continue
        for number, shown in enumerate(shown_down_to(lod_strays(obj, lods)[0] if lods else [], config)):
            if shown is None:
                continue  # a later LOD takes over first: never on screen
            (s, by), mesh, (area, tri_face, _) = shown, meshes[number], areas[number]
            small = micro(area, s)
            if not too_many(small):
                continue
            last = number == len(meshes) - 1
            if by is not None:
                where = f"where '{meshes[by].name}' takes over"
            elif not last:
                where = "lod.min_screen_size: the LODs after it are past lod.max_deviation, no size to switch at"
            elif lods:
                where = "lod.min_screen_size, the smallest it's shown"
            else:
                where = "lod.min_screen_size; " + ("it has no LODs" if exported else "LODs aren't exported, lod.export_target is none")
            results.append(CheckResult(
                severity=Severity.WARNING,
                message=f"'{mesh.name}' at screen size {s:.2f} ({where}): {small.sum():,} of its {len(small):,} triangles "
                        f"({small.mean() * 100:.0f} %) cover under {px:g} px², and the GPU shades each as a whole 2x2-pixel block",
                object_name=mesh.name,
                fix_hint=("Generate LODs" if exported else "Set lod.export_target (the Engine), or let the engine make its own LODs")
                         if not lods else
                         "One more LOD with a lower ratio, or raise lod.min_screen_size if the engine culls it sooner" if last else
                         "A closer next LOD (it can then take over sooner), or one more LOD in between",
                check_name="micro_triangles",
                select=partial(select_in_edit_mode, mesh, "FACE", np.unique(tri_face[small]).tolist()) if not mesh.modifiers else None,
            ))
    return results


def _measurable(lods) -> tuple:
    """(the LODs whose mesh can be read, the names of those that can't): the engine skips invalid meshes."""
    broken = [lod.name for lod in lods if lod.type == "MESH" and invalid_mesh(lod.data)]
    return [lod for lod in lods if lod.name not in broken], broken


def _triangle_areas(obj) -> tuple:
    """(world area of each triangle, its face, the world diagonal) of the mesh obj exports."""
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        mesh.calc_loop_triangles()
        co = to_world(read_array(mesh.vertices, "co", 3, np.float64), obj.matrix_world)
        corners = co[read_array(mesh.loop_triangles, "vertices", 3, np.int64)]
        area = np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1) / 2
        return area, read_array(mesh.loop_triangles, "polygon_index", dtype=np.int64), world_diagonal(co)
    finally:
        evaluated.to_mesh_clear()


def _screen_size(stray: float, height: int) -> str:
    s = screen_size(stray, height)
    return f"from screen size {s:.2f}" if s < 1 else "at any screen size"


def _skinned(obj) -> bool:
    return any(m.type == "ARMATURE" and m.object is not None for m in obj.modifiers)


def _morphs(obj) -> bool:
    keys = obj.type == "MESH" and obj.data.shape_keys
    return bool(keys) and len(keys.key_blocks) > 1  # a lone Basis morphs nothing


@register_check(roles=("asset",))
def check_size(objects: List[bpy.types.Object], config: dict) -> List[CheckResult]:
    """The largest side outside min_size..max_size: units or scale set wrong (a 1 mm crate, a 10 km chair)."""
    results = []
    cfg = config.get("geometry", {})
    low, high = cfg.get("min_size", 0.01), cfg.get("max_size", 1000.0)
    for obj in objects:
        size = float(f"{max(obj.dimensions):.6g}")  # float32 bounds: a 1 km terrain measures 1000.00006
        if obj.data.vertices and all(map(math.isfinite, obj.dimensions)) and not low <= size <= high:
            results.append(CheckResult(
                severity=Severity.WARNING,
                message=f"'{obj.name}' is {size:g} m across at its largest, outside {low:g}–{high:g} m: wrong units or scale?",
                object_name=obj.name,
                fix_hint="Scale it to real size and apply the scale; if it really is that size, set geometry.min_size/max_size",
                check_name="size",
            ))
    return results


@register_check(roles=("asset",))
def check_modular(objects: List[bpy.types.Object], config: dict) -> List[CheckResult]:
    """Pieces named by modular.pattern: each side a multiple of the grid (sides under half a step are thickness,
    not judged), and every open edge on a face of the box, where the next piece meets it."""
    results = []
    cfg = config.get("modular", {})
    pattern, grid, tol = cfg.get("pattern", ""), cfg.get("grid", 1.0), cfg.get("tolerance", 0.001)
    if not pattern or grid <= 0:
        return results
    depsgraph = bpy.context.evaluated_depsgraph_get()
    for obj in objects:
        if not re.search(pattern, obj.name):
            continue
        evaluated = obj.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()  # what exports
        try:
            co = read_array(mesh.vertices, "co", 3) * np.abs(np.array(obj.matrix_world.to_scale(), dtype=np.float32))  # a parent's scale too
            edges = read_array(mesh.edges, "vertices", 2, dtype=np.int64)
            faces_per_edge = np.bincount(read_array(mesh.loops, "edge_index", dtype=np.int64), minlength=len(edges))
        finally:
            evaluated.to_mesh_clear()
        if not len(co) or not np.isfinite(co).all():
            continue
        lo, hi = co.min(0), co.max(0)
        size = hi - lo
        judged = size >= grid / 2 - tol
        if not judged.any():
            continue
        off = size - np.round(size / grid) * grid
        bad = [f"{'XYZ'[a]} {size[a]:.4g} m ({off[a] * 100:+.3g} cm)" for a in range(3) if judged[a] and abs(off[a]) > tol]
        if bad:
            results.append(CheckResult(
                severity=Severity.WARNING,
                message=f"'{obj.name}' doesn't fit the {grid:g} m grid: " + ", ".join(bad),
                object_name=obj.name,
                fix_hint="Snap its outer vertices to the grid (Snap to Increment, Absolute Grid Snap), "
                         "or set modular.grid to the kit's step",
                check_name="modular",
            ))
        open_edges = np.flatnonzero(faces_per_edge == 1)
        ends = co[edges[open_edges]]  # (E, 2 vertices, 3)
        on_box = ((np.abs(ends - lo) <= tol).all(1) | (np.abs(ends - hi) <= tol).all(1))[:, judged].any(1)
        loose = open_edges[~on_box]
        if len(loose):
            results.append(CheckResult(
                severity=Severity.WARNING,
                message=f"'{obj.name}' has {len(loose)} open edge(s) inside the piece, off the faces of its box: "
                        "the next piece can't close that gap",
                object_name=obj.name,
                fix_hint="Close the hole, or move the open border onto the piece's outer faces",
                check_name="modular",
                select=partial(select_in_edit_mode, obj, "EDGE", loose.tolist()) if not obj.modifiers else None,  # evaluated indices
            ))
    return results


@register_check
def check_ngons(objects: List[bpy.types.Object], config: dict) -> List[CheckResult]:
    results = []
    if config.get("geometry", {}).get("allow_ngons", False):
        return results

    for obj in objects:
        ngon_count = _exported_ngons(obj)
        if ngon_count:
            results.append(CheckResult(
                severity=Severity.WARNING,
                message=f"'{obj.name}' has {ngon_count} ngon(s) (faces with 5+ verts)",
                object_name=obj.name,
                fix_hint="Edit Mode > Select All By Trait > Faces by Sides (>4). None there: a modifier (Boolean...) makes them",
                check_name="ngons",
            ))

    return results


def _exported_ngons(obj) -> int:
    """Ngons of what exports (a Boolean adds them, a Triangulate removes them), Bevels left out: a bevel
    ending on an unbevelled edge leaves planar ngons, and Prep's own Bevel does that on most hard surface."""
    with modifiers_off(obj, ("BEVEL",)):
        evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = evaluated.to_mesh()
        try:
            return int((read_array(mesh.polygons, "loop_total", dtype=np.int32) > 4).sum())
        finally:
            evaluated.to_mesh_clear()


@register_check
def check_degenerate_faces(objects: List[bpy.types.Object], config: dict) -> List[CheckResult]:
    results = []
    cfg = config.get("geometry", {})
    if not cfg.get("check_degenerate_faces", True):
        return results

    area_epsilon = cfg.get("degenerate_face_area_epsilon", 1e-10)

    for obj in objects:
        degenerate_faces = sum(1 for poly in obj.data.polygons if poly.area <= area_epsilon)
        if degenerate_faces:
            results.append(CheckResult(
                severity=Severity.ERROR,
                message=f"'{obj.name}' has {degenerate_faces} degenerate face(s)",
                object_name=obj.name,
                fix_hint="Delete zero-area faces or merge overlapping vertices before export",
                check_name="geometry_cleanup",
                fix=partial(_fix_degenerate_faces, obj, config),
            ))

    return results

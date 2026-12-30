"""UV islands and what they cost the texture (texel density, stretch, gaps,
overlaps), in numpy over one UV layer; and the UV tools: Set Texel Density,
lightmap UVs and Auto Unwrap, which are the only functions here that edit."""
import math
import re
from contextlib import contextmanager

import bmesh
import bpy
import mathutils
import numpy as np

from ..core.mesh_utils import read_array

_SNAP = 1e-5  # UVs closer than this are one UV vertex (Blender's own island limit is 1e-4)
_UV_SHRINK = 1e-4
_CROWDED = 64  # UV overlap test: triangles in one grid cell past which the grid is halved (an even layout has under 32)
_MAX_TRI_CELLS = 64  # UV overlap test: a triangle covering more grid cells is tested on its own, against its box
_CROWDED_ROUNDS = 8  # rounds of pairs a crowded grid tests first: tiling UVs overlap close at hand
_CUT_ROUNDS = 4
_FIT_TRIES = 4  # Set Texel Density: packs lowering the density, until the islands fit in 0–1
_MAX_GROWN = 5_000_000  # border pixels x gap disk the island gap check sorts at once: ~1 s, ~150 MB


def face_islands(mesh: bpy.types.Mesh, layer) -> np.ndarray:
    """Island index (0..n-1) per polygon: polygons sharing an edge with the same
    UVs on both ends are one island, as Pack Islands sees it."""
    _, keys = _uv_edges(mesh, read_array(layer.data, "uv", 2, np.float64))
    order, repeat = _sorted_runs(keys)
    faces = np.repeat(np.arange(len(mesh.polygons)), read_array(mesh.polygons, "loop_total", dtype=np.int64))[order]
    label = _components(len(mesh.polygons), faces[1:][repeat], faces[:-1][repeat])
    return np.unique(label, return_inverse=True)[1]


def _uv_edges(mesh: bpy.types.Mesh, uv: np.ndarray) -> tuple:
    """Per corner: the next corner around its face, and a key (mesh edge, then the
    UVs at its lower and higher vertex) that two corners share when they are one UV edge."""
    # shortcut: UVs snapped to a 1e-5 grid; two UVs 1e-6 apart across a grid line split an island, use a tolerance merge if one shows up
    loop_start = read_array(mesh.polygons, "loop_start", dtype=np.int64)
    loop_total = read_array(mesh.polygons, "loop_total", dtype=np.int64)
    corner_vert = read_array(mesh.loops, "vertex_index", dtype=np.int64)
    nxt = np.arange(len(corner_vert)) + 1
    nxt[loop_start + loop_total - 1] = loop_start
    flip = (corner_vert > corner_vert[nxt])[:, None]
    low, high = np.where(flip, uv[nxt], uv), np.where(flip, uv, uv[nxt])
    return nxt, np.column_stack([read_array(mesh.loops, "edge_index", dtype=np.int64), _snap(low), _snap(high)])


def _sorted_runs(keys: np.ndarray) -> tuple:
    """Row order that sorts `keys`, and per sorted row after the first whether it repeats the one before."""
    order = np.lexsort(keys.T[::-1])
    return order, (keys[order[1:]] == keys[order[:-1]]).all(axis=1)


def _snap(uv: np.ndarray) -> np.ndarray:
    return np.round(np.nan_to_num(uv, nan=1e9) / _SNAP).astype(np.int64)


def _components(n: int, a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Per node, the smallest node of its connected component, for the edges a-b.
    Union-find in numpy: hook each edge's larger root under the smaller, then point
    every node straight at its root; a few rounds even for millions of edges."""
    label = np.arange(n)
    while True:
        la, lb = label[a], label[b]
        apart = la != lb
        if not apart.any():
            return label
        np.minimum.at(label, np.maximum(la, lb)[apart], np.minimum(la, lb)[apart])
        while True:
            root = label[label]
            if (root == label).all():
                break
            label = root


def uv_stats(obj: bpy.types.Object, layer) -> dict:
    """Per polygon and per island of `layer`: 3D area in m² (object scale and scene
    units applied), UV area, and stretch. Area stretch: 0 when a face has its
    island's UV-to-3D scale, 1 when its UV is collapsed. Angle stretch: the mean
    angle error of its triangles' corners, in degrees."""
    mesh = obj.data
    mesh.calc_loop_triangles()
    tri_loops = read_array(mesh.loop_triangles, "loops", 3, np.int64)
    tri_face = read_array(mesh.loop_triangles, "polygon_index", dtype=np.int64)
    corner_vert = read_array(mesh.loops, "vertex_index", dtype=np.int64)
    to_metres = np.array(obj.matrix_world.to_3x3()) * bpy.context.scene.unit_settings.scale_length
    co = read_array(mesh.vertices, "co", 3, np.float64) @ to_metres.T
    p = co[corner_vert[tri_loops]]
    t = read_array(layer.data, "uv", 2, np.float64)[tri_loops]
    area = np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1) / 2
    e1, e2 = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
    uv_area = np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]) / 2

    island = face_islands(mesh, layer)
    count = int(island.max()) + 1 if len(island) else 0
    tri_island = island[tri_face]
    island_area = np.bincount(tri_island, area, count)
    island_uv_area = np.bincount(tri_island, uv_area, count)
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = (uv_area / area) / (island_uv_area / island_area)[tri_island]
        area_stretch = np.where(area > 0, 1 - np.minimum(ratio, 1 / ratio), 0.0)
    angle_stretch = np.degrees(np.abs(_corner_angles(t) - _corner_angles(p)).mean(axis=1))
    area_stretch, angle_stretch = np.nan_to_num(area_stretch, nan=1.0), np.nan_to_num(angle_stretch, nan=180.0)

    faces = len(mesh.polygons)
    face_area = np.bincount(tri_face, area, faces)
    with np.errstate(divide="ignore", invalid="ignore"):
        return {
            "island": island,
            "island_area": island_area,
            "island_uv_area": island_uv_area,
            "island_area_stretch": np.bincount(tri_island, area * area_stretch, count) / island_area,
            "island_angle_stretch": np.bincount(tri_island, area * angle_stretch, count) / island_area,
            "face_area": face_area,
            "face_uv_area": np.bincount(tri_face, uv_area, faces),
            "face_area_stretch": np.bincount(tri_face, area * area_stretch, faces) / face_area,
            "face_angle_stretch": np.bincount(tri_face, area * angle_stretch, faces) / face_area,
        }


def _corner_angles(points: np.ndarray) -> np.ndarray:
    """(T, 3) inner angles of triangles given as (T, 3, 2 or 3) corners; NaN on degenerate ones."""
    angles = []
    for k in range(3):
        a = points[:, (k + 1) % 3] - points[:, k]
        b = points[:, (k + 2) % 3] - points[:, k]
        with np.errstate(divide="ignore", invalid="ignore"):
            cos = (a * b).sum(axis=1) / (np.linalg.norm(a, axis=1) * np.linalg.norm(b, axis=1))
        angles.append(np.arccos(np.clip(cos, -1.0, 1.0)))
    return np.stack(angles, axis=1)


def texel_density(stats: dict, texture_size: int) -> np.ndarray:
    """Pixels per metre of each island at texture_size; not finite where it has no 3D area."""
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.sqrt(stats["island_uv_area"] / stats["island_area"]) * texture_size


def median_density(stats: dict, texture_size: int, skip: np.ndarray = None) -> float:
    """The texel density most of the surface has: the islands' median weighted by 3D
    area, leaving out islands under a pixel (solid-colour mappings, collapsed UVs) and `skip`."""
    density = texel_density(stats, texture_size)
    known = np.isfinite(density) & (stats["island_area"] > 0) & (stats["island_uv_area"] * texture_size ** 2 >= 1)
    if skip is not None:
        known &= ~skip
    if not known.any():
        return math.nan
    order = np.argsort(density[known])
    weight = np.cumsum(stats["island_area"][known][order])
    return float(density[known][order][np.searchsorted(weight, weight[-1] / 2)])


def island_bounds(mesh: bpy.types.Mesh, layer, island: np.ndarray) -> tuple:
    """UV bounding box (lo, hi), each (islands, 2), of every island."""
    corner_island = np.repeat(island, read_array(mesh.polygons, "loop_total", dtype=np.int64))
    uv = read_array(layer.data, "uv", 2, np.float64)
    count = int(island.max()) + 1 if len(island) else 0
    lo, hi = np.full((count, 2), np.inf), np.full((count, 2), -np.inf)
    np.minimum.at(lo, corner_island, uv)
    np.maximum.at(hi, corner_island, uv)
    return lo, hi


def crowded_islands(mesh: bpy.types.Mesh, layer, island: np.ndarray, size: int, gap: float, skip: np.ndarray = None) -> np.ndarray:
    """Islands whose border comes closer than `gap` px to another island's on a
    `size` px texture. Measured on the pixels the texture will have: each border is
    drawn into pixels and grown by half the gap, and islands whose grown borders
    share a pixel bleed into each other. Within a pixel either way, and bounded by
    the pixels drawn: comparing edge pairs went O(n²) on palette UVs (a whole mesh
    in a few pixels). `skip`: islands (bool per island) left out."""
    uv = read_array(layer.data, "uv", 2, np.float64)
    nxt, keys = _uv_edges(mesh, uv)
    order, repeat = _sorted_runs(keys)
    new = np.r_[True, ~repeat]
    border = order[new & np.r_[new[1:], True]]  # UV edges no other corner shares
    border = border[np.isfinite(uv[border]).all(axis=1) & np.isfinite(uv[nxt[border]]).all(axis=1)]
    p, q = uv[border] * size, uv[nxt[border]] * size
    owner = np.repeat(island, read_array(mesh.polygons, "loop_total", dtype=np.int64))[border]
    if skip is not None:
        p, q, owner = p[~skip[owner]], q[~skip[owner]], owner[~skip[owner]]

    reach = math.ceil(gap / 2)
    disk = np.array([(x, y) for x in range(-reach, reach + 1) for y in range(-reach, reach + 1) if x * x + y * y <= (gap / 2) ** 2])
    # Points 1 px apart along each border edge. Past the budget only the longest edges get fewer points:
    # the cap is the highest that fits, so short edges keep 1 px.
    # shortcut: a capped edge is checked coarsely (UVs hundreds of tiles wide, junk UVs); fine for a warning
    steps = np.ceil(np.linalg.norm(q - p, axis=1))
    budget = _MAX_GROWN // len(disk)
    if steps.sum() > budget:
        lengths = np.sort(steps)
        fits = np.cumsum(lengths) + lengths * np.arange(len(lengths) - 1, -1, -1) <= budget
        steps = np.minimum(steps, lengths[fits][-1] if fits.any() else max(1, budget // len(steps)))
    steps = steps.astype(np.int64) + 1
    edge = np.repeat(np.arange(len(p)), steps)
    t = (np.arange(steps.sum()) - np.repeat(np.cumsum(steps) - steps, steps)) / np.repeat(np.maximum(steps - 1, 1), steps)
    drawn = np.unique(np.column_stack([np.floor(p[edge] + (q - p)[edge] * t[:, None]).astype(np.int64), owner[edge]]), axis=0)
    grown = (drawn[:, None, :2] + disk[None]).reshape(-1, 2)
    who = np.repeat(drawn[:, 2], len(disk))
    order = np.lexsort((who, grown[:, 1], grown[:, 0]))
    grown, who = grown[order], who[order]
    shared = (grown[1:] == grown[:-1]).all(axis=1) & (who[1:] != who[:-1])
    return np.unique(np.concatenate([who[1:][shared], who[:-1][shared]]))


def uv_overlap(mesh: bpy.types.Mesh, layer, stacked_ok: bool = False) -> bool:
    """Not BVHTree.overlap: its tri-tri test treats coplanar triangles (every UV
    triangle at z=0) as never intersecting. `stacked_ok`: faces lying exactly on
    another (foliage cards, mirrored halves) share their texels on purpose."""
    mesh.calc_loop_triangles()
    tris = read_array(layer.data, "uv", 2, np.float64)[read_array(mesh.loop_triangles, "loops", 3, np.int64)]
    if stacked_ok:
        tris = tris[~stacked_copies(mesh, layer)[read_array(mesh.loop_triangles, "polygon_index", dtype=np.int64)]]
    tris = tris[np.isfinite(tris).all(axis=(1, 2))]  # one NaN UV would put every triangle in one grid cell: O(T²)
    center = tris.mean(axis=1, keepdims=True)
    # Shrink toward the centroid so neighbours touching along an edge/vertex don't count
    return _any_triangles_overlap(center + (tris - center) * (1.0 - _UV_SHRINK))


def stacked_copies(mesh: bpy.types.Mesh, layer) -> np.ndarray:
    """Per polygon: its UV corners are an earlier face's (whatever the winding) on another loose piece (cards)
    or in the same UV island (a mirror folded onto itself). The same piece in another island is UV > Reset:
    not a copy. The first of each stack stays, to be tested against the rest."""
    copies = np.zeros(len(mesh.polygons), bool)
    a = _snap(read_array(layer.data, "uv", 2, np.float64))
    if not len(a):
        return copies
    loop_start = read_array(mesh.polygons, "loop_start", dtype=np.int64)
    # Order-free hash per face; only faces sharing one get the exact test (a collision costs time, never a wrong answer)
    h = (a[:, 0] * 0x5851F42D4C957F2D) ^ (a[:, 1] * 0x14057B7EF767814F)
    key = np.add.reduceat(h ^ (h >> 29), loop_start)
    _, inverse, count = np.unique(key, return_inverse=True, return_counts=True)
    maybe = np.flatnonzero(count[inverse.ravel()] > 1)
    if not len(maybe):
        return copies
    loop_total = read_array(mesh.polygons, "loop_total", dtype=np.int64)[maybe]
    face = np.repeat(maybe, loop_total)
    corners = a[np.repeat(loop_start[maybe] - np.cumsum(loop_total) + loop_total, loop_total) + np.arange(len(face))]
    order = np.lexsort((corners[:, 1], corners[:, 0], face))
    first = {}
    pairs = np.array([(p, q) for p, c in zip(maybe.tolist(), np.split(corners[order], np.cumsum(loop_total)[:-1]))
                      if (q := first.setdefault(c.tobytes(), p)) != p], np.int64).reshape(-1, 2)
    if not len(pairs):
        return copies
    edges = read_array(mesh.edges, "vertices", 2, np.int64)
    piece = _components(len(mesh.vertices), edges[:, 0], edges[:, 1])[read_array(mesh.loops, "vertex_index", dtype=np.int64)[loop_start]]
    island = face_islands(mesh, layer)
    p, q = pairs.T
    copies[p] = (piece[q] != piece[p]) | (island[q] == island[p])
    return copies


def _any_triangles_overlap(tris: np.ndarray) -> bool:
    """tris: (T, 3, 2). Broad phase: a grid of ~sqrt(T) cells a side over their
    bounds; only triangles sharing a cell are tested against each other."""
    if len(tris) < 2:
        return False
    lo, hi = tris.min(axis=1), tris.max(axis=1)
    # No finer than the typical triangle: stacked UVs (foliage cards, mirrored halves) span the whole layout,
    # and sqrt(T) cells a side put each in every cell, T^2 entries (20k grass cards never finished)
    typical = np.median((hi - lo).max(axis=1)) / max((hi.max(axis=0) - lo.min(axis=0)).max(), 1e-12)
    cells = max(1, min(int(len(tris) ** 0.5), int(1 / max(typical, 1e-12))))
    origin = lo.min(axis=0)
    # Square cells: on a thin strip (a trim sheet) cells sized per axis put every triangle in all the rows
    size = (hi.max(axis=0) - origin).max() / cells or 1.0

    def cell_of(points):
        return np.minimum(((points - origin) / size).astype(np.int64), cells - 1)

    first = cell_of(lo)
    span = cell_of(hi) - first + 1
    count = span[:, 0] * span[:, 1]  # cells each triangle covers
    big = count > _MAX_TRI_CELLS  # a few big triangles among small ones: a tree's lightmap asked for 3.1e9 cells
    if big.any():
        return _big_overlap(tris, lo, hi, np.flatnonzero(big)) or _any_triangles_overlap(tris[~big])
    nth = np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count)
    width = np.repeat(span[:, 0], count)
    cell = (np.repeat(first[:, 0], count) + nth % width) * cells + np.repeat(first[:, 1], count) + nth // width
    order = np.argsort(cell, kind="stable")
    cell, tri = cell[order], np.repeat(np.arange(len(tris)), count)[order]
    # A few islands far away cram the rest into a few cells (measured: 10 of 90k quads moved to
    # u, v = 200 took a 0.6 s check past 4 min): a few rounds for an overlap close at hand, then halve
    crowded = np.diff(np.flatnonzero(np.r_[True, cell[1:] != cell[:-1], True])).max() > _CROWDED
    axes, own_min, own_max = _sat_axes(tris)
    same = np.arange(len(cell))
    for gap in range(1, len(cell)):
        # Sorted by cell: an entry `gap` before one of its cell was `gap - 1` before one too
        same = same[same + gap < len(cell)]
        same = same[cell[same] == cell[same + gap]]
        if not len(same):
            return False
        if crowded and gap > _CROWDED_ROUNDS:
            halves = _halves(lo, hi)
            if halves is not None:
                return any(_any_triangles_overlap(tris[half]) for half in halves)
            crowded = False
        a, b = tri[same], tri[same + gap]
        # Test each pair once, in the cell where their bounding boxes start overlapping
        start, end = np.maximum(lo[a], lo[b]), np.minimum(hi[a], hi[b])
        home = cell_of(start)
        keep = (start <= end).all(axis=1) & (home[:, 0] * cells + home[:, 1] == cell[same])
        a, b = a[keep], b[keep]
        apart = _separated(axes[a], own_min[a], own_max[a], tris[b])
        apart |= _separated(axes[b], own_min[b], own_max[b], tris[a])
        if not apart.all():
            return True
    return False


def _big_overlap(tris: np.ndarray, lo: np.ndarray, hi: np.ndarray, big: np.ndarray) -> bool:
    """Each of the `big` triangles against every triangle its box touches, a batch of rows at a time."""
    axes, own_min, own_max = _sat_axes(tris)
    step = max(1, 2_000_000 // len(tris))  # rows x triangles booleans per batch: memory stays flat on a 5M scan
    for start in range(0, len(big), step):
        rows = big[start:start + step]
        a, b = np.nonzero((lo[None] <= hi[rows, None]).all(axis=2) & (hi[None] >= lo[rows, None]).all(axis=2))
        a = rows[a]
        a, b = a[a != b], b[a != b]
        for s in range(0, len(a), 1_000_000):  # pairs a slice at a time: memory stays flat
            x, y = a[s:s + 1_000_000], b[s:s + 1_000_000]
            apart = _separated(axes[x], own_min[x], own_max[x], tris[y]) | _separated(axes[y], own_min[y], own_max[y], tris[x])
            if not apart.all():
                return True
    return False


def _halves(lo: np.ndarray, hi: np.ndarray):
    """Masks of the triangles on each side of the middle of their bounds' longer side (one across
    it is on both), None if halving doesn't thin them out: big triangles, or all on one side."""
    start, extent = lo.min(axis=0), hi.max(axis=0) - lo.min(axis=0)
    axis = int(extent[1] > extent[0])
    middle = start[axis] + extent[axis] / 2
    below, above = hi[:, axis] <= middle, lo[:, axis] > middle
    if not below.any() or not above.any() or len(lo) - below.sum() - above.sum() > len(lo) // 4:
        return None
    return ~above, ~below


def _sat_axes(tris: np.ndarray) -> tuple:
    """Each triangle's edge normals (T, 3, 2) and its own extent along them (T, 3) min and max."""
    edges = np.roll(tris, -1, axis=1) - tris
    axes = np.stack([-edges[..., 1], edges[..., 0]], axis=2)
    own = np.einsum("tak,tvk->tav", axes, tris)
    return axes, own.min(axis=2), own.max(axis=2)


def _separated(axes, own_min, own_max, other) -> np.ndarray:
    """Per pair: True where one of the first triangle's edge normals separates it from `other` (N, 3, 2)."""
    proj = np.einsum("nak,nvk->nav", axes, other)
    return ((proj.max(axis=2) < own_min) | (proj.min(axis=2) > own_max)).any(axis=1)


@contextmanager
def _editing(obj: bpy.types.Object, layer_index: int = 0):
    """obj alone selected and active, in Edit Mode with every face selected and
    UV layer `layer_index` active, for the bpy.ops.uv operators; restores after."""
    view_layer = bpy.context.view_layer
    selected, active = list(bpy.context.selected_objects), view_layer.objects.active
    active_uv = obj.data.uv_layers.active_index
    try:  # from here: a hidden object (export.use_active_collection) can't enter Edit Mode
        for other in selected:
            other.select_set(False)
        obj.select_set(True)
        view_layer.objects.active = obj
        obj.data.uv_layers.active_index = layer_index
        bpy.ops.object.mode_set(mode="EDIT")
        bpy.ops.mesh.select_all(action="SELECT")
        yield
    finally:
        if bpy.context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        obj.data.uv_layers.active_index = active_uv
        obj.select_set(False)
        for other in selected:
            other.select_set(True)
        view_layer.objects.active = active


def _pack(obj: bpy.types.Object, config: dict, scale: bool, hide=None) -> None:
    """hide: faces Pack Islands leaves where they are."""
    cfg = config.get("uv", {})
    margin = cfg.get("min_island_gap_px", 8) / cfg.get("texture_size", 2048)
    # ADD: exact with scale=False. With scale=True the margin shrinks with the layout (dense layouts get
    # less than asked, and check_uv_layout says so); FRACTION would be exact but spun for 20+ s on a cube
    if scale:
        _even_density(obj)
    hidden = read_array(obj.data.polygons, "hide", dtype=bool)
    if hide is not None:
        obj.data.polygons.foreach_set("hide", hidden | hide)
    try:
        with _editing(obj):
            bpy.ops.uv.pack_islands(scale=scale, rotate=True, shape_method="CONCAVE", margin_method="ADD", margin=margin)
    finally:
        obj.data.polygons.foreach_set("hide", hidden)


def _even_density(obj: bpy.types.Object) -> None:
    """Every island of UV0 scaled up to the densest island's texel density, so a pack that scales can't push
    islands the unwrap left tiny under float32. Not uv.average_islands_scale: it merges islands touching at a corner."""
    mesh, layer = obj.data, obj.data.uv_layers[0]
    stats = uv_stats(obj, layer)
    density = texel_density(stats, 1)
    usable = np.isfinite(density) & (density > 0)  # collapsed islands, and ones with no 3D area, stay as they are
    if not usable.any():
        return
    factor = np.ones(len(density))
    factor[usable] = density[usable].max() / density[usable]  # up, never down: scaling up loses no float32 precision
    _scale_islands(mesh, layer, stats["island"], factor)


def _scale_islands(mesh: bpy.types.Mesh, layer, island: np.ndarray, factor: np.ndarray, keep=None) -> None:
    """Every island but `keep` scaled by its `factor` about its own centre, and moved there to (0.5, 0.5): float32
    UVs near 500 blur a shrunk island's area, and Pack Islands (closest UDIM) packs into the tile they sit on."""
    lo, hi = island_bounds(mesh, layer, island)
    corner_island = np.repeat(island, read_array(mesh.polygons, "loop_total", dtype=np.int64))
    uv = read_array(layer.data, "uv", 2, np.float64)
    moved = 0.5 + (uv - ((lo + hi) / 2)[corner_island]) * factor[corner_island, None]
    uv = moved if keep is None else np.where(keep[corner_island, None], uv, moved)
    layer.data.foreach_set("uv", uv.astype(np.float32).ravel())
    mesh.update()


def island_kinds(obj: bpy.types.Object, island: np.ndarray, config: dict) -> tuple:
    """Per island: on a tiling material (name matches uv.tiling_materials, or a trim sheet: its UVs repeat on
    purpose, so neither 0–1 nor gaps apply), on a UDIM material (it only has to stay inside one tile), and
    {island: strips} for the islands on a trim sheet (uv.trim_sheets)."""
    slots = [slot.material for slot in obj.material_slots] or [None]
    strips = [trim_strips(m, config) for m in slots]
    kinds = [_material_kind(m, config.get("uv", {}).get("tiling_materials", ""), bool(s)) for m, s in zip(slots, strips)]
    material = np.minimum(read_array(obj.data.polygons, "material_index", dtype=np.int64), len(kinds) - 1)
    face_kind = np.array(kinds)[material]
    count = int(island.max()) + 1
    repeats, udim = np.zeros(count, bool), np.zeros(count, bool)
    repeats[island[face_kind == "tiling"]] = True
    udim[island[face_kind == "udim"]] = True
    on_trim = np.flatnonzero(np.array([bool(s) for s in strips])[material])
    trim_islands, first = np.unique(island[on_trim], return_index=True)  # an island on two trim materials: its first face's
    return repeats, udim, {int(i): strips[material[on_trim[f]]] for i, f in zip(trim_islands, first)}


def _material_kind(material, tiling: str, trim: bool = False) -> str:
    if material is None:
        return ""
    if trim or (tiling and re.search(tiling, material.name)):
        return "tiling"
    nodes = material.node_tree.nodes if material.node_tree else []
    if any(n.type == "TEX_IMAGE" and n.image and n.image.source == "TILED" for n in nodes):
        return "udim"
    return ""


def set_texel_density(obj: bpy.types.Object, density: float, config: dict) -> str:
    """Scales every island of UV0 to `density` px/m (at uv.texture_size) and packs them without rescaling; if they
    don't fit in 0–1, lowers them all alike until they do. Islands on a tiling or trim material stay where they are."""
    mesh = obj.data
    if not mesh.uv_layers or not mesh.polygons:
        return "no UVs"
    size = config.get("uv", {}).get("texture_size", 2048)
    layer = mesh.uv_layers[0]
    stats = uv_stats(obj, layer)
    island = stats["island"]
    fixed = island_kinds(obj, island, config)[0]  # as check_uv_layout: they repeat, or sit on their strip, on purpose
    if fixed.all():
        return "every island is on a tiling or trim material: left as they are"
    with np.errstate(divide="ignore", invalid="ignore"):
        factor = density / texel_density(stats, size)
    factor[~np.isfinite(factor)] = 1.0  # collapsed islands and ones with no 3D area stay as they are
    _scale_islands(mesh, layer, island, factor, keep=fixed)
    reached = density
    for tries in range(_FIT_TRIES, 0, -1):
        _pack(obj, config, scale=False, hide=fixed[island])
        lo, hi = island_bounds(mesh, mesh.uv_layers[0], island)  # Edit Mode rebuilt the layers: `layer` is stale
        lo, hi = lo[~fixed].min(axis=0), hi[~fixed].max(axis=0)
        if (hi <= 1 + 1e-4).all() and (lo >= -1e-4).all():
            return f"{density:g} px/m, packed in 0–1" if reached == density else (
                f"{density:g} px/m doesn't fit in one {size} px texture: lowered to {reached:.0f} px/m, packed in 0–1")
        extent = (hi - lo).max()
        if tries == 1 or not extent > 0:  # every free island collapsed to a point (or NaN): no shrink helps
            break
        shrink = min(0.98, 0.98 / extent)  # the margins don't shrink with the islands: a little more, and pack again
        reached *= shrink
        _scale_islands(mesh, mesh.uv_layers[0], island, np.full(len(fixed), shrink), keep=fixed)
    return f"{density:g} px/m doesn't fit in one {size} px texture, nor {reached:.0f}: use a bigger texture or fewer islands"


def generate_lightmap_uv(obj: bpy.types.Object, config: dict) -> str:
    """(Re)builds UV1, the lightmap channel, with Lightmap Pack; UV0 is untouched."""
    mesh = obj.data
    if not mesh.uv_layers:
        return None  # no UV0 to sit after: check_uvs reports it
    if len(mesh.uv_layers) < 2:
        mesh.uv_layers.new(name="Lightmap")
    with _editing(obj, 1):
        bpy.ops.uv.lightmap_pack(PREF_CONTEXT="ALL_FACES", PREF_MARGIN_DIV=0.2)
    return f"Generated lightmap UV '{mesh.uv_layers[1].name}'"


def finish(steps):
    """Runs a generator of steps to the end; returns what it returns."""
    try:
        while True:
            next(steps)
    except StopIteration as end:
        return end.value


def auto_unwrap(obj: bpy.types.Object, config: dict, straighten: bool = False) -> str:
    """Hard surface unwrap: seams on sharp edges (or, with none marked, edges over
    topology.feature_angle), material borders and open borders; unwrap; then any
    island stretching past the uv limits is cut along its most bent path of edges
    (concave ones preferred: the seam hides in the crease) and unwrapped again."""
    return finish(auto_unwrap_steps(obj, config, straighten))


def auto_unwrap_steps(obj: bpy.types.Object, config: dict, straighten: bool = False):
    """auto_unwrap() a step at a time: yields what runs next, between Blender's own unwrap and
    pack calls (minutes each on a scan), so a modal operator can stop it; returns its note."""
    yield "marking seams"
    mesh = obj.data
    if not mesh.uv_layers:
        mesh.uv_layers.new(name="UVMap")
    cfg = config.get("uv", {})
    angle = math.radians(config.get("topology", {}).get("feature_angle", 30.0))
    bm = bmesh.new()
    bm.from_mesh(mesh)
    marked = any(not e.smooth for e in bm.edges)
    for e in bm.edges:
        if (e.is_boundary or (not e.smooth if marked else _bend(e) > angle)
                or len({f.material_index for f in e.link_faces}) > 1):
            e.seam = True
    bm.to_mesh(mesh)
    bm.free()

    cuts, faces = 0, np.arange(len(mesh.polygons))
    conformal = np.zeros(len(mesh.polygons), bool)
    for number in range(1, _CUT_ROUNDS + 1):
        yield f"unwrapping {len(faces)} faces, round {number} of up to {_CUT_ROUNDS}"
        conformal = _unwrap(obj, faces, conformal)
        stats = uv_stats(obj, mesh.uv_layers[0])
        bad = np.flatnonzero((stats["island_area_stretch"] > cfg.get("max_area_stretch", 0.3))
                             | (stats["island_angle_stretch"] > cfg.get("max_angle_stretch", 10.0)))
        if not len(bad):
            break
        added = _cut_islands(mesh, stats["island"], bad)
        if not added:
            break
        cuts += added
        faces = np.flatnonzero(np.isin(stats["island"], bad))  # Minimum Stretch is the slow part: redo only what was cut
    if straighten:
        yield "straightening quad islands"
        _straighten_quads(obj, uv_stats(obj, mesh.uv_layers[0])["island"])
    yield "packing"
    _pack(obj, config, scale=True)
    islands = int(face_islands(mesh, mesh.uv_layers[0]).max()) + 1 if mesh.polygons else 0
    return f"{islands} island(s)" + (f", {cuts} seam edge(s) cut to relieve stretch" if cuts else "")


def _bend(edge) -> float:
    """Angle between the normals of a 2-face edge; 0 elsewhere."""
    return edge.calc_face_angle(0.0) if len(edge.link_faces) == 2 else 0.0


def _unwrap(obj: bpy.types.Object, faces: np.ndarray, conformal: np.ndarray) -> np.ndarray:
    """Unwraps `faces` (polygon indices), leaving the other islands' UVs as they are;
    returns `conformal` (bool per face) plus the islands Minimum Stretch collapsed.
    Minimum Stretch where Blender has it, Conformal on the faces in `conformal`: in 5.2
    Minimum Stretch gave 72% of a scanned rock's triangles zero UV area, and on a
    skeleton's big closed islands it did it again every round, minutes each. Angle
    Based fixes the same islands as Conformal, but also took minutes there."""
    unwrap = bpy.ops.uv.unwrap.get_rna_type().properties
    slim = "MINIMUM_STRETCH" in unwrap["method"].enum_items.keys()  # 4.3+
    weights = {}
    if "use_weights" in unwrap.keys() and "uv_importance" in obj.vertex_groups:  # 4.3+
        weights = {"use_weights": True, "weight_group": "uv_importance"}
    with _editing(obj):
        for subset, method in ((faces[~conformal[faces]], "MINIMUM_STRETCH" if slim else "CONFORMAL"),
                               (faces[conformal[faces]], "CONFORMAL")):
            if len(subset):
                _select_faces(obj.data, subset)
                bpy.ops.uv.unwrap(method=method, margin=0.0, **weights)
    if not slim:
        return conformal
    stats = uv_stats(obj, obj.data.uv_layers[0])
    island = stats["island"]
    flat = (stats["face_uv_area"] < 1e-14) & (stats["face_area"] > 0)
    collapsed = (np.bincount(island, stats["face_area"] * flat, len(stats["island_area"])) > 0.05 * stats["island_area"])[island]
    redo = np.intersect1d(np.flatnonzero(collapsed & ~conformal), faces)
    if len(redo):
        with _editing(obj):
            _select_faces(obj.data, redo)
            bpy.ops.uv.unwrap(method="CONFORMAL", margin=0.0, **weights)
    conformal = conformal.copy()
    conformal[redo] = True
    return conformal


def _select_faces(mesh: bpy.types.Mesh, faces) -> bmesh.types.BMesh:
    """In Edit Mode: only `faces` (polygon indices) selected; returns the edit bmesh."""
    bm = bmesh.from_edit_mesh(mesh)
    bm.faces.ensure_lookup_table()
    for f in bm.faces:
        f.select_set(False)
    for index in faces:
        bm.faces[int(index)].select_set(True)
    bmesh.update_edit_mesh(mesh)
    return bm


def _cut_islands(mesh: bpy.types.Mesh, island: np.ndarray, bad: np.ndarray) -> int:
    """Marks one seam path per island in `bad`: from its most bent inner edge,
    walked both ways along the most bent, straightest edges until it meets a seam
    or an open border, which is what lets the unwrap open the island up."""
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.faces.ensure_lookup_table()
    face_island = {f: island[f.index] for f in bm.faces}
    targets = set(bad.tolist())
    inner = {}
    for e in bm.edges:
        owners = {face_island[f] for f in e.link_faces}
        if not e.seam and len(e.link_faces) == 2 and len(owners) == 1 and owners <= targets:
            inner.setdefault(owners.pop(), []).append(e)

    def score(e):
        return _bend(e) * (1.5 if not e.is_convex else 1.0)

    added = 0
    for edges in inner.values():
        start = max(edges, key=score)
        if score(start) <= 0:
            continue
        members, path = set(edges), {start}
        for end in start.verts:
            prev, v = start, end
            # shortcut: the walk is capped at the island's edge count; a smooth closed blob may get a long winding seam, which is out of hard surface scope
            while not any(e.seam or e.is_boundary for e in v.link_edges if e not in path) and len(path) < len(members):
                direction = (v.co - prev.other_vert(v).co).normalized()
                options = [e for e in v.link_edges if e in members and e not in path]
                if not options:
                    break
                prev = max(options, key=lambda e: score(e) + 0.1 * direction.dot((e.other_vert(v).co - v.co).normalized()))
                path.add(prev)
                v = prev.other_vert(v)
        for e in path:
            e.seam = True
        added += len(path)
    bm.to_mesh(mesh)
    bm.free()
    return added


def trim_strips(material, config: dict) -> list:
    """The material's trim sheet strips [(v0, v1), ...] from uv.trim_sheets (the first regex that matches), or []."""
    for pattern, strips in config.get("uv", {}).get("trim_sheets", {}).items():
        if material is not None and re.search(pattern, material.name):
            return [tuple(s) for s in strips]
    return []


def map_to_trim(obj: bpy.types.Object, strip: int, config: dict) -> str:
    """Map to Trim, from Edit Mode: the selected faces unwrapped and straightened, each island turned with its long
    side along U and scaled uniformly to fill strip `strip` (1-based, uv.trim_sheets order) from U = 0. ValueError
    (nothing changed) on a selection it can't map; back in Edit Mode with the same selection either way."""
    bpy.ops.object.mode_set(mode="OBJECT")  # writes the edit mesh, selection included, into obj.data
    mesh = obj.data
    selection = [(items, read_array(items, "select", dtype=bool)) for items in (mesh.vertices, mesh.edges, mesh.polygons)]
    try:
        chosen = selection[2][1]
        if not chosen.any():
            raise ValueError("Select the faces to map first")
        slots = [slot.material for slot in obj.material_slots] or [None]
        used = np.minimum(read_array(mesh.polygons, "material_index", dtype=np.int64)[chosen], len(slots) - 1)
        materials = {slots[i] for i in np.unique(used)}
        if len(materials) > 1:
            raise ValueError("The selected faces use several materials: map one trim material at a time")
        material = materials.pop()
        strips = trim_strips(material, config)
        name = material.name if material else "no material"
        if not strips:
            raise ValueError(f"'{name}' has no strips: add a regex for it to uv.trim_sheets")
        if not 1 <= strip <= len(strips):
            raise ValueError(f"'{name}' has {len(strips)} strip(s), not {strip}")
        if not mesh.uv_layers:
            mesh.uv_layers.new(name="UVMap")
        _unwrap(obj, np.flatnonzero(chosen), np.zeros(len(mesh.polygons), bool))
        island = face_islands(mesh, mesh.uv_layers[0])
        _square_up(mesh, island, chosen)
        _straighten_quads(obj, island, only=chosen)
        count = _fit_strip(mesh, face_islands(mesh, mesh.uv_layers[0]), chosen, *strips[strip - 1])
    finally:
        for items, selected in selection:  # _editing selects everything
            items.foreach_set("select", selected)
        bpy.ops.object.mode_set(mode="EDIT")
    v0, v1 = strips[strip - 1]
    return f"mapped {count} island(s) to strip {strip} ({v0:g}–{v1:g}) of '{name}'"


def _square_up(mesh: bpy.types.Mesh, island: np.ndarray, chosen: np.ndarray) -> None:
    """The first face of each chosen island, if a quad, made a UV rectangle: Follow Active Quads copies the active
    face's shape down the strip, so a tapered one fans the rails out (measured: 0.6947–0.7 on a 0.5–0.7 strip)."""
    layer = mesh.uv_layers[0]
    uv = read_array(layer.data, "uv", 2, np.float64)
    co = read_array(mesh.vertices, "co", 3, np.float64)[read_array(mesh.loops, "vertex_index", dtype=np.int64)]
    starts = read_array(mesh.polygons, "loop_start", dtype=np.int64)
    totals = read_array(mesh.polygons, "loop_total", dtype=np.int64)
    sides = lambda q: ((np.linalg.norm(q[1] - q[0]) + np.linalg.norm(q[2] - q[3])) / 2,
                       (np.linalg.norm(q[3] - q[0]) + np.linalg.norm(q[2] - q[1])) / 2)
    for i in np.unique(island[chosen]):
        face = np.flatnonzero(island == i)[0]  # the face _straighten_quads makes active
        if totals[face] != 4:
            continue
        corners = starts[face] + np.arange(4)
        p = uv[corners]
        (uv_w, uv_h), (w, h) = sides(p), sides(co[corners])
        scale = math.sqrt(uv_w * uv_h / (w * h)) if w * h > 0 else 1.0  # its UV area, its 3D proportions
        width, height = w * scale, h * scale
        along = (p[1] - p[0]) / max(np.linalg.norm(p[1] - p[0]), 1e-12)
        across = np.array([-along[1], along[0]]) * np.sign(np.dot(p[3] - p[0], (-along[1], along[0])) or 1)
        uv[corners] = p[0] + np.array([[0, 0], [width, 0], [width, height], [0, height]]) @ np.array([along, across])
    layer.data.foreach_set("uv", uv.astype(np.float32).ravel())
    mesh.update()


def _fit_strip(mesh: bpy.types.Mesh, island: np.ndarray, chosen: np.ndarray, v0: float, v1: float) -> int:
    """Each island of the chosen faces: its smallest bounding box turned axis-aligned, long side along U (a quarter
    turn, never a mirror), then scaled uniformly to fill v0..v1 and moved to U = 0."""
    layer = mesh.uv_layers[0]
    uv = read_array(layer.data, "uv", 2, np.float64)
    corner_island = np.repeat(island, read_array(mesh.polygons, "loop_total", dtype=np.int64))
    picked = np.unique(island[chosen])
    for i in picked:  # ponytail: one pass over the corners per island; fine for a hand selection
        corners = corner_island == i
        points = uv[corners]
        angle = mathutils.geometry.box_fit_2d(points.tolist())
        points = points @ np.array(mathutils.Matrix.Rotation(angle, 2)).T
        if np.ptp(points[:, 1]) > np.ptp(points[:, 0]):
            points = points[:, ::-1] * (1, -1)
        height = np.ptp(points[:, 1])
        uv[corners] = (points - points.min(axis=0)) * ((v1 - v0) / height if height > 1e-9 else 1.0) + (0.0, v0)
    layer.data.foreach_set("uv", uv.astype(np.float32).ravel())
    mesh.update()
    return len(picked)


def _straighten_quads(obj: bpy.types.Object, island: np.ndarray, only: np.ndarray = None) -> None:
    """Follow Active Quads on every all-quad island: its edge loops become straight UV lines. Selects one island
    at a time without touching the rest: deselecting the whole mesh per island took 85 s on 8,475 islands (4.7 s
    now, same UVs). A single face is its own reference, so it's skipped."""
    mesh = obj.data
    quads = read_array(mesh.polygons, "loop_total", dtype=np.int64) == 4
    order = np.argsort(island, kind="stable")
    with _editing(obj):
        bpy.ops.mesh.select_all(action="DESELECT")
        bm = bmesh.from_edit_mesh(mesh)
        bm.faces.ensure_lookup_table()
        for faces in np.split(order, np.flatnonzero(np.diff(island[order])) + 1):
            if len(faces) < 2 or not quads[faces].all() or (only is not None and not only[faces].all()):
                continue
            for i in faces:
                bm.faces[int(i)].select_set(True)
            bm.faces.active = bm.faces[int(faces[0])]
            bpy.ops.uv.follow_active_quads(mode="LENGTH_AVERAGE")
            bm = bmesh.from_edit_mesh(mesh)  # read again: the operator may have rebuilt the edit bmesh
            bm.faces.ensure_lookup_table()
            for i in faces:
                bm.faces[int(i)].select_set(False)
        bpy.ops.mesh.select_all(action="SELECT")

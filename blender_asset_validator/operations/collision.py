"""Generate Collision: a convex hull, box, capsule or sphere around an asset (or some of its faces), named the
way the engine profile reads collisions (collision.names). Every shape is the convex hull of a point set."""
import bmesh
import bpy
import numpy as np

from ..core.mesh_utils import read_array

_MIN_THICKNESS = 0.01  # metres


def generate_collision(obj: bpy.types.Object, shape: str, config: dict, faces=None) -> bpy.types.Object:
    """The collision object, with obj's transform; from the mesh that exports, or from obj.data's `faces` (indices).
    ValueError (nothing made) when the profile has no name for the shape."""
    template = config.get("collision", {}).get("names", {}).get(shape.lower())
    if not template:
        names = config.get("collision", {}).get("names")
        raise ValueError(f"This profile has no {shape.lower()} collision: use {' or '.join(n.title() for n in names)}" if names
                         else "Choose an Engine first: the profile names no collision meshes")
    points = _points(obj, faces)
    if not len(points):
        raise ValueError(f"'{obj.name}' has no vertices to wrap")
    points = _thickened(points)
    if shape == "HULL":
        points = _capped_hull(points, config.get("collision", {}).get("max_hull_verts", 0))
    else:
        points = {"BOX": _box, "CAPSULE": _capsule, "SPHERE": _sphere}[shape](points)
    mesh = bpy.data.meshes.new(template.format(owner=obj.name, n=1))
    _hull(points).to_mesh(mesh)
    return _place(obj, mesh, template)


def _points(obj, faces) -> np.ndarray:
    if faces is None:
        evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = evaluated.to_mesh()
        try:
            return read_array(mesh.vertices, "co", 3, np.float64)
        finally:
            evaluated.to_mesh_clear()
    vertex = sorted({v for i in faces for v in obj.data.polygons[i].vertices})
    return read_array(obj.data.vertices, "co", 3, np.float64)[vertex]


def _thickened(points: np.ndarray) -> np.ndarray:
    """A flat point set (a floor tile, a card) given _MIN_THICKNESS across it: a hull with no volume can't be
    cooked into a convex shape, so the engine drops it."""
    if len(points) < 3:
        return points
    _, _, axes = np.linalg.svd(points - points.mean(0), full_matrices=False)
    across = axes[-1]
    depth = np.ptp(points @ across)
    if depth >= _MIN_THICKNESS:
        return points
    offset = across * (_MIN_THICKNESS - depth) / 2
    return np.vstack([points - offset, points + offset])


def _hull(points) -> bmesh.types.BMesh:
    bm = bmesh.new()
    for p in points:
        bm.verts.new(p)
    result = bmesh.ops.convex_hull(bm, input=bm.verts[:])
    loose = list({v for v in result["geom_interior"] + result["geom_unused"] if isinstance(v, bmesh.types.BMVert)})
    bmesh.ops.delete(bm, geom=loose, context="VERTS")
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return bm


def _capped_hull(points: np.ndarray, cap: int) -> np.ndarray:
    """The hull's vertices; past `cap`, the `cap` of them farthest apart, pushed out from their centre until their
    hull holds every point again: still convex and enclosing, a little looser than the full hull."""
    bm = _hull(points)
    corners = np.array([v.co[:] for v in bm.verts])
    bm.free()
    if not cap or len(corners) <= cap:
        return corners
    # In the cloud's whitened frame (a linear map: convex and enclosing stay so), a plank is as round as a ball:
    # pushed out uniformly in world space, a 4 x 0.5 x 0.2 plank's hull came out 1.7 times the full hull's volume
    mid = corners.mean(0)
    _, spread, axes = np.linalg.svd(corners - mid, full_matrices=False)
    frame = axes.T / np.maximum(spread, spread.max() * 1e-6)
    corners, points = (corners - mid) @ frame, (points - mid) @ frame
    chosen = [int(np.argmax(np.linalg.norm(corners - corners.mean(0), axis=1)))]
    gap = np.linalg.norm(corners - corners[chosen[0]], axis=1)
    while len(chosen) < cap:  # farthest point sampling
        chosen.append(int(np.argmax(gap)))
        gap = np.minimum(gap, np.linalg.norm(corners - corners[chosen[-1]], axis=1))
    kept = corners[chosen]
    centre = kept.mean(0)
    bm = _hull(kept)
    normals = np.array([f.normal[:] for f in bm.faces])
    reach = np.array([np.dot(f.normal, f.verts[0].co) for f in bm.faces]) - normals @ centre
    bm.free()
    # ponytail: one uniform push-out, ~1.2x the full hull's volume on smooth shapes, up to ~1.9x on a noisy cloud;
    # pushing each plane out on its own (a half-space intersection) would be tight
    scale = max(1.0, float(((points - centre) @ normals.T / reach).max()))
    return (centre + (kept - centre) * scale) @ np.linalg.inv(frame) + mid


def _box(points: np.ndarray) -> np.ndarray:
    lo, hi = points.min(0), points.max(0)
    return np.array([[(lo, hi)[i >> k & 1][k] for k in range(3)] for i in range(8)])


def _sphere(points: np.ndarray) -> np.ndarray:
    centre = (points.min(0) + points.max(0)) / 2  # the engine reads a sphere as its vertices' bounds
    return centre + _ball(16, 8) * np.linalg.norm(points - centre, axis=1).max()


def _capsule(points: np.ndarray) -> np.ndarray:
    """Along the longest local axis (the engine reads a capsule from its bounds, so a turned one would read wrong)."""
    lo, hi = points.min(0), points.max(0)
    axis = int(np.argmax(hi - lo))
    centre = (lo + hi) / 2
    rel = points - centre
    t, rho = rel[:, axis], np.linalg.norm(np.delete(rel, axis, axis=1), axis=1)
    radius = rho.max()
    room = np.sqrt(np.maximum(radius ** 2 - rho ** 2, 0))
    top, bottom = (t - room).max(), (t + room).min()  # the shortest segment whose caps still reach every point
    if bottom > top:
        top = bottom = (top + bottom) / 2
        radius = np.linalg.norm(rel - np.eye(3)[axis] * top, axis=1).max()
    ball = _ball(16, 8) * radius
    ball[:, 2] += np.where(ball[:, 2] >= 0, top, bottom)
    ball = np.vstack([ball, ball[np.isclose(ball[:, 2], top)] - (0, 0, top - bottom)])  # both equators: bounds = 2r
    return centre + np.roll(ball, axis - 2, axis=1)


def _ball(segments: int, rings: int) -> np.ndarray:
    """Unit sphere points with poles on Z and an equator ring, so its bounds are exactly ±1."""
    lat = np.linspace(-np.pi / 2, np.pi / 2, rings + 1)[1:-1]
    lon = np.linspace(0, 2 * np.pi, segments, endpoint=False)
    ring = np.stack([np.outer(np.cos(lat), np.cos(lon)), np.outer(np.cos(lat), np.sin(lon)),
                     np.repeat(np.sin(lat)[:, None], segments, 1)], -1).reshape(-1, 3)
    return np.vstack([ring, [(0, 0, -1), (0, 0, 1)]])


def _place(obj, mesh, template: str) -> bpy.types.Object:
    """A new object with the next free index, or, for a name without one, the existing collision's mesh replaced."""
    n = 1
    while "{n" in template and template.format(owner=obj.name, n=n) in bpy.data.objects:
        n += 1
    name = template.format(owner=obj.name, n=n)
    col = bpy.data.objects.get(name)
    if col is None:
        col = bpy.data.objects.new(name, mesh)
        for collection in obj.users_collection:
            collection.objects.link(col)
        col.display_type = "WIRE"
    else:
        old, col.data = col.data, mesh
        if not old.users:
            bpy.data.meshes.remove(old)
    mesh.name = name
    col.matrix_world = obj.matrix_world.copy()
    return col

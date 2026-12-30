"""Generate Collision: a convex hull, box, capsule or sphere around an asset (or some of its faces), named the
way the engine profile reads collisions (collision.names). Every shape is the convex hull of a point set;
Decompose makes several, one per convex part CoACD finds."""
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import bmesh
import bpy
import numpy as np

from ..core.mesh_utils import read_array

_MIN_THICKNESS = 0.01  # metres
_WORKER = Path(__file__).with_name("decompose_worker.py")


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


def coacd_site():
    """The folder CoACD is installed in (its wheel ships with the extension), or None."""
    spec = importlib.util.find_spec("coacd")
    return os.path.dirname(os.path.dirname(spec.origin)) if spec and spec.origin else None


def decompose_site(config: dict) -> str:
    """CoACD's folder, once the profile can name several hulls per asset; ValueError says why not."""
    template = config.get("collision", {}).get("names", {}).get("hull")
    if not template:
        raise ValueError("Choose an Engine first: the profile names no collision meshes")
    if "{n" not in template:
        raise ValueError(f"This profile names one hull per asset ({template.format(owner='<asset>')}): use Generate Collision > Hull")
    site = coacd_site()
    if site is None:
        raise ValueError("CoACD isn't installed: it comes with the extension's wheels (see the README)")
    return site


def decompose_steps(obj: bpy.types.Object, config: dict, site: str):
    """Generator: yields while CoACD (in `site`, from decompose_site) splits the mesh that exports into convex parts
    in its own process (closing it kills that process); returns the collision objects, one hull per part.
    ValueError: nothing made."""
    cfg = config.get("collision", {})
    template = cfg["names"]["hull"]
    co, tris = _triangles(obj)
    if not len(tris):
        raise ValueError(f"'{obj.name}' has no faces to decompose")
    folder = tempfile.mkdtemp(prefix="asset_validator_")
    src, dst, log = (os.path.join(folder, name) for name in ("in.npz", "out.npz", "log.txt"))
    try:
        np.savez(src, co=co, tris=tris, threshold=cfg.get("decompose_threshold", 0.05), max_hulls=cfg.get("max_hulls", 8))
        with open(log, "w") as err:
            proc = subprocess.Popen([sys.executable, "-I", "-X", "utf8", str(_WORKER), site, src, dst],
                                    stdin=subprocess.PIPE, stdout=err, stderr=err,  # its stdin closing tells it Blender died
                                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            while proc.poll() is None:
                yield "CoACD is splitting it into convex parts"
        finally:
            if proc.poll() is None:  # Esc: the generator is closed mid-run
                proc.kill()
                proc.wait()
            proc.stdin.close()
        if proc.returncode or not os.path.exists(dst):
            with open(log, encoding="utf-8", errors="replace") as err:  # the worker runs with -X utf8
                why = (err.read().strip().splitlines() or [f"exit code {proc.returncode}"])[-1]
            raise ValueError(f"CoACD failed on '{obj.name}': {why}")
        with np.load(dst) as out:
            parts = np.split(out["co"], np.cumsum(out["counts"])[:-1]) if len(out["counts"]) else []
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    cap, made = cfg.get("max_hull_verts", 0), []
    for points in parts:
        if len(points) >= 4:
            mesh = bpy.data.meshes.new(template.format(owner=obj.name, n=1))
            _hull(_capped_hull(_thickened(points), cap)).to_mesh(mesh)
            made.append(_place(obj, mesh, template))
    if not made:
        raise ValueError(f"CoACD returned no parts for '{obj.name}'")
    return made


def _triangles(obj):
    """Vertices and triangles of the mesh that exports."""
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    mesh = evaluated.to_mesh()
    try:
        mesh.calc_loop_triangles()
        return (read_array(mesh.vertices, "co", 3, np.float64),
                read_array(mesh.loop_triangles, "vertices", 3, np.int64))
    finally:
        evaluated.to_mesh_clear()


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
    d = points @ across
    if np.ptp(d) >= _MIN_THICKNESS:
        return points
    # Only the outline, laid on the mid plane: Blender's convex hull crashed on two layers of a 25k-vertex grid
    rim = points - np.outer(d - (d.max() + d.min()) / 2, across)
    rim = rim[_outline(rim @ axes[:2].T)]
    offset = across * _MIN_THICKNESS / 2
    return np.vstack([rim - offset, rim + offset])


def _outline(uv: np.ndarray) -> list:
    """Indices of the corners of the 2D points' convex outline (Andrew's monotone chain)."""
    order = np.lexsort((uv[:, 1], uv[:, 0]))

    def half(indices):
        chain = []
        for i in indices:
            while len(chain) >= 2:
                (ax, ay), (bx, by), (cx, cy) = uv[chain[-2]], uv[chain[-1]], uv[i]
                if (bx - ax) * (cy - ay) - (by - ay) * (cx - ax) > 0:
                    break
                chain.pop()
            chain.append(i)
        return chain[:-1]
    return half(order) + half(order[::-1])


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

from types import SimpleNamespace
from typing import List, Optional

import bpy
import bmesh
import numpy as np

from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

from ..core.mesh_utils import modifiers_off, read_array, to_world
from .topology import loose_parts
from .uvs import _components


def fix_degenerate_faces(obj: bpy.types.Object, config: dict) -> Optional[str]:
    """Fixer for check_degenerate_faces, on the faces it reports only: merges each
    one's coincident vertices, dissolves its zero-length edges, then deletes any
    still under the area epsilon. Never the whole mesh: welding everything fused
    separate parts lying closer than the merge distance (a car's glass layers)
    into non-manifold, misoriented shells — 30 bad faces cost 615."""
    cfg = config.get("optimization", {})
    area_epsilon = config.get("geometry", {}).get("degenerate_face_area_epsilon", 1e-10)
    mesh = obj.data
    before = len(mesh.polygons)
    if not (read_array(mesh.polygons, "area") <= area_epsilon).any():  # the check's measure: nothing to fix, no bmesh round trip
        return None

    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.faces.ensure_lookup_table()
    # The check's own measure as well: a quad folded onto itself reads 0 in polygon.area but 1.8e-9 in bmesh
    reported = {bm.faces[p.index] for p in mesh.polygons if p.area <= area_epsilon}

    def degenerate():
        return [face for face in bm.faces if face in reported or face.calc_area() <= area_epsilon]

    if cfg.get("merge_by_distance", True):
        faces = degenerate()
        edges = {edge for face in faces for edge in face.edges}
        dist = cfg.get("merge_distance", 0.0001)
        target = {}  # each face's vertices with each other, never with its neighbours'; one weld for them all,
        # as a remove_doubles per face walked the whole mesh each time (a scan's 12k faces never finished)

        def root(v):
            while v in target:
                v = target[v]
            return v
        for face in faces:
            verts = list(face.verts)
            for i, v in enumerate(verts):
                rv = root(v)
                for u in verts[:i]:
                    ru = root(u)
                    if ru is not rv and (rv.co - ru.co).length <= dist:
                        target[rv] = ru
                        break
        if target:
            bmesh.ops.weld_verts(bm, targetmap={v: root(v) for v in target})
        # A face the merge collapsed leaves its unshared edges loose, as deleting it would not
        bmesh.ops.delete(bm, geom=[e for e in edges if e.is_valid and not e.link_faces], context="EDGES")

    if cfg.get("fix_degenerate_faces", True):
        faces = degenerate()
        edges = list({edge for face in faces for edge in face.edges})
        # by position: dissolve_degenerate rebuilds the vertices and edges it touches
        spots = {v.co.to_tuple() for face in faces for v in face.verts}
        bmesh.ops.dissolve_degenerate(bm, dist=cfg.get("degenerate_merge_distance", 0.0001), edges=edges)
        # Collinear faces with long edges survive dissolve_degenerate but still fail the check
        leftovers = degenerate()
        if leftovers:
            bmesh.ops.delete(bm, geom=leftovers, context="FACES_ONLY")
        if spots:  # what both leave loose (a lone collinear quad), not what the mesh already had
            bmesh.ops.delete(bm, geom=[e for e in bm.edges if not e.link_faces and
                                       all(v.co.to_tuple() in spots for v in e.verts)], context="EDGES")
            bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_edges and v.co.to_tuple() in spots], context="VERTS")

    bm.to_mesh(mesh)
    mesh.update()
    bm.free()

    removed = before - len(mesh.polygons)
    if not removed:
        return None
    return f"removed {removed} degenerate face(s)"


def fix_normals(obj: bpy.types.Object, config: dict) -> Optional[str]:
    """Fixer for check_normals: flips exactly the faces it reported. Custom normals are read before and
    written back: the flip regroups the smooth fans and scrambles the neighbours' ones, and a transfer
    blurs hard edges (a cube's went 90° off). A flipped face keeps its own, turned to face out with it."""
    mesh = obj.data
    custom = mesh.has_custom_normals
    if custom:
        normals = read_array(mesh.corner_normals, "vector", 3)
        old_vert = read_array(mesh.loops, "vertex_index", dtype=np.int64)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    wrong, _, _ = wrong_way_faces(bm)
    bm.faces.ensure_lookup_table()
    bmesh.ops.reverse_faces(bm, faces=[bm.faces[i] for i in wrong])
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    if wrong and custom:
        new_vert = read_array(mesh.loops, "vertex_index", dtype=np.int64)
        old = normals.copy()
        for i in wrong:  # same faces, same corner slots; only their order inside each flipped face changed
            poly = mesh.polygons[i]
            corners = range(poly.loop_start, poly.loop_start + poly.loop_total)
            by_vert = {old_vert[c]: old[c] for c in corners}
            for c in corners:
                n = by_vert[new_vert[c]]
                normals[c] = n if n.dot(poly.normal) >= 0 else -n
        mesh.normals_split_custom_set(normals.tolist())  # a list: a numpy array is parsed row by row, 6x slower
    return f"flipped {len(wrong)} face(s)" if wrong else None


def wrong_way_faces(bm: bmesh.types.BMesh) -> tuple:
    """(indices of faces pointing against most of their part, of faces on closed parts pointing inward,
    of edges where the surface can't be oriented). Inward goes by signed volume: recalc_face_normals only
    guesses the outside and turned a 10-face cone inside out. It's apart: usually on purpose (room, skydome)."""
    wrong, inward, twisted = _orientation(bm)
    unorientable = []
    # A face still wrong once flipped has no right side (flaps off an edge with 3+ faces in a decimated papercraft
    # robot): Fix would flip it forever. Retried until the faces Fix flips are exactly the ones tested
    # ponytail: re-checks the whole mesh (4 -> 8 s on a 564k scan, only when faces are wrong); copy just the
    # parts holding them if that matters
    while wrong:
        test = bm.copy()
        test.faces.ensure_lookup_table()
        bmesh.ops.reverse_faces(test, faces=[test.faces[i] for i in wrong])
        still = set(_orientation(test)[0]) & set(wrong)
        test.free()
        if not still:
            break
        unorientable += still
        wrong = [i for i in wrong if i not in still]
    bm.faces.ensure_lookup_table()
    twisted += sorted({e.index for i in unorientable for e in bm.faces[i].edges if len(e.link_faces) > 2} - set(twisted))
    return wrong, inward, twisted


def _orientation(bm: bmesh.types.BMesh) -> tuple:
    """wrong_way_faces, without checking that flipping clears each wrong face."""
    bm.normal_update()
    before = [f.normal.copy() for f in bm.faces]
    work = bm.copy()  # same element order as bm
    bmesh.ops.recalc_face_normals(work, faces=work.faces)
    work.normal_update()
    work.faces.ensure_lookup_table()
    flips = {i for i, (f, n) in enumerate(zip(work.faces, before)) if f.normal.dot(n) < 0}
    twisted = [e.index for e in work.edges if len(e.link_loops) == 2 and e.link_loops[0].vert is e.link_loops[1].vert]

    bm.faces.index_update()
    wrong, inward = [], []
    for part in loose_parts(bm):
        flipped = [f.index for f in part if f.index in flips]
        kept = [f.index for f in part if f.index not in flips]
        # The fewer are odd, even on a closed part: a room with one stray face stays a room. Fixed, the part
        # points the way recalc put it (sign 1) or the opposite
        odd, rest, sign = (flipped, kept, 1) if len(flipped) <= len(kept) else (kept, flipped, -1)
        wrong.extend(odd)
        # ponytail: a flat closed shell (welded double-sided card) has ~0 volume, so its inward warning is a
        # coin toss; compare the volume against the part's area if one turns up
        closed = all(len(e.link_faces) == 2 for f in part for e in f.edges)
        if closed and sign * _signed_volume([work.faces[f.index] for f in part]) < 0:
            inward.extend(rest)
    work.free()
    return sorted(wrong), sorted(inward), twisted


def _signed_volume(faces) -> float:
    """Volume a closed surface encloses: positive when its faces point outward."""
    origin = faces[0].verts[0].co.copy()  # a point on it: no float cancellation far from the world origin
    return sum((f.verts[0].co - origin).dot(f.normal) * f.calc_area() for f in faces) / 3


def delete_loose(obj: bpy.types.Object, config: dict) -> Optional[str]:
    """Fixer for check_manifold: vertices and edges without faces."""
    mesh = obj.data
    bm = bmesh.new()
    bm.from_mesh(mesh)
    edges = [e for e in bm.edges if not e.link_faces]
    bmesh.ops.delete(bm, geom=edges, context="EDGES")
    verts = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=verts, context="VERTS")
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    return f"deleted {len(verts)} loose vertex(es), {len(edges)} loose edge(s)" if verts or edges else None


def warped_quads(mesh: bpy.types.Mesh, max_warp: float) -> List[int]:
    """Indices of quads bent more than max_warp radians."""
    quads, warp = quad_warps(mesh)
    return quads[warp > max_warp].tolist()


def quad_warps(mesh: bpy.types.Mesh) -> tuple:
    """(indices of the quads, angle in radians between the two triangles of each,
    split on its flatter diagonal: 0 = planar)."""
    sizes = read_array(mesh.polygons, "loop_total", dtype=np.int64)
    quads = np.flatnonzero(sizes == 4)
    starts = read_array(mesh.polygons, "loop_start", dtype=np.int64)[quads]
    corner_vert = read_array(mesh.loops, "vertex_index", dtype=np.int64)
    co = read_array(mesh.vertices, "co", 3, np.float64)
    a, b, c, d = (co[corner_vert[starts + k]] for k in range(4))
    return quads, np.minimum(_fold(a, b, c, d), _fold(b, c, d, a))


def _fold(p, q, r, s) -> np.ndarray:
    """Angle between triangles pqr and prs (rows of points), which share diagonal pr; 0 where one has no area."""
    n1, n2 = np.cross(q - p, r - p), np.cross(r - p, s - p)
    lengths = np.linalg.norm(n1, axis=1) * np.linalg.norm(n2, axis=1)
    cos = np.divide((n1 * n2).sum(axis=1), lengths, out=np.ones(len(p)), where=lengths > 0)
    return np.arccos(np.clip(cos, -1.0, 1.0))


def triangulate_warped(obj: bpy.types.Object, max_warp: float) -> Optional[str]:
    """Fixer for check_quad_planarity: split warped quads now, so the engine
    and the baker can't each pick a different diagonal. Finds them again: an
    earlier fix in the same Fix All may have renumbered the faces."""
    mesh = obj.data
    indices = warped_quads(mesh, max_warp)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.faces.ensure_lookup_table()
    faces = [bm.faces[i] for i in indices]
    tris = bmesh.ops.triangulate(bm, faces=faces, quad_method="BEAUTY")["faces"]
    # A quad lying over a triangle on three corners (or over another quad) splits into a copy of it,
    # and a duplicate face makes the mesh invalid: keep one of each
    copies = []
    for tri in tris:
        verts = set(tri.verts)
        if any(f is not tri and f not in copies and set(f.verts) == verts for f in tri.verts[0].link_faces):
            copies.append(tri)
    bmesh.ops.delete(bm, geom=copies, context="FACES_ONLY")
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    if not faces:
        return None
    return f"triangulated {len(faces)} warped quad(s)" + (f", dropped {len(copies)} that copied a face already there" if copies else "")


def surface_faults(obj: bpy.types.Object, weld: float, min_piece: float) -> dict:
    """On the mesh that exports, in world metres: faces lying on another facing the same way ("overlapping"),
    faces passing through their own piece ("intersecting"), vertices resting on an open edge that isn't theirs,
    on a surface that carries on from the edge's face ("t_junctions", vertex indices), and pieces under
    `min_piece` across ("tiny"). Face indices otherwise."""
    m = _exported(obj)
    co, tris, tri_face, edges = m.co, m.tris, m.tri_face, m.edges
    none = np.empty(0, np.int64)
    if not len(tris):
        return dict(overlapping=none, intersecting=none, t_junctions=none, tiny=none)
    # Centred: the BVH and KD-tree keep float32, a few µm off at 100 m from the origin, wider than the 1 µm the
    # overlap test needs. shortcut: an object over ~40 m across loses it at its ends, split it if that matters
    co = m.co = co - co.mean(0)
    piece = _components(len(co), edges[:, 0], edges[:, 1])
    tree = BVHTree.FromPolygons(co.tolist(), tris.tolist(), all_triangles=True)
    corners = co[tris]
    normal = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-30)

    # Each triangle's centre against what lies within `weld` of it: inside another face (the nearest point
    # straight below, not clamped to its rim as a coplanar neighbour's is), facing the same way
    near = tree.find_nearest_range
    hits = [(t, u, *loc) for t, c in enumerate(corners.mean(1).tolist()) for loc, _, u, _ in near(c, weld) if u != t]
    hits = np.array(hits, np.float64).reshape(-1, 5)
    t, u = hits[:, 0].astype(np.int64), hits[:, 1].astype(np.int64)
    offset = corners[t].mean(1) - hits[:, 2:]
    along = np.abs((offset * normal[u]).sum(1))
    sideways = np.sqrt(np.maximum((offset ** 2).sum(1) - along ** 2, 0))
    lying = (tri_face[t] != tri_face[u]) & ((normal[t] * normal[u]).sum(1) > 0.99) & (sideways <= weld * 0.01)
    overlapping = np.unique(np.concatenate([tri_face[t[lying]], tri_face[u[lying]]]))

    # Crossing pairs in one piece; pieces passing through each other are kitbash. Pairs with a corner in common
    # (by position: an Edge Split leaves neighbours apart in index only) just touch
    pairs = np.array(tree.overlap(tree), np.int64).reshape(-1, 2)
    a, b = pairs[:, 0], pairs[:, 1]
    gap = np.linalg.norm(corners[a][:, :, None] - corners[b][:, None, :], axis=3).min((1, 2))
    crossing = (a < b) & (tri_face[a] != tri_face[b]) & (piece[tris[a, 0]] == piece[tris[b, 0]]) & (gap > weld)
    intersecting = np.unique(np.concatenate([tri_face[a[crossing]], tri_face[b[crossing]]]))

    return dict(overlapping=overlapping, intersecting=intersecting,
                t_junctions=_t_junctions(m, weld),
                tiny=_tiny_pieces(co, tris, tri_face, piece, min_piece))


def delete_tiny_pieces(obj: bpy.types.Object, config: dict) -> Optional[str]:
    """Fixer for check_surface's tiny pieces, found again now (no modifiers: the exported faces are obj.data's)."""
    if obj.modifiers:  # added since the check: the exported indices aren't obj.data's any more
        return None
    m = _exported(obj)
    faces = _tiny_pieces(m.co, m.tris, m.tri_face, _components(len(m.co), m.edges[:, 0], m.edges[:, 1]),
                         config.get("geometry", {}).get("min_piece_size", 0.001))
    if not len(faces):
        return None
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=list({v for i in faces.tolist() for v in bm.faces[i].verts}), context="VERTS")
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return f"deleted {len(faces)} face(s) of pieces under the minimum size"


def _exported(obj) -> SimpleNamespace:
    """The mesh that exports: world vertices, triangles and each one's face, edges, the open ones (one face),
    and local normals, per vertex and of each open edge's face. Not posed: the rest mesh exports with the skin."""
    with modifiers_off(obj, ("ARMATURE",)):
        evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
        mesh = evaluated.to_mesh()
        try:
            mesh.calc_loop_triangles()
            edges = read_array(mesh.edges, "vertices", 2, np.int64)
            loop_edge = read_array(mesh.loops, "edge_index", dtype=np.int64)
            loop_face = np.repeat(np.arange(len(mesh.polygons)), read_array(mesh.polygons, "loop_total", dtype=np.int64))
            is_open = np.bincount(loop_edge, minlength=len(edges)) == 1
            edge_face = np.zeros(len(edges), np.int64)
            edge_face[loop_edge] = loop_face  # an open edge has one face, so whichever loop wins is it
            return SimpleNamespace(
                co=to_world(read_array(mesh.vertices, "co", 3, np.float64), obj.matrix_world),
                tris=read_array(mesh.loop_triangles, "vertices", 3, np.int64),
                tri_face=read_array(mesh.loop_triangles, "polygon_index", dtype=np.int64), edges=edges,
                open_edges=edges[is_open], vertex_normal=read_array(mesh.vertex_normals, "vector", 3, np.float64),
                open_face_normal=read_array(mesh.polygon_normals, "vector", 3, np.float64)[edge_face[is_open]])
        finally:
            evaluated.to_mesh_clear()


def _t_junctions(m: SimpleNamespace, weld) -> np.ndarray:
    """Vertices of open edges lying on another open edge, away from its ends, where the vertex's surface carries
    on from the edge's face (within ~25°): a part resting on another at an angle shows no crack."""
    co, open_edges = m.co, m.open_edges
    if not len(open_edges):
        return np.empty(0, np.int64)
    ends = np.unique(open_edges)
    kd = KDTree(len(ends))
    for i, v in enumerate(co[ends].tolist()):
        kd.insert(v, i)
    kd.balance()
    p, q = co[open_edges[:, 0]], co[open_edges[:, 1]]
    reach = (np.linalg.norm(q - p, axis=1) / 2 + weld).tolist()
    hits = np.array([(e, i) for e, m in enumerate(((p + q) / 2).tolist()) for _, i, _ in kd.find_range(m, reach[e])],
                    np.int64).reshape(-1, 2)
    e, v = hits[:, 0], ends[hits[:, 1]]
    seg, rel = q[e] - p[e], co[v] - p[e]
    t = (rel * seg).sum(1) / np.maximum((seg ** 2).sum(1), 1e-30)
    off = np.linalg.norm(rel - t[:, None] * seg, axis=1)
    away = (np.linalg.norm(rel, axis=1) > weld) & (np.linalg.norm(co[v] - q[e], axis=1) > weld)
    # shortcut: local normals; a non-uniform scale bends the angle a little, fine for a 25° tolerance
    carries_on = np.abs((m.vertex_normal[v] * m.open_face_normal[e]).sum(1)) > 0.9
    return np.unique(v[(t > 0) & (t < 1) & (off < weld) & away & carries_on])


def _tiny_pieces(co, tris, tri_face, piece, min_piece) -> np.ndarray:
    """Faces of pieces whose box diagonal is under min_piece, unless every piece is (then it's the scale)."""
    if not len(tris):
        return np.empty(0, np.int64)
    used = np.unique(tris)
    label = piece[used]
    order = np.argsort(label, kind="stable")
    label, pts = label[order], co[used][order]
    starts = np.flatnonzero(np.r_[True, label[1:] != label[:-1]])
    size = np.linalg.norm(np.maximum.reduceat(pts, starts) - np.minimum.reduceat(pts, starts), axis=1)
    if (size < min_piece).all():
        return np.empty(0, np.int64)
    return np.unique(tri_face[np.isin(piece[tris[:, 0]], label[starts][size < min_piece])])

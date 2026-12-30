import sys, os, traceback, math
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
OUT_DIR = os.path.join(HERE, "_out")
os.makedirs(OUT_DIR, exist_ok=True)
OUT = os.path.join(OUT_DIR, os.path.splitext(os.path.basename(__file__))[0] + ".txt")
sys.path.insert(0, REPO)
out = open(OUT, "w", encoding="utf-8")
def say(m): out.write(m + "\n"); out.flush()
def check(name, cond, extra=""): say(f"{'PASS' if cond else 'FAIL'}  {name}  {extra}")
import bpy, bmesh
from mathutils import Vector
try:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    import blender_asset_validator as bav
    from blender_asset_validator.operations import topology as topo, lod as lod_ops, cleanup
    from blender_asset_validator.core import engine
    bav.register(); CFG = engine.load_config()
    def mk(name, bm, smooth=False):
        me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
        for p in me.polygons: p.use_smooth = smooth
        o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o); return o
    def tris(m): return sum(len(p.vertices) - 2 for p in m.polygons)
    def _bm(o): b = bmesh.new(); b.from_mesh(o.data); return b

    # 3+ faces on an edge (a fin) and two shells touching at one vertex: cut open, then remeshed
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=1.0)
    e = next(e for e in bm.edges if e.verts[0].co.z > 0.5 and e.verts[1].co.z > 0.5)
    tip = bm.verts.new(e.verts[0].co * 1.5); bm.faces.new([e.verts[0], e.verts[1], tip])
    top = max(bm.verts, key=lambda v: v.co.z).co.copy()
    ret = bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=8, radius=0.5)
    low = min(ret["verts"], key=lambda v: v.co.z)
    bmesh.ops.translate(bm, verts=ret["verts"], vec=top - low.co)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)  # spheres now share the pole vertex
    nm = mk("NonManifold", bm)
    check("fixture is non-manifold", any(topo._manifold_problems(_bm(nm)).values()))
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=1.0)
    bmesh.ops.reverse_faces(bm, faces=[f for f in bm.faces if f.calc_center_median().x > 0])
    fl = mk("Flipped", bm)
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=1.0)
    bmesh.ops.split_edges(bm, edges=bm.edges)
    sp = mk("SplitFbx", bm, smooth=True)
    for o, should_work in ((nm, True), (fl, True), (sp, True)):
        try:
            n, note = topo.retopologize(o, 0.5, False, 1e-4); ok = True
            msg = f"{len(n.data.polygons)} quads"
        except RuntimeError as e:
            ok, msg = False, str(e)
        leftover = f"{o.name}_Retopo" in bpy.data.objects
        check(f"retopo {o.name}: {'works after repair' if should_work else 'fails with diagnosis'}",
              ok == should_work and leftover == should_work and (should_work or "3+ faces" in msg), msg[:140])
    def glass(name, thickness, scale):
        # thin closed glass panel: curved box, local units; object scaled like a cm FBX import
        bm = bmesh.new(); bm.loops.layers.uv.new(); bmesh.ops.create_cube(bm, size=1.0, calc_uvs=True)
        bmesh.ops.subdivide_edges(bm, edges=bm.edges, cuts=12, use_grid_fill=True)
        for v in bm.verts:
            v.co.x *= 2; v.co.z = v.co.z * thickness + 0.3 * v.co.x ** 2
        o = mk(name, bm, smooth=True); o.scale = (scale,) * 3; return o
    for name, thickness, scale in (("GlassThin", 1e-4, 1.0), ("GlassCmScaled", 1e-3, 0.01)):
        g = glass(name, thickness, scale)
        try:
            n, note = topo.retopologize(g, 0.5, False, 1e-4)
            check(f"retopo {name}: thin shell not fused by welding", len(n.data.polygons) > 0, f"{len(n.data.polygons)} quads; {note}")
        except RuntimeError as e:
            check(f"retopo {name}: thin shell not fused by welding", False, str(e)[:200])
    bm = bmesh.new(); bm.loops.layers.uv.new()
    bmesh.ops.create_grid(bm, x_segments=30, y_segments=15, size=1.0, calc_uvs=True)
    for v in bm.verts: v.co.z = 0.3 * v.co.x ** 2
    dup = bmesh.ops.duplicate(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:])
    bmesh.ops.reverse_faces(bm, faces=[g for g in dup["geom"] if isinstance(g, bmesh.types.BMFace)])
    ds = mk("DoubleSided", bm, smooth=True)
    try:
        n, note = topo.retopologize(ds, 0.5, False, 1e-4)
        check("retopo exact double-sided glass", len(n.data.polygons) > 0, f"{len(n.data.polygons)} quads")
    except RuntimeError as e:
        check("retopo exact double-sided glass", False, str(e)[:200])

    check("retopo: original untouched by the repair", len(sp.data.vertices) == len(sp.data.loops))

    # small loose parts (teeth, rivets) survive instead of being erased by QuadriFlow's quad size
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=64, v_segments=32, radius=1.0)
    for i in range(5):
        r = bmesh.ops.create_cube(bm, size=0.05)
        bmesh.ops.translate(bm, verts=r["verts"], vec=Vector((1.5 + i * 0.2, 0, 0)))
    pp = mk("Parts", bm)
    n, note = topo.retopologize(pp, 0.5, False, 1e-4)
    far = sum(1 for v in n.data.vertices if v.co.x > 1.4)
    check("retopo per part: small parts kept", far == 5 * 8 and "5 small part(s) kept" in note, f"{far} verts, {note}")
    check("retopo per part: no temp objects/meshes left",
          not [d for d in (*bpy.data.objects, *bpy.data.meshes) if d.name.startswith("_AssetValidator")])

    # protected weight no longer hard-blocks collapse
    bm = bmesh.new(); uv = bm.loops.layers.uv.new()
    bmesh.ops.create_uvsphere(bm, u_segments=64, v_segments=32, radius=1.0, calc_uvs=True)
    for i, f in enumerate(bm.faces):
        for l in f.loops: l[uv].uv += Vector(((i % 50) * 2.0, (i // 50) * 2.0))
    isl = mk("Islands", bm, smooth=True); src = tris(isl.data)
    lod_ops.generate_lods([isl], {"lod": {"levels": [{"ratio": 0.25}]}})
    got = tris(lod_ops.lods_of(isl)[0].data)
    check("all-protected mesh reaches LOD target", abs(got - src / 4) <= src / 4 * 0.05, f"{src} -> {got}")

    # split-vertex hard edges are not welded by Clean Topology
    bm = bmesh.new(); bm.loops.layers.uv.new(); bmesh.ops.create_cube(bm, size=2.0, calc_uvs=True)
    bmesh.ops.split_edges(bm, edges=bm.edges)
    split = mk("SplitCube", bm, smooth=True); v0 = len(split.data.vertices)
    topo.clean_topology(split, CFG)
    check("split cube: vertices not welded", len(split.data.vertices) == v0, f"{v0} -> {len(split.data.vertices)}")

    # custom normals on a regular (non-LOD) mesh are re-transferred, not left stale
    bm = bmesh.new(); bm.loops.layers.uv.new(); bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=1.0, calc_uvs=True)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    cn = mk("CustomN", bm, smooth=True)
    cn.data.normals_split_custom_set_from_vertices([v.co.normalized() for v in cn.data.vertices])
    topo.clean_topology(cn, CFG)
    normals = [n.vector for n in cn.data.corner_normals]
    err = max((normals[l.index] - cn.data.vertices[l.vertex_index].co.normalized()).length for l in cn.data.loops)
    check("custom normals re-transferred after clean", cn.data.has_custom_normals and err < 0.05, f"max err {err:.4f}")
    check("no temp objects left", not [o for o in bpy.data.objects if o.name.startswith("_AssetValidator")])

    # linked duplicates of a cleaned LOD keep sharing; LOD clean keeps normals
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=48, v_segments=24, radius=1.0)
    s = mk("Src", bm, smooth=True); lod_ops.generate_lods([s], CFG)
    lod1 = lod_ops.lods_of(s)[0]; twin = lod1.copy(); bpy.context.scene.collection.objects.link(twin)
    topo.clean_topology(lod1, CFG)
    check("LOD clean: mesh still shared with linked duplicate", twin.data == lod1.data and lod1.data.has_custom_normals)

    # zero-area triangle in the sampled surface -> finite UV
    me = bpy.data.meshes.new("deg"); me.from_pydata([(0,0,0),(1,0,0),(2,0,0)], [], [(0,1,2)]); me.uv_layers.new()
    uv = topo.Surface(me).uv_at(Vector((0.5, 0.1, 0)), 0, 0)
    check("uv_at on zero-area tri is finite", all(math.isfinite(c) for c in uv), str(tuple(uv)))

    # degenerate fix only touches the bad faces: two closed shells 0.05 mm apart (glass with
    # thickness) stay separate instead of being welded into a non-manifold, misoriented mess
    bm = bmesh.new(); bm.loops.layers.uv.new()
    bmesh.ops.create_cube(bm, size=1.0)
    inner = bmesh.ops.create_cube(bm, size=1.0)["verts"]
    bmesh.ops.scale(bm, vec=(0.9999, 0.9999, 0.9999), verts=inner)  # 0.05 mm inside, under the 0.1 mm merge distance
    bmesh.ops.reverse_faces(bm, faces=list({f for v in inner for f in v.link_faces}))
    far = [bm.verts.new(p) for p in ((5, 0, 0), (6, 0, 0), (7, 0, 0))]
    bm.faces.new(far)  # collinear: zero area
    shells = mk("TwoShells", bm)
    faces0 = len(shells.data.polygons)
    msg = cleanup.fix_degenerate_faces(shells, CFG)
    bm = bmesh.new(); bm.from_mesh(shells.data)
    fins = sum(1 for e in bm.edges if len(e.link_faces) > 2); wrong = len(cleanup.wrong_way_faces(bm)[0])
    used = sum(1 for v in bm.verts if v.link_faces); bm.free()
    check("degenerate fix: only the bad face goes, shells not welded",
          len(shells.data.polygons) == faces0 - 1 and used == 16 and not fins and not wrong,
          f"{msg}; {faces0} -> {len(shells.data.polygons)} faces, {used} verts in faces, {fins} fins, {wrong} wrong")

    # a quad folded onto itself (2nd and 4th corners at one point, from a gun's retopo): polygon.area reads 0,
    # bmesh 1.8e-9, so the fix never picked what the check reported. The real coordinates: the rounding is theirs
    from blender_asset_validator.checks import geometry as geo_check
    a, b, c = (0.28567928075790405, -0.8960551023483276, 1.0266942977905273), (0.2856783866882324, -0.8969452977180481, 1.0269838571548462), (0.24527473747730255, -0.9300089478492737, 1.0488088130950928)
    me = bpy.data.meshes.new("Folded"); me.from_pydata([a, b, c, b, (0.25, -0.89, 1.0)], [], [(0, 1, 2, 3), (1, 4, 2)])
    folded = bpy.data.objects.new("Folded", me); bpy.context.scene.collection.objects.link(folded)
    flagged = bool(geo_check.check_degenerate_faces([folded], CFG))
    msg = cleanup.fix_degenerate_faces(folded, CFG)
    in_faces = {k for p in folded.data.polygons for k in p.edge_keys}
    loose = sum(1 for e in folded.data.edges if e.key not in in_faces) + len(folded.data.vertices) - len({v for p in folded.data.polygons for v in p.vertices})
    check("degenerate fix: removes the folded quad the check reports, nothing left loose",
          flagged and msg and not geo_check.check_degenerate_faces([folded], CFG) and not loose,
          f"flagged {flagged}, {msg}, {len(folded.data.polygons)} faces, {loose} loose edges/verts")

    # check_shading made (and removed) a mesh per object, and each made the next evaluation rebuild the
    # whole scene graph: 31 s on a 940-part robot of 60k triangles, 117 s on the stress scene
    import time
    from blender_asset_validator.checks import shading as shading_check
    timings = []
    for n in (100, 400):
        many = []
        for i in range(n):
            bm = bmesh.new(); bmesh.ops.create_cube(bm, size=0.2)
            many.append(mk(f"ShadePart{n}_{i}", bm))
        t = time.perf_counter()
        for o in many:  # one object per call, as Validate runs it
            shading_check.check_shading([o], CFG)
        timings.append(time.perf_counter() - t)
    check("check_shading scales with the objects, not their square", timings[1] < 8 * timings[0],
          f"100 objects {timings[0]:.2f}s, 400 objects {timings[1]:.2f}s ({timings[1] / max(timings[0], 1e-9):.1f}x)")

    # a raw scan's thousands of degenerate faces: one weld per face walked the whole mesh each time
    # (stress test: the Stanford dragon's 12k never finished Fix All)
    import time
    bm = bmesh.new()
    bmesh.ops.create_grid(bm, x_segments=300, y_segments=300, size=1.0)
    bm.faces.ensure_lookup_table()
    for f in list(bm.faces)[::30]:
        centre = f.calc_center_median()
        for v in f.verts:
            v.co = centre
    scan = mk("ScanDegenerate", bm)
    flagged = geo_check.check_degenerate_faces([scan], CFG)
    t = time.perf_counter(); msg = cleanup.fix_degenerate_faces(scan, CFG); elapsed = time.perf_counter() - t
    check("degenerate fix on 3,000 faces of a 90k-vertex mesh: all gone, in seconds",
          flagged and not geo_check.check_degenerate_faces([scan], CFG) and elapsed < 3.0, f"{msg}, {elapsed:.1f}s")

    # one NaN UV (broken import) must not put every triangle in one overlap-grid cell and hang Validate
    from blender_asset_validator.checks import uvs
    import time
    bm = bmesh.new(); bm.loops.layers.uv.new()
    bmesh.ops.create_grid(bm, x_segments=150, y_segments=150, size=1.0, calc_uvs=True)  # 45k tris: ~4 s without the guard
    nan_uv = mk("NanUV", bm)
    nan_uv.data.uv_layers.active.data[0].uv = (float("nan"), 0.0)
    t = time.perf_counter(); uvs.check_uvs([nan_uv], CFG); elapsed = time.perf_counter() - t
    check("UV overlap with a NaN UV stays fast", elapsed < 1.0, f"{elapsed:.2f}s")

    # a few islands far off (tiling, a stray island) must not cram the rest into a few overlap-grid cells
    bm = bmesh.new(); bm.loops.layers.uv.new()
    bmesh.ops.create_grid(bm, x_segments=80, y_segments=80, size=1.0, calc_uvs=True)  # 12.8k tris: ~6 s without halving
    far_uv = mk("FarUV", bm)
    layer = far_uv.data.uv_layers.active.data
    for poly in list(far_uv.data.polygons)[-10:]:
        for i in poly.loop_indices:
            layer[i].uv = (layer[i].uv[0] + 200, layer[i].uv[1] + 200)
    t = time.perf_counter(); r = uvs.check_uvs([far_uv], CFG); elapsed = time.perf_counter() - t
    check("UV overlap with 10 quads far away stays fast and finds no overlap", elapsed < 1.0 and not r, f"{elapsed:.2f}s {[x.message for x in r]}")
    import numpy as np
    from blender_asset_validator.operations import uvs as uv_ops
    rng, wrong, limits = np.random.default_rng(3), [], (uv_ops._CROWDED, uv_ops._CROWDED_ROUNDS)
    uv_ops._CROWDED = uv_ops._CROWDED_ROUNDS = 0  # halve right away, whenever halving thins them out
    for k in range(3, 30):  # a triangle per cell of a k*k grid (no overlap), some moved far, maybe one stray
        soup = (np.stack(np.meshgrid(np.arange(k), np.arange(k), indexing="ij"), -1).reshape(-1, 1, 2) + rng.uniform(0.05, 0.95, (k * k, 3, 2))) / k
        soup[rng.random(k * k) < 0.2] += 200.0
        if k % 2:
            soup = np.concatenate([soup, rng.uniform(0, 1, (1, 1, 2)) + rng.uniform(0, 0.3, (1, 3, 2))])
        axes, lo_, hi_ = uv_ops._sat_axes(soup)
        a, b = np.triu_indices(len(soup), 1)  # every pair: the answer without any grid
        brute = not (uv_ops._separated(axes[a], lo_[a], hi_[a], soup[b]) | uv_ops._separated(axes[b], lo_[b], hi_[b], soup[a])).all()
        if uv_ops._any_triangles_overlap(soup) != brute:
            wrong.append(k)
    uv_ops._CROWDED, uv_ops._CROWDED_ROUNDS = limits
    check("UV overlap halving gives the every-pair answer on 27 triangle soups", not wrong, f"wrong at k={wrong}")

    def every_pair(soup):
        axes, lo_, hi_ = uv_ops._sat_axes(soup)
        a, b = np.triu_indices(len(soup), 1)
        return not (uv_ops._separated(axes[a], lo_[a], hi_[a], soup[b]) | uv_ops._separated(axes[b], lo_[b], hi_[b], soup[a])).all()

    # foliage cards / mirrored halves stack whole-texture triangles: each one sat in every grid cell, T^2 entries
    # (stress test: 20k grass-card triangles never finished Validate)
    card = np.array([[[0, 0], [1, 0], [1, 1]], [[0, 0], [1, 1], [0, 1]]], float)
    stacked = np.tile(card, (4000, 1, 1))
    t = time.perf_counter(); r = uv_ops._any_triangles_overlap(stacked); elapsed = time.perf_counter() - t
    check("UV overlap with 8,000 stacked card triangles: found, in under a second", r and elapsed < 1.0, f"{r} {elapsed:.2f}s")

    # a few big triangles among small ones (a broken LOD's wide UV triangles): each covered thousands of cells
    rng, wrong = np.random.default_rng(5), []
    for k in range(4, 24):
        soup = (np.stack(np.meshgrid(np.arange(k), np.arange(k), indexing="ij"), -1).reshape(-1, 1, 2) + rng.uniform(0.05, 0.95, (k * k, 3, 2))) / k
        big = rng.uniform(0, 1, (k % 4, 1, 2)) + rng.uniform(-0.4, 0.4, (k % 4, 3, 2))
        soup = np.concatenate([soup, big])
        if uv_ops._any_triangles_overlap(soup) != every_pair(soup):
            wrong.append(k)
    slivers = np.array([[[0, 0], [1, 0], [1, 1e-4]]]) + np.stack([np.zeros(16), np.arange(16) / 16 * 0.45], -1)[:, None]  # below y = 0.5
    apart = np.concatenate([(np.stack(np.meshgrid(np.arange(8), np.arange(8), indexing="ij"), -1).reshape(-1, 1, 2)
                             + [[0.1, 0.1], [0.9, 0.1], [0.5, 0.9]]) / 8 * 0.5 + [0, 0.5], slivers])  # small ones above the slivers
    if uv_ops._any_triangles_overlap(apart) or every_pair(apart):
        wrong.append("apart")
    check("UV overlap with big and small triangles gives the every-pair answer", not wrong, f"wrong at {wrong}")
    n = 245  # 60k small triangles in the top half, 1,500 slivers across the bottom half: none overlap
    small = (np.stack(np.meshgrid(np.arange(n), np.arange(n), indexing="ij"), -1).reshape(-1, 1, 2) + [[0.1, 0.1], [0.9, 0.1], [0.5, 0.9]]) / n * [1, 0.5] + [0, 0.5]
    wide = np.array([[[0, 0], [1, 0], [1, 1e-5]]]) + np.stack([np.zeros(1500), np.arange(1500) / 3000], -1)[:, None]
    t = time.perf_counter(); r = uv_ops._any_triangles_overlap(np.concatenate([small, wide])); elapsed = time.perf_counter() - t
    check("UV overlap with 1,500 texture-wide slivers among 60k small triangles: none, in seconds", not r and elapsed < 3.0, f"{r} {elapsed:.2f}s")
    # Big in both directions: a tree's lightmap UV asked for 23 GiB of grid cells (3.1e9), 2,000 diagonals here
    small = (np.stack(np.meshgrid(np.arange(n), np.arange(n), indexing="ij"), -1).reshape(-1, 1, 2) + [[0.1, 0.1], [0.9, 0.1], [0.5, 0.9]]) / n
    shift = np.linspace(0, 0.2, 2000)[:, None, None] * [1, 0]
    diagonals = np.array([[[0, 0], [0.8, 1], [0.8005, 1]]]) + shift
    t = time.perf_counter(); r = uv_ops._any_triangles_overlap(np.concatenate([small, diagonals])); elapsed = time.perf_counter() - t
    check("UV overlap with 2,000 texture-wide diagonals over 60k small triangles: found, in seconds", r and elapsed < 3.0, f"{r} {elapsed:.2f}s")
    # A thin strip (a trim sheet): cells sized per axis put every triangle in all the rows, all of them "big"
    strip = (np.arange(20000)[:, None, None] * [1, 0] + [[0.1, 0.1], [0.9, 0.1], [0.5, 0.9]]) * [1 / 20000, 0.01]
    t = time.perf_counter(); r = uv_ops._any_triangles_overlap(strip); elapsed = time.perf_counter() - t
    check("UV overlap on a 20k-triangle strip 0.01 tall: none, in seconds", not r and elapsed < 3.0, f"{r} {elapsed:.2f}s")  # 8.5 s before

    # flat_angle from config drives LOD planar dissolve too
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=8, radius=1.0)
    lo = mk("LowSphere", bm)
    cfg = dict(CFG); cfg["topology"] = dict(CFG["topology"], flat_angle=60.0); cfg["lod"] = {"levels": [{"ratio": 1.0}]}
    lod_ops.generate_lods([lo], cfg)
    check("LOD planar dissolve honours topology.flat_angle", tris(lod_ops.lods_of(lo)[0].data) < tris(lo.data),
          f"{tris(lo.data)} -> {tris(lod_ops.lods_of(lo)[0].data)}")

    # hard-edged custom normals (a baked hard-surface mesh) survive a transfer and Fix
    def flat_normals(o):  # every edge hard: each corner gets its face's normal
        o.data.normals_split_custom_set([tuple(p.normal) for p in o.data.polygons for _ in p.loop_indices])
    def off_face(me):  # worst corner normal against its own face, degrees
        return max(math.degrees(Vector(me.corner_normals[i].vector).angle(p.normal, 0)) for p in me.polygons for i in p.loop_indices)
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0); bmesh.ops.triangulate(bm, faces=bm.faces)
    hard = mk("HardCube", bm, smooth=True); flat_normals(hard)
    copy = hard.data.copy(); topo.transfer_normals(copy, hard)
    check("normals transferred onto an identical mesh keep hard edges", off_face(copy) < 1, f"{off_face(copy):.0f} deg off")
    bpy.data.meshes.remove(copy)
    bm = bmesh.new(); bm.from_mesh(hard.data); bm.faces.ensure_lookup_table()
    bmesh.ops.reverse_faces(bm, faces=bm.faces[:2]); bm.to_mesh(hard.data); bm.free()
    msg = cleanup.fix_normals(hard, CFG)
    check("fix normals on hard edges: every corner faces its face", msg and off_face(hard.data) < 1, f"{msg}; {off_face(hard.data):.0f} deg off")
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=8, radius=1.0)
    bmesh.ops.reverse_faces(bm, faces=[f for f in bm.faces if f.calc_center_median().x > 0.3])
    outward = mk("FlippedFacesOutwardNormals", bm, smooth=True)
    outward.data.normals_split_custom_set_from_vertices([v.co.normalized() for v in outward.data.vertices])
    cleanup.fix_normals(outward, CFG)
    me = outward.data
    inward = sum(Vector(me.corner_normals[i].vector).dot(p.center) <= 0 for p in me.polygons for i in p.loop_indices)
    check("fix normals: custom normals that already faced out stay out", not inward, f"{inward} corners inward")

    # a small consistent closed shell recalc_face_normals turns inside out: its volume says it's fine
    cone = bpy.data.meshes.new("Cone10")
    cone.from_pydata([(-0.319, 1.04, -3.851), (0.602, 0.886, -3.727), (1.227, -0.95, -3.402), (0.414, -0.753, -3.508),
                      (-1.349, -0.678, -3.213), (-1.228, 0.988, -2.891), (-0.38, -0.376, 3.396)], [],
                     [(0, 6, 1), (1, 6, 2), (3, 4, 5), (2, 6, 3), (1, 2, 3), (3, 6, 4), (5, 0, 1), (1, 3, 5), (4, 6, 5), (5, 6, 0)])
    bm = bmesh.new(); bm.from_mesh(cone)
    check("10-face cone facing out: nothing wrong or inward", cleanup.wrong_way_faces(bm)[:2] == ([], []), str(cleanup.wrong_way_faces(bm)))
    bmesh.ops.reverse_faces(bm, faces=bm.faces)
    check("the same cone inside out: inward", cleanup.wrong_way_faces(bm)[:2] == ([], list(range(10))), str(cleanup.wrong_way_faces(bm)))
    bm.free(); bpy.data.meshes.remove(cone)
    bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=4, y_segments=4, size=1.0); bm.faces.ensure_lookup_table()
    bmesh.ops.reverse_faces(bm, faces=bm.faces[:3])
    check("open grid: the 3 odd faces are wrong, not the other 13", cleanup.wrong_way_faces(bm)[0] == [0, 1, 2], str(cleanup.wrong_way_faces(bm)[0]))
    bm.free()
    # a room (closed, inward on purpose) with one stray face, as a collapse leaves on its LOD: it stays a room
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=2.0); bmesh.ops.subdivide_edges(bm, edges=bm.edges, cuts=3, use_grid_fill=True)
    bmesh.ops.reverse_faces(bm, faces=bm.faces); bm.faces.ensure_lookup_table(); bmesh.ops.reverse_faces(bm, faces=[bm.faces[5]])
    room = mk("Room", bm)
    w, i, _ = cleanup.wrong_way_faces(_bm(room))
    check("inward room with a stray face: only that face is wrong", w == [5] and len(i) == len(room.data.polygons) - 1, f"wrong {len(w)}, inward {len(i)}")
    cleanup.fix_normals(room, CFG)
    w, i, _ = cleanup.wrong_way_faces(_bm(room))
    check("fixed, the room still faces inward", not w and len(i) == len(room.data.polygons), f"wrong {len(w)}, inward {len(i)}")
    # A papercraft robot's LOD part: recalc turns face 2, hanging off an edge with 3 faces, around in either winding
    left = []
    for winding in (0, 1):
        flap = bpy.data.meshes.new("Flap")
        flap.from_pydata([(-9.7614, 1.4986, 14.0895), (-9.5481, 1.3456, 14.0907), (-9.6474, 1.2622, 14.091),
                          (-9.597, 1.306, 14.5544), (-9.7605, 1.5008, 14.5535)], [],
                         [(0, 1, 2), (3, 0, 2), (3, 4, 0) if winding else (0, 4, 3), (3, 2, 1), (3, 1, 0)])
        flap_obj = bpy.data.objects.new("Flap", flap)
        cleanup.fix_normals(flap_obj, CFG)
        w, _, unorientable = cleanup.wrong_way_faces(_bm(flap_obj))
        left.append((w, len(unorientable)))
        bpy.data.objects.remove(flap_obj); bpy.data.meshes.remove(flap)
    check("a face recalc flips either way isn't wrong: Fix leaves nothing behind", [w for w, _ in left] == [[], []], str(left))
    check("...and in the winding that used to come out wrong, its edge with 3 faces is one that can't be oriented",
          left[1][1] == 1, str(left))

    # LODs come out export-clean: no loose geometry or odd flipped faces, carried over or made by the collapse
    bm = bmesh.new(); bm.loops.layers.uv.new(); bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=1.0, calc_uvs=True)
    bm.faces.ensure_lookup_table(); bmesh.ops.reverse_faces(bm, faces=[bm.faces[40], bm.faces[41]])
    bm.edges.new((bm.verts.new((2, 0, 0)), bm.verts.new((3, 0, 0))))
    flawed = mk("Flawed", bm, smooth=True)
    lod_ops.generate_lods([flawed], CFG)
    left = [r.message for o in lod_ops.lods_of(flawed) for r in engine.run_validation(CFG, [o]) if r.check_name in ("normals", "manifold")]
    check("LODs: no loose geometry or flipped faces", len(lod_ops.lods_of(flawed)) == 3 and not left, str(left))
    lod_ops.generate_lods([outward], CFG)  # custom normals cleared for the decimation, then transferred back
    check("LODs of a mesh with custom normals get them back", all(o.data.has_custom_normals for o in lod_ops.lods_of(outward)))

    # a parented part: warned when the export drops the link to its parent
    from blender_asset_validator.checks.transforms import check_transforms
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0); body = mk("Body", bm)
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=0.2); part = mk("Part", bm); part.parent = body
    def warned(objs, cfg): return [r.object_name for r in check_transforms(objs, cfg) if "drops that link" in r.message]
    one_file = dict(CFG, export=dict(CFG["export"], individual_files=False))
    unreal_one_file = dict(one_file, lod=dict(CFG["lod"], export_target="unreal"))
    lod_ops.generate_lods([part], CFG)
    check("parented part warned that the hierarchy is lost", warned([body, part], CFG) == ["Part"], str(warned([body, part], CFG)))
    check("no hierarchy warning when everything exports to one file", not warned([body, part], one_file))
    check("one file without the parent: warned", warned([part], one_file) == ["Part"])
    check("one file, an Unreal LOD group in the parent's place: warned", warned([body, part], unreal_one_file) == ["Part"])
    check("no hierarchy warning on the part's LODs", not warned(lod_ops.lods_of(part), CFG))

    # stress test, tools that broke: polycount Fix on 5M tris stuck at the 0.01 ratio floor (52,428 > 50,000)
    from blender_asset_validator.operations import decimate
    r = decimate._decimate_ratio(5_242_880, 50_000)
    check("polycount Fix gets 5M tris under 50k", 5_242_880 * r <= 50_000, f"ratio {r}")
    # a collinear quad the degenerate Fix deletes leaves no loose vertices or edges behind (stress CollinearQuad)
    bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
    bm.faces.new([bm.verts.new((x, 3, 0)) for x in (0, 1, 2, 3)]); line = mk("LineQuad", bm)
    cleanup.fix_degenerate_faces(line, CFG)
    loose = (len(line.data.vertices), len(line.data.edges), len(line.data.polygons))
    check("degenerate Fix: a deleted collinear quad leaves nothing loose", loose == (8, 12, 6), str(loose))
    # LODs bake the evaluated mesh: a Solidify of thickness 0 leaves zero-area rims, which blocked the export
    bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=4, y_segments=4, size=2.0); shell = mk("ZeroShell", bm)
    shell.modifiers.new("Solidify", "SOLIDIFY").thickness = 0.0
    lod_ops.generate_lods([shell], CFG)
    degen = {o.name: sum(p.area <= 1e-10 for p in o.data.polygons) for o in lod_ops.lods_of(shell)}
    check("LODs of a zero-thickness Solidify: no degenerate faces", len(degen) == 3 and not any(degen.values()), str(degen))
    # a NaN vertex (or a NaN in the transform) made the LOD deviation crash Generate LODs (stress NaNVertex)
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=8, radius=1.0)
    bm.verts.ensure_lookup_table(); bm.verts[5].co.x = float("nan"); nan_obj = mk("NaNPoint", bm)
    try:
        lod_ops.generate_lods([nan_obj], CFG); crashed = ""
    except Exception as e:
        crashed = repr(e)
    check("LODs of a mesh with a NaN vertex don't crash", not crashed and len(lod_ops.lods_of(nan_obj)) == 3, crashed)
    nan_obj.location.x = float("nan")
    try:
        lod_ops.generate_lods([nan_obj], CFG); crashed = ""
    except Exception as e:
        crashed = repr(e)
    check("LODs of an object with a NaN location don't crash", not crashed and len(lod_ops.lods_of(nan_obj)) == 3, crashed)
    # an empty mesh gets no LODs, and the line says why
    empty = bpy.data.objects.new("NoFaces", bpy.data.meshes.new("NoFaces")); bpy.context.scene.collection.objects.link(empty)
    lines = lod_ops.generate_lods([empty], CFG)
    check("LODs: an empty mesh gets none, and says so", not lod_ops.lods_of(empty) and any("no faces" in l for l in lines), str(lines))
    # shape keys don't survive the bake: the line says so instead of dropping them quietly
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=16, v_segments=8, radius=1.0); keyed = mk("Keyed", bm)
    keyed.shape_key_add(name="Basis"); keyed.shape_key_add(name="Squash")
    lines = lod_ops.generate_lods([keyed], CFG)
    check("LODs: losing the shape keys is said", any("shape key" in l for l in lines), str(lines))

    bav.unregister()
    say("DONE")
except Exception:
    say("EXCEPTION\n" + traceback.format_exc())

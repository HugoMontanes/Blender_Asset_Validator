"""Phase 4: Retopologize with Instant Meshes, an external executable the user downloads.
Needs its path in $env:INSTANT_MESHES (https://github.com/wjakob/instant-meshes); SKIP without it."""
import sys, os, traceback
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
    IM = os.environ.get("INSTANT_MESHES", "")
    if not os.path.isfile(IM):
        say("SKIP  set $env:INSTANT_MESHES to the Instant Meshes executable")
        raise SystemExit

    bpy.ops.wm.read_factory_settings(use_empty=True)
    import blender_asset_validator as bav
    from blender_asset_validator.operations import topology as topo
    from blender_asset_validator.operators import topology as topo_operator
    bav.register()

    def new_bm(): bm = bmesh.new(); bm.loops.layers.uv.new(); return bm
    def obj_from_bm(name, bm, mats=1, smooth=False):
        me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
        for i in range(mats): me.materials.append(bpy.data.materials.new(f"{name}_M{i}"))
        for p in me.polygons: p.use_smooth = smooth
        o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
        return o
    def quad_pct(o): return 100 * sum(len(p.vertices) == 4 for p in o.data.polygons) // max(1, len(o.data.polygons))
    def tris(o): return sum(len(p.vertices) - 2 for p in o.data.polygons)
    def im(): return topo.InstantMeshes(IM, 30.0)
    def error_of(fn):
        try:
            fn(); return "no error"
        except RuntimeError as e:
            return str(e)

    # 1. a smooth 2-material sphere, like QuadriFlow's test in check_topology
    bm = new_bm(); bmesh.ops.create_uvsphere(bm, u_segments=64, v_segments=32, radius=1.0, calc_uvs=True)
    for f in bm.faces: f.material_index = 0 if f.calc_center_median().z >= 0 else 1
    rs = obj_from_bm("Rsphere", bm, mats=2, smooth=True)
    s_rs = topo.Surface(rs.data); n0 = tris(rs)
    new, note = topo.retopologize(rs, 0.5, False, 1e-4, im())
    say(f"   {note}")
    check("sphere: all quads", quad_pct(new) == 100, f"{quad_pct(new)}%")
    check("sphere: triangles near the target", abs(tris(new) - n0 * 0.5) < n0 * 0.5 * 0.3, f"{tris(new)} tris vs {n0 * 0.5:.0f}")
    dev = max((v.co - s_rs.nearest(v.co)[0]).length for v in new.data.vertices)
    check("sphere: on the original surface", dev < 1e-3, f"{dev:.6f}")
    mat_ok = sum((p.material_index == 0) == (p.center.z >= 0) for p in new.data.polygons) / len(new.data.polygons)
    check("sphere: materials resampled", mat_ok > 0.97, f"{mat_ok:.1%}")
    check("sphere: UV map, seams and custom normals", bool(new.data.uv_layers) and any(e.use_seam for e in new.data.edges)
          and new.data.has_custom_normals)
    check("sphere: name and collection", new.name == "Rsphere_Retopo" and new.users_collection == rs.users_collection)

    # 2. hard corners: the crease angle aligns the quads with the cube's edges (6 mm off; 40 without it)
    bm = new_bm(); bmesh.ops.create_cube(bm, size=2.0, calc_uvs=True)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=7, use_grid_fill=True)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    cube = obj_from_bm("Cube", bm)
    new, _ = topo.retopologize(cube, 1.0, False, 1e-4, im())  # at 0.3 the quads are too coarse: 43 mm either way
    gap = max(min((Vector(c) - v.co).length for v in new.data.vertices)
              for c in [(x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)])
    check("cube: every corner within 1 cm of a vertex", gap < 0.01, f"worst {gap * 1000:.1f} mm")

    # 3. an open grid keeps its border
    bm = new_bm(); bmesh.ops.create_grid(bm, x_segments=40, y_segments=40, size=1.0, calc_uvs=True)
    grid = obj_from_bm("Grid", bm); dims = grid.dimensions.copy()
    new, _ = topo.retopologize(grid, 0.5, False, 1e-4, im())
    shrink = max(abs(a - b) / b for a, b in zip(new.dimensions[:2], dims[:2]))
    check("open grid: border kept", shrink < 0.01, f"{shrink:.2%} off")

    # 4. progress per part, and cancelling mid-part kills the process
    bm = new_bm()
    for x in (0, 3):
        bmesh.ops.translate(bm, verts=bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=1.0, calc_uvs=True)["verts"], vec=(x, 0, 0))
    bmesh.ops.translate(bm, verts=bmesh.ops.create_cube(bm, size=0.2)["verts"], vec=(6, 0, 0))  # 6 faces: kept as it is
    parts3 = obj_from_bm("ThreeParts", bm, smooth=True)
    meshes_before, objects_before = len(bpy.data.meshes), len(bpy.data.objects)
    steps = topo.retopologize_steps(parts3, 0.5, False, 1e-4, im())
    first = next(steps)
    next(steps)  # the first part's process is running
    remesher = steps.gi_frame.f_locals["remesher"]
    proc, folder = remesher._proc, remesher._dir
    steps.close()
    check("steps: progress counts the parts", first == (0, 2), str(first))
    check("steps: cancelling kills the process and leaves nothing", proc is not None and proc.poll() is not None
          and not os.path.exists(folder) and (len(bpy.data.meshes), len(bpy.data.objects)) == (meshes_before, objects_before))
    steps = topo.retopologize_steps(parts3, 0.5, False, 1e-4, im())
    seen = []
    try:
        while True:
            seen.append(next(steps))
    except StopIteration as end:
        done_obj = end.value[0]
    check("steps: each part in turn, then the rebuild", list(dict.fromkeys(seen)) == [(0, 2), (1, 2), (2, 2)]
          and done_obj.name == "ThreeParts_Retopo", str(list(dict.fromkeys(seen))))

    # 5. time limit
    limit = topo._time_limit
    topo._time_limit = lambda *_: -60.0
    try:
        msg = error_of(lambda: topo.retopologize(parts3, 0.5, False, 1e-4, im()))
    finally:
        topo._time_limit = limit
    check("a part past its time limit is given up", "Instant Meshes didn't finish in time" in msg, msg)

    # 6. an executable that isn't there, and one that exits without writing the mesh
    bm = new_bm(); bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=1.0)
    alone = obj_from_bm("Alone", bm)
    msg = error_of(lambda: topo.retopologize(alone, 0.5, False, 1e-4, topo.InstantMeshes(os.path.join(OUT_DIR, "no_such.exe"), 30.0)))
    check("missing executable: says it couldn't start", "Couldn't start Instant Meshes" in msg, msg)
    where = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "where.exe")
    msg = error_of(lambda: topo.retopologize(alone, 0.5, False, 1e-4, topo.InstantMeshes(where, 30.0)))
    check("no output: the part fails and the error names Instant Meshes", "Instant Meshes failed" in msg and "QuadriFlow" not in msg, msg)
    bm = new_bm()
    for x in (0, 3, 6):
        bmesh.ops.translate(bm, verts=bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=1.0)["verts"], vec=(x, 0, 0))
    spheres = obj_from_bm("ThreeSpheres", bm)
    msg = error_of(lambda: topo.retopologize(spheres, 0.5, False, 1e-4, topo.InstantMeshes(where, 30.0)))
    check("an executable that fails on the first 3 parts: says to check it, not the Triangle Ratio",
          "first 3 parts" in msg and "Triangle Ratio" not in msg, msg)
    # a third-party OBJ with a face past the last vertex and one that repeats a vertex
    fake = os.path.join(OUT_DIR, "fake_instant_meshes.bat")
    with open(fake, "w") as f:
        f.write("@(echo v 0 0 0& echo v 1 0 0& echo v 1 1 0& echo v 0 1 0& echo f 1 2 3 4& echo f 1 2 9& echo f 1 1 2 3) > %3\n")
    bm = new_bm(); bmesh.ops.create_grid(bm, x_segments=2, y_segments=2, size=1.0)
    steps = topo.InstantMeshes(fake, 30.0).run(list(bm.faces), 8, False, None)
    try:
        while True:
            next(steps)
    except StopIteration as end:
        part = end.value
    bm.free()
    bad = part is None or part.validate(verbose=False)
    check("a bad OBJ: only its valid faces come in", not bad and len(part.polygons) == 1,
          "no mesh" if part is None else f"{len(part.polygons)} faces, invalid={bad}")

    # 7. symmetry is QuadriFlow's: ignored and said
    new, note = topo.retopologize(parts3, 0.5, True, 1e-4, im())
    check("symmetry: ignored, said, and the parts are remeshed one by one", "Symmetry" in note and "2 part(s)" in note, note)

    # 8. the operator: the path comes from Preferences
    bpy.ops.object.select_all(action="DESELECT"); alone.select_set(True); bpy.context.view_layer.objects.active = alone
    objects_before = len(bpy.data.objects)
    real_path = topo_operator.instant_meshes_path
    topo_operator.instant_meshes_path = lambda context: ""
    msg = ""
    try:
        r = bpy.ops.asset_validator.retopologize(remesher="INSTANT_MESHES")
    except RuntimeError as e:  # bpy.ops raises the operator's ERROR report
        r, msg = {"CANCELLED"}, str(e)
    check("operator without a path: cancelled, says where to set it, creates nothing",
          r == {"CANCELLED"} and "Preferences" in msg and len(bpy.data.objects) == objects_before, f"{r} {msg}")
    topo_operator.instant_meshes_path = lambda context: IM
    try:
        r = bpy.ops.asset_validator.retopologize(remesher="INSTANT_MESHES")
    finally:
        topo_operator.instant_meshes_path = real_path
    check("operator with the path: FINISHED, the new object active", r == {"FINISHED"}
          and bpy.context.active_object.name == "Alone_Retopo", f"{r} {bpy.context.active_object.name}")
except SystemExit:
    pass
except Exception:
    say("EXCEPTION\n" + traceback.format_exc())
say("DONE")
out.close()

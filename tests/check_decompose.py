"""Phase 3: Decompose, convex decomposition with CoACD in its own process, one collision hull per part.
Needs the wheels: python tools/fetch_wheels.py (CoACD is unpacked from the Windows one into tests/_out)."""
import sys, os, traceback, glob, zipfile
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
import numpy as np
try:
    wheel = glob.glob(os.path.join(REPO, "blender_asset_validator", "wheels", "coacd-*-win_amd64.whl"))
    if sys.platform != "win32" or not wheel:
        say("SKIP  no CoACD wheel for this platform: run python tools/fetch_wheels.py")
        raise SystemExit
    site = os.path.join(OUT_DIR, "coacd_site")
    if not os.path.isdir(os.path.join(site, "coacd")):
        zipfile.ZipFile(wheel[0]).extractall(site)
    sys.path.insert(0, site)  # where an installed extension's wheels land: on sys.path

    bpy.ops.wm.read_factory_settings(use_empty=True)
    import blender_asset_validator as bav
    from blender_asset_validator.core import engine
    from blender_asset_validator.core.roles import collision_owner
    from blender_asset_validator.operations import collision as col_ops
    from blender_asset_validator.operators import collision as col_operator
    bav.register()
    scene = bpy.context.scene

    def config_for(name, **collision):
        scene.asset_validator_engine = name
        cfg = engine.load_config()
        cfg["collision"] = dict(cfg.get("collision", {}), **collision)
        return cfg

    def ell(name):
        """An L, 2 x 2 x 1: concave at the inner corner, so its single hull overshoots it by a sixth."""
        v = [(0, 0, 0), (2, 0, 0), (2, 1, 0), (1, 1, 0), (1, 2, 0), (0, 2, 0)]
        verts = v + [(x, y, 1) for x, y, _ in v]
        faces = [(0, 5, 4, 3, 2, 1), (6, 7, 8, 9, 10, 11)] + [(i, (i + 1) % 6, (i + 1) % 6 + 6, i + 6) for i in range(6)]
        me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces)
        o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
        o.location = (len(scene.objects) * 3, 0, 0)
        return o

    def run(cfg, *objs):
        col_operator.load_config = lambda: cfg
        for o in scene.objects:
            o.select_set(o in objs)
        bpy.context.view_layer.objects.active = objs[0] if objs else None
        try:
            return bpy.ops.asset_validator.decompose_collision()
        except RuntimeError as e:
            return str(e)

    def parts_of(owner, cfg):
        return sorted((o for o in scene.objects if o.type == "MESH" and collision_owner(o, cfg) == owner.name), key=lambda o: o.name)

    def convex(o):
        bm = bmesh.new(); bm.from_mesh(o.data)
        ok = all(np.dot(v.co - f.verts[0].co, f.normal) < 1e-4 for f in bm.faces for v in bm.verts)
        bm.free()
        return ok

    def volume(o):
        bm = bmesh.new(); bm.from_mesh(o.data); vol = abs(bm.calc_volume()); bm.free()
        return vol

    unreal = config_for("unreal")

    # 1: an L in several convex parts that follow it
    a = ell("Ell")
    result = run(unreal, a)
    parts = parts_of(a, unreal)
    hull_volume = 3.5  # the L's own convex hull: the square minus the half of the missing corner it bridges
    check("an L: 2 or more UCX_Ell_NN parts, each convex, with the asset's transform",
          result == {"FINISHED"} and len(parts) >= 2 and all(convex(p) for p in parts)
          and all(p.name.startswith("UCX_Ell_") for p in parts) and all(p.matrix_world == a.matrix_world for p in parts),
          f"{result} {[p.name for p in parts]}")
    check("together they hold less than the L's single hull (they follow the shape)",
          sum(volume(p) for p in parts) < 0.95 * hull_volume, f"{sum(volume(p) for p in parts):.3f} vs {hull_volume}")

    # 2: the profile's limits reach CoACD
    b = ell("EllCapped")
    run(config_for("unreal", max_hull_verts=6), b)
    check("collision.max_hull_verts caps every part", all(len(p.data.vertices) <= 6 for p in parts_of(b, unreal)),
          str([len(p.data.vertices) for p in parts_of(b, unreal)]))
    c = ell("EllOne")
    run(config_for("unreal", max_hulls=1), c)
    check("collision.max_hulls 1: one part", len(parts_of(c, unreal)) == 1, str([p.name for p in parts_of(c, unreal)]))
    d = ell("EllLoose")
    run(config_for("unreal", decompose_threshold=1.0), d)
    check("a high decompose_threshold: the L stays one part", len(parts_of(d, unreal)) == 1, str([p.name for p in parts_of(d, unreal)]))

    # 3: after the collisions already there
    e = ell("EllMore")
    first = bpy.data.objects.new("UCX_EllMore_01", bpy.data.meshes.new("x")); scene.collection.objects.link(first)
    run(unreal, e)
    names = [p.name for p in parts_of(e, unreal)]
    check("an existing UCX_EllMore_01: the parts start at _02", names[0] == "UCX_EllMore_01" and names[1] == "UCX_EllMore_02"
          and len(names) >= 3, str(names))

    # 4: refused, nothing made
    f = ell("EllGodot")
    before = len(scene.objects)
    godot = config_for("godot")
    check("Godot (one hull per asset): refused", "one hull per asset" in str(run(godot, f)) and len(scene.objects) == before)
    f2 = ell("EllGodot2")
    before = len(scene.objects)
    said = str(run(godot, f, f2))
    check("two assets on Godot: the reason said once", said.count("one hull per asset") == 1 and len(scene.objects) == before, said)
    check("no Engine: refused", "Choose an Engine" in str(run(config_for("NONE"), f)) and len(scene.objects) == before)
    check("nothing selected: refused", "Select an asset mesh" in str(run(unreal)) and len(scene.objects) == before)
    check("a collision selected: refused", "Select an asset mesh" in str(run(unreal, parts[0])) and len(scene.objects) == before)

    # 5: without CoACD
    real_site = col_ops.coacd_site
    col_ops.coacd_site = lambda: None
    result = run(unreal, f)
    col_ops.coacd_site = real_site
    check("CoACD missing: refused with the reason", "CoACD isn't installed" in str(result) and len(scene.objects) == before, str(result))

    # 6: a failing worker skips that asset, the others go on
    bad = os.path.join(OUT_DIR, "decompose_fails.py")
    open(bad, "w", encoding="utf-8").write("import sys\nsys.stderr.write('Traceback...\\nRuntimeError: CoACD blew up in Montañés\\n')\nsys.exit(3)\n")
    real_worker = col_ops._WORKER
    col_ops._WORKER = bad
    result = run(unreal, f)
    col_ops._WORKER = real_worker
    check("the worker fails: refused with its last line (accents and all), nothing made",
          "CoACD blew up in Montañés" in str(result) and len(scene.objects) == before, str(result))
    import tempfile
    real_mkdtemp = tempfile.mkdtemp
    def no_temp(*a, **k):
        raise PermissionError(13, "Access is denied")
    tempfile.mkdtemp = no_temp
    result = run(unreal, f)
    tempfile.mkdtemp = real_mkdtemp
    check("an OS error (no temp folder): refused, naming the asset", "'EllGodot': [Errno 13] Access is denied" in str(result)
          and len(scene.objects) == before, str(result))
    import subprocess, time
    pid_file = os.path.join(OUT_DIR, "decompose_slow.pid")
    slow = os.path.join(OUT_DIR, "decompose_slow.py")
    open(slow, "w").write(f"import os, stat, time\nopen({pid_file!r}, 'w').write(f'{{os.getpid()}} {{stat.S_ISFIFO(os.fstat(0).st_mode)}}')\n"
                          "time.sleep(60)\n")
    if os.path.exists(pid_file):
        os.remove(pid_file)
    col_ops._WORKER = slow
    steps = col_ops.decompose_steps(f, unreal, col_ops.decompose_site(unreal))
    next(steps)
    for _ in range(200):  # the worker writes its pid once it's up
        if os.path.exists(pid_file) and open(pid_file).read():
            break
        time.sleep(0.05)
    pid, piped = open(pid_file).read().split()
    check("the worker's stdin is a pipe from Blender: it closing is how a worker learns Blender died", piped == "True", piped)
    steps.close()  # what Esc does
    col_ops._WORKER = real_worker
    def running(p):
        listed = subprocess.run(["tasklist", "/FI", f"PID eq {p}"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                stdin=subprocess.DEVNULL).stdout or b""
        return str(p).encode() in listed
    check("tasklist sees a live process (Blender itself): the Esc check below means something", running(os.getpid()))
    alive = running(pid)
    check("Esc (closing the run) kills the CoACD process, nothing made", pid and not alive and len(scene.objects) == before,
          f"pid {pid} alive={alive}")
    flat = bpy.data.objects.new("EllNoFaces", bpy.data.meshes.new("NoFaces")); scene.collection.objects.link(flat)
    g = ell("EllAfter")
    result = run(unreal, flat, g)
    check("one asset failing doesn't stop the other", result == {"FINISHED"} and len(parts_of(g, unreal)) >= 2
          and not parts_of(flat, unreal), f"{result} {[p.name for p in parts_of(g, unreal)]}")

    # Blender killed or crashed mid-Decompose: its worker stops instead of holding lib_coacd.dll for the next session
    bm = bmesh.new(); bmesh.ops.create_icosphere(bm, subdivisions=6, radius=1.0)
    rng = np.random.default_rng(0)
    job = os.path.join(OUT_DIR, "decompose_orphan.npz")
    np.savez(job, co=np.array([v.co[:] for v in bm.verts]) * (1 + 0.15 * rng.random((len(bm.verts), 1))),
             tris=np.array([[v.index for v in f.verts] for f in bm.faces]), threshold=0.01, max_hulls=64)
    bm.free()
    if os.path.exists(job + ".out"):
        os.remove(job + ".out")
    parent = ("import os, subprocess, sys\n"
              f"w = subprocess.Popen([sys.executable, '-I', '-X', 'utf8', {str(col_ops._WORKER)!r}, {site!r}, {job!r}, {job + '.out'!r}],"
              " stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
              "print(w.pid, flush=True)\nos._exit(0)\n")  # dies the way a killed Blender does: the pipe left open
    orphan = subprocess.run([sys.executable, "-I", "-c", parent], stdout=subprocess.PIPE, stdin=subprocess.DEVNULL).stdout.split()[0]
    t = time.time()
    while running(int(orphan)) and time.time() - t < 15:
        time.sleep(0.25)
    gone = not running(int(orphan)) and not os.path.exists(job + ".out")  # stopped, not finished
    if not gone:
        subprocess.run(["taskkill", "/F", "/PID", orphan.decode()], stdout=subprocess.DEVNULL)
    check("its Blender gone, the CoACD worker stops (this job runs over 20 s)", gone, f"{time.time() - t:.1f}s")

    solid = bpy.data.objects.new("Shells", bpy.data.meshes.new("Shells")); scene.collection.objects.link(solid)
    bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=4, y_segments=4, size=0.5); bm.to_mesh(solid.data); bm.free()
    solid.modifiers.new("Solidify", "SOLIDIFY").thickness = 0.0
    result = run(unreal, solid)
    check("CoACD's C++ code failing on a mesh with no volume: a reason the artist can act on", "no volume" in str(result)
          and "Generate Collision > Hull" in str(result) and not parts_of(solid, unreal), str(result))
except SystemExit:
    pass
except Exception:
    say("EXCEPTION\n" + traceback.format_exc())
say("DONE")
out.close()

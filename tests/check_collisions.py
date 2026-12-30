"""Phase 3: Generate Collision (hull, box, capsule, sphere) named per engine profile."""
import sys, os, traceback, math, re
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
from mathutils import Matrix, Vector
try:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    import blender_asset_validator as bav
    from blender_asset_validator.core import engine, roles
    from blender_asset_validator.checks.naming import _concave_share
    from blender_asset_validator.operations.collision import generate_collision
    bav.register()
    scene = bpy.context.scene

    def config_for(name):
        scene.asset_validator_engine = name
        return engine.load_config()

    def mk(name, fill):
        bm = bmesh.new(); fill(bm)
        me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
        o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
        return o

    def co(o, evaluated=False):
        src = o.evaluated_get(bpy.context.evaluated_depsgraph_get()) if evaluated else o
        me = src.to_mesh() if evaluated else o.data
        a = np.array([v.co[:] for v in me.vertices])
        if evaluated:
            src.to_mesh_clear()
        return a

    def outside(col, points, eps=1e-4):
        """How far the farthest point lies outside the convex collision mesh (<= eps: contained)."""
        bm = bmesh.new(); bm.from_mesh(col.data); bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        worst = max(max(f.normal.dot(Vector(p) - f.verts[0].co) for f in bm.faces) for p in points)
        bm.free()
        return worst

    def select_only(*objs):
        for o in scene.objects:
            o.select_set(o in objs)
        bpy.context.view_layer.objects.active = objs[0]

    def refused(fn):
        before = set(bpy.data.objects)
        try:
            fn()
        except ValueError as e:
            return str(e) if set(bpy.data.objects) == before else f"created objects: {e}"
        return ""

    unreal = config_for("unreal")
    crate = mk("Crate", lambda bm: bmesh.ops.create_cube(bm, size=1.0))
    crate.matrix_world = Matrix.Translation((5, 0, 0)) @ Matrix.Rotation(math.radians(30), 4, "Z")
    arr = crate.modifiers.new("Array", "ARRAY"); arr.count = 2
    bpy.context.view_layer.update()

    # 1-2: hull from the exported mesh, named and indexed per profile
    hull = generate_collision(crate, "HULL", unreal)
    exported = co(crate, evaluated=True)
    check("hull: UCX_Crate_01, convex, holds every exported vertex, crate's transform, a collision of Crate",
          hull.name == "UCX_Crate_01" and _concave_share(hull.data) < 1e-3 and outside(hull, exported) < 1e-4
          and np.allclose(np.array(hull.matrix_world), np.array(crate.matrix_world)) and roles.role(hull, unreal) == "collision"
          and roles.collision_owner(hull, unreal) == "Crate" and exported[:, 0].max() > 1.4,
          f"{hull.name} concave={_concave_share(hull.data):.4f} out={outside(hull, exported):.5f}")
    second = generate_collision(crate, "HULL", unreal)
    check("hull: a second one gets the next index", second.name == "UCX_Crate_02" and "UCX_Crate_01" in bpy.data.objects, second.name)
    godot = config_for("godot")
    g1 = generate_collision(crate, "HULL", godot)
    count = len(bpy.data.objects)
    g2 = generate_collision(crate, "BOX", godot)
    check("godot: no index in its name, so the second replaces the first's mesh",
          g1.name == g2.name == "Crate-convcolonly" and len(bpy.data.objects) == count and len(g2.data.vertices) == 8,
          f"{g1.name} {g2.name} {len(bpy.data.objects)} vs {count}")

    # 3: hull vertex cap
    ball = mk("Ball", lambda bm: bmesh.ops.create_uvsphere(bm, u_segments=64, v_segments=32, radius=1.0))
    capped = generate_collision(ball, "HULL", unreal)
    pts = co(ball)
    cap = unreal["collision"]["max_hull_verts"]
    check("hull: a 2,000-vertex sphere's hull stops at max_hull_verts, convex, still holds every vertex",
          len(pts) > 1900 and cap == 32 and 8 <= len(capped.data.vertices) <= cap and outside(capped, pts) < 1e-4
          and _concave_share(capped.data) < 1e-3,
          f"{len(capped.data.vertices)} verts, out={outside(capped, pts):.5f}, concave={_concave_share(capped.data):.4f}")
    def hull_volume(points):
        bm = bmesh.new()
        for p in points:
            bm.verts.new(p)
        bmesh.ops.convex_hull(bm, input=bm.verts[:])
        v = abs(bm.calc_volume()); bm.free()
        return v
    log = mk("Log", lambda bm: bmesh.ops.create_uvsphere(bm, u_segments=64, v_segments=32, radius=1.0,
                                                          matrix=Matrix.Rotation(0.5, 4, "Z") @ Matrix.Diagonal((4, 0.5, 0.2, 1))))
    ratio = hull_volume(co(generate_collision(log, "HULL", unreal))) / hull_volume(co(log))
    check("hull: a long thin mesh's capped hull stays close (under 1.35 x the full hull's volume)", ratio < 1.35, f"{ratio:.3f}")

    # 4: box, named per engine
    plank = mk("Plank", lambda bm: bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((4, 1, 0.2, 1))))
    for v in plank.data.vertices:
        v.co.z += 0.3 * (v.co.x > 0)  # a sloped plank: the box takes its local bounds
    box = generate_collision(plank, "BOX", unreal)
    b, p = co(box), co(plank)
    check("box: UBX on Unreal, 8 vertices on the plank's local bounds",
          box.name == "UBX_Plank_01" and len(b) == 8 and np.allclose(b.min(0), p.min(0)) and np.allclose(b.max(0), p.max(0)),
          f"{box.name} {b.min(0)} {b.max(0)} vs {p.min(0)} {p.max(0)}")
    unity = config_for("unity")
    check("box: UCX on Unity, the Godot box above is -convcolonly", generate_collision(plank, "BOX", unity).name == "UCX_Plank_01"
          and g2.name.endswith("-convcolonly"))

    # 5: capsule and sphere, read the way the engine reads them (from the bounds of their vertices)
    unreal = config_for("unreal")
    pole = mk("Pole", lambda bm: bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=0.3, radius2=0.3, depth=3.0,
                                                           matrix=Matrix.Rotation(math.radians(90), 4, "Y")))
    caps = generate_collision(pole, "CAPSULE", unreal)
    c, p = co(caps), co(pole)
    lo, hi = c.min(0), c.max(0)
    axis = int(np.argmax(hi - lo)); centre = (lo + hi) / 2
    r = max(np.delete(hi - lo, axis)) / 2; half = (hi - lo)[axis] / 2 - r
    rel = p - centre
    along = np.clip(rel[:, axis], -half, half)
    gap = np.linalg.norm(rel - np.outer(along, np.eye(3)[axis]), axis=1).max() - r
    check("capsule: UCP, its axis the longest local axis (X), every vertex within its radius of the axis segment",
          caps.name == "UCP_Pole_01" and axis == 0 and gap < 1e-4 and r < 0.45, f"axis={axis} r={r:.3f} half={half:.3f} gap={gap:.5f}")
    egg = mk("Egg", lambda bm: bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=1.0, matrix=Matrix.Diagonal((2, 0.5, 0.5, 1))))
    e, p = co(generate_collision(egg, "CAPSULE", unreal)), co(egg)
    mid = (e[:, 0].max() + e[:, 0].min()) / 2
    check("capsule: on rounded ends its caps stop at the mesh's tips (the shortest segment that still holds it), both ends alike",
          abs(np.ptp(e[:, 0]) - np.ptp(p[:, 0])) < 1e-3 and np.allclose(np.sort(e[:, 0] - mid), np.sort(mid - e[:, 0]), atol=1e-5),
          f"{np.ptp(e[:, 0]):.4f} vs {np.ptp(p[:, 0]):.4f}")
    sph = generate_collision(crate, "SPHERE", unreal)
    s = co(sph); lo, hi = s.min(0), s.max(0)
    reach = np.linalg.norm(exported - (lo + hi) / 2, axis=1).max() - (hi - lo).max() / 2
    check("sphere: USP, every exported vertex inside the sphere its bounds give", sph.name == "USP_Crate_01" and reach < 1e-4, f"{reach:.5f}")
    why = {e: refused(lambda e=e: generate_collision(pole, "CAPSULE", config_for(e))) for e in ("unity", "godot")}
    check("capsule: a profile without a capsule name refuses with the reason, nothing made", all("capsule" in w for w in why.values()), str(why))

    # 6: Edit Mode, the selected faces only, through the operator
    unreal = config_for("unreal")
    def two_cubes(bm):
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Translation((3, 0, 0)))
    pair = mk("Pair", two_cubes)
    select_only(pair)
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="DESELECT"); bpy.ops.object.mode_set(mode="OBJECT")
    for poly in pair.data.polygons:
        poly.select = poly.center.x < 1.5
    picked = [poly.index for poly in pair.data.polygons if poly.select]
    bpy.ops.object.mode_set(mode="EDIT")
    ret = bpy.ops.asset_validator.generate_collision(shape="HULL")
    piece = bpy.data.objects.get("UCX_Pair_01")
    in_edit = bpy.context.mode == "EDIT_MESH"
    bpy.ops.object.mode_set(mode="OBJECT")
    still = [poly.index for poly in pair.data.polygons if poly.select]
    check("edit mode: the hull comes from the selected faces only, back in Edit Mode with the same selection",
          ret == {"FINISHED"} and piece is not None and co(piece)[:, 0].max() < 0.51 and in_edit and still == picked,
          f"{ret} {piece and co(piece)[:, 0].max()} {in_edit} {still == picked}")

    # 7: refusals
    select_only(crate)
    hull_count = len([o for o in bpy.data.objects if o.name.startswith("UCX_Crate")])
    custom = refused(lambda: generate_collision(crate, "HULL", config_for("NONE")))
    unreal = config_for("unreal")
    select_only(hull)
    try:
        op = bpy.ops.asset_validator.generate_collision(shape="HULL")
    except RuntimeError as e:  # an operator that reports an ERROR raises here: that is its CANCELLED
        op = {"CANCELLED"} if "asset" in str(e) else str(e)
    select_only(pair)
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="DESELECT")
    try:
        none = bpy.ops.asset_validator.generate_collision(shape="BOX")
    except RuntimeError as e:
        none = {"CANCELLED"} if "faces" in str(e) else str(e)
    bpy.ops.object.mode_set(mode="OBJECT")
    check("refuses with no engine, a collision selected, or no faces selected; nothing made",
          "Engine" in custom and op == {"CANCELLED"} and none == {"CANCELLED"} and "UCX_Pair_02" not in bpy.data.objects
          and len([o for o in bpy.data.objects if o.name.startswith("UCX_Crate")]) == hull_count, f"{custom!r} {op} {none}")

    tile = mk("Tile", lambda bm: bmesh.ops.create_grid(bm, x_segments=4, y_segments=4, size=1.0))
    thick = {s: np.ptp(co(generate_collision(tile, s, unreal))[:, 2]) for s in ("HULL", "BOX")}
    check("a flat asset's hull and box get 1 cm of thickness: a hull with no volume can't be cooked",
          all(abs(v - 0.01) < 1e-6 for v in thick.values()), str(thick))

    def floor(bm):  # BudgetExact's grid: Blender's convex hull crashed on both thickened layers of it
        bmesh.ops.create_grid(bm, x_segments=125, y_segments=200, size=1.0)
        bmesh.ops.scale(bm, vec=(1.25, 2.0, 1.0), verts=bm.verts)
    big = co(generate_collision(mk("Floor", floor), "HULL", unreal))
    check("a 25k-vertex flat grid's hull: its 4 corners, 1 cm thick", len(big) == 8 and np.allclose(np.ptp(big, 0), (2.5, 4.0, 0.01)),
          f"{len(big)} verts, {np.ptp(big, 0)}")
    empty = mk("Hollow", lambda bm: None)
    select_only(empty, tile)
    try:
        mixed = bpy.ops.asset_validator.generate_collision(shape="SPHERE")
    except RuntimeError as e:
        mixed = str(e)
    check("an asset with nothing to wrap is skipped and the others still get theirs (no CANCELLED with changes made)",
          mixed == {"FINISHED"} and "USP_Tile_01" in bpy.data.objects and "USP_Hollow_01" not in bpy.data.objects, str(mixed))

    # 8: every engine's names read back as collisions of the asset
    back = {}
    for e in ("unreal", "unity", "godot"):
        c = config_for(e)
        for shape, template in c["collision"]["names"].items():
            name = template.format(owner="Rack_90", n=3)
            m = re.match(c["roles"]["collision"], name)
            back[f"{e}/{shape}"] = bool(m) and m.group("owner") == "Rack_90"
    check("names: every engine's templates read back through its roles.collision", back and all(back.values()), str(back))
except Exception:
    say("EXCEPTION\n" + traceback.format_exc())
say("DONE")
out.close()

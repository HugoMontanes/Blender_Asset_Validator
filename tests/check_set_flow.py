"""Phase 4: Set Flow, the selected edge loops moved onto the curve the surface across them follows."""
import sys, os, math, time, traceback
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
    from blender_asset_validator.core.steps import STEPS
    from blender_asset_validator.operations.topology import set_flow
    bav.register()
    scene = bpy.context.scene

    def sphere(u=32, v=16, polar=None):
        """A UV sphere of radius 1; `polar` remaps each vertex's polar angle (uneven parallels)."""
        bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=u, v_segments=v, radius=1)
        if polar:
            for vert in bm.verts:
                phi, theta = math.acos(max(-1, min(1, vert.co.z))), math.atan2(vert.co.y, vert.co.x)
                p = polar(phi)
                vert.co = (math.sin(p) * math.cos(theta), math.sin(p) * math.sin(theta), math.cos(p))
        return bm

    def parallel(bm, k):
        """The vertices of the k-th parallel from the top (k = 1 .. v - 1)."""
        zs = sorted({round(vert.co.z, 5) for vert in bm.verts}, reverse=True)
        return [vert for vert in bm.verts if round(vert.co.z, 5) == zs[k]]

    def select_loop(bm, verts):
        ring = set(verts)
        for e in bm.edges:
            e.select = all(vert in ring for vert in e.verts)

    def radius_error(verts):
        return max(abs(vert.co.length - 1) for vert in verts) * 100

    # 1: a sunk parallel comes back to the radius
    bm = sphere(); ring = parallel(bm, 5)
    for vert in ring:
        vert.co *= 0.9
    select_loop(bm, ring)
    counts = set_flow(bm)
    check("a 32 x 16 sphere's parallel sunk to 90 %: back on the radius (under 0.1 %)",
          radius_error(ring) < 0.1 and counts == {"moved": 32}, f"{radius_error(ring):.4f} % {counts}")
    bm.free()

    bm = sphere(v=8); ring = parallel(bm, 3)  # 45° steps: the circular handle is 7 % longer than chord / 3
    for vert in ring:
        vert.co *= 0.9
    select_loop(bm, ring)
    set_flow(bm)
    check("... and on a coarse 8-segment meridian (under 0.1 %)", radius_error(ring) < 0.1, f"{radius_error(ring):.4f} %")
    bm.free()

    uneven = lambda phi: phi + 0.25 * math.sin(2 * phi)

    # 2: uneven parallels: same radius, and each vertex keeps its spot along the meridian
    bm = sphere(polar=uneven); ring = parallel(bm, 5)
    before = [math.acos(vert.co.z) for vert in ring]
    step = abs(before[0] - math.acos(parallel(bm, 4)[0].co.z))
    for vert in ring:
        vert.co *= 0.9
    select_loop(bm, ring)
    set_flow(bm)
    slide = max(abs(math.acos(max(-1, min(1, vert.co.z / vert.co.length))) - b) for vert, b in zip(ring, before)) / step * 100
    check("uneven parallels: back on the radius (under 0.1 %)", radius_error(ring) < 0.1, f"{radius_error(ring):.4f} %")
    check("... each vertex slid under 1 % of the step along the meridian", slide < 1, f"{slide:.3f} %")
    bm.free()

    # 3: a flat grid: a wavy loop goes back to the plane, a straight one stays put
    def grid():
        bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=10, y_segments=10, size=1)
        return bm, [vert for vert in bm.verts if abs(vert.co.y) < 1e-6]
    bm, row = grid()
    for i, vert in enumerate(sorted(row, key=lambda p: p.co.x)):
        vert.co.z = 0.05 * (-1) ** i
    select_loop(bm, row)
    set_flow(bm)
    inner = [vert for vert in row if not vert.is_boundary]
    check("a flat grid's wavy loop: back in the plane", max(abs(vert.co.z) for vert in inner) < 1e-6,
          f"{max(abs(vert.co.z) for vert in inner):.2e}")
    bm.free()
    bm, row = grid()
    start = [vert.co.copy() for vert in bm.verts]
    select_loop(bm, row)
    set_flow(bm)
    check("... and a straight loop doesn't move", max((vert.co - s).length for vert, s in zip(bm.verts, start)) < 1e-6)
    bm.free()

    # 4: tension 0: the straight line from a to b
    bm = sphere(); ring = parallel(bm, 5)
    above, below = parallel(bm, 4), parallel(bm, 6)
    for vert in ring:
        vert.co *= 0.9
    select_loop(bm, ring)
    set_flow(bm, tension=0.0)

    def off_line(vert):
        a = min(above, key=lambda p: (p.co.xy.normalized() - vert.co.xy.normalized()).length).co
        b = min(below, key=lambda p: (p.co.xy.normalized() - vert.co.xy.normalized()).length).co
        return (vert.co - a).cross(b - a).length / (b - a).length
    check("Tension 0: each vertex on the line through its two ring neighbours", max(map(off_line, ring)) < 1e-5,
          f"{max(map(off_line, ring)):.2e}")
    bm.free()

    def uneven_slide(tension):
        """% of the step a sunk uneven parallel's vertices slide along the meridian, after Set Flow at `tension`."""
        bm = sphere(polar=uneven); ring = parallel(bm, 5)
        before = [math.acos(vert.co.z) for vert in ring]
        step = abs(before[0] - math.acos(parallel(bm, 4)[0].co.z))
        for vert in ring:
            vert.co *= 0.9
        select_loop(bm, ring)
        set_flow(bm, tension=tension)
        slide = max(abs(math.acos(max(-1, min(1, vert.co.z / vert.co.length))) - b) for vert, b in zip(ring, before)) / step * 100
        bm.free()
        return slide
    slides = [uneven_slide(t) for t in (0.0, 0.5, 2.0)]
    check("... and no tension slides vertices along the ring (0, 0.5, 2: under 1.5 % of the step)", max(slides) < 1.5, f"{slides}")  # tension 0 slid 8 % before

    # 5: two neighbouring parallels sunk together
    def two(iterations):
        bm = sphere(); ring = parallel(bm, 5) + parallel(bm, 6)
        for vert in ring:
            vert.co *= 0.9
        select_loop(bm, parallel(bm, 5)); edges = {e for e in bm.edges if e.select}
        select_loop(bm, parallel(bm, 6))
        for e in edges:
            e.select = True
        set_flow(bm, iterations=iterations)
        error = radius_error(ring); bm.free()
        return error
    once, many = two(1), two(20)
    check("two neighbouring parallels sunk together: back on the radius with 20 iterations (under 0.5 %)",
          many < 0.5 < once, f"1 iteration {once:.2f} %, 20: {many:.3f} %")

    # 6: what's skipped
    bm = sphere()
    meridian = [vert for vert in bm.verts if abs(vert.co.y) < 1e-6 and vert.co.x >= -1e-6]  # pole to pole, x >= 0
    poles = [vert for vert in bm.verts if len(vert.link_edges) != 4]
    start = {vert: vert.co.copy() for vert in poles}
    select_loop(bm, meridian)
    counts = set_flow(bm)
    check("a meridian: its 2 poles skipped and not moved",
          counts.get("at a pole or border") == 2 and all((vert.co - start[vert]).length < 1e-9 for vert in poles), f"{counts}")
    ring = parallel(bm, 5)
    edges = {e for e in bm.edges if e.select}
    select_loop(bm, ring)
    for e in edges:
        e.select = True
    counts = set_flow(bm)
    check("a meridian and a parallel: the crossing skipped", counts.get("where loops cross") == 1, f"{counts}")
    select_loop(bm, parallel(bm, 1))  # next to the pole: the ring across ends there
    counts = set_flow(bm)
    check("the parallel next to a pole: skipped, its ring ends at the pole",
          counts == {"moved": 0, "where the ring across is too short": 32}, f"{counts}")
    bm.free()

    bm, row = grid()
    select_loop(bm, row)
    for e in bm.edges:
        e.smooth = not e.select
    for i, vert in enumerate(sorted(row, key=lambda p: p.co.x)):
        vert.co.z = 0.05 * (-1) ** i
    start = [vert.co.copy() for vert in row]
    counts = set_flow(bm)
    check("a loop marked sharp: skipped, not moved", counts.get("on a hard edge") == 9 and counts["moved"] == 0
          and all((vert.co - s).length < 1e-9 for vert, s in zip(row, start)), f"{counts}")
    bm.free()
    bm, row = grid()
    for vert in bm.verts:
        if vert.co.y > 1e-6:
            vert.co.z = vert.co.y  # folded 45° along the row
    select_loop(bm, row)
    counts = set_flow(bm)
    check("a 45° fold not marked sharp: moved (the angle alone doesn't count, a sunk loop is a fold too)",
          counts["moved"] == 9, f"{counts}")
    check("... and the grid's border loop: skipped as a border",
          (select_loop(bm, [vert for vert in bm.verts if abs(vert.co.x + 1) < 1e-6]), set_flow(bm))[1].get("at a pole or border") == 11)
    bm.free()

    # a triangular prism: the ring across each lengthwise loop has 3 vertices, no curve to follow
    bm = bmesh.new()  # open-ended, 5 rings high: the 3 middle vertices of a corner have 4 edges and no border
    rows = [[bm.verts.new((math.cos(k * 2 * math.pi / 3), math.sin(k * 2 * math.pi / 3), z / 2)) for k in range(3)] for z in range(5)]
    for z in range(4):
        for k in range(3):
            bm.faces.new((rows[z][k], rows[z][(k + 1) % 3], rows[z + 1][(k + 1) % 3], rows[z + 1][k]))
    corner = [row[0] for row in rows]
    start = [vert.co.copy() for vert in corner]
    select_loop(bm, corner)
    counts = set_flow(bm)
    check("a triangular prism's lengthwise loop: skipped, its ring across is 3 vertices",
          counts.get("where the ring across is too short") == 3 and all((vert.co - s).length < 1e-9 for vert, s in zip(corner, start)),
          f"{counts}")
    bm.free()

    # 7: the operator: Edit Mode only, every object in it, nothing selected
    objs = []
    for name in ("FlowA", "FlowB"):
        bm = sphere(); me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
        o = bpy.data.objects.new(name, me); scene.collection.objects.link(o); objs.append(o)
    try:
        bpy.ops.asset_validator.set_flow()
        in_object_mode = "ran"
    except RuntimeError as e:
        in_object_mode = str(e)
    check("Object Mode: Set Flow doesn't run, and says why", "Edit Mode" in in_object_mode, in_object_mode.strip()[:120])
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.mode_set(mode="EDIT")
    for o in objs:
        bm = bmesh.from_edit_mesh(o.data)
        for e in bm.edges:
            e.select = False
        bmesh.update_edit_mesh(o.data)
    try:
        nothing = str(bpy.ops.asset_validator.set_flow())
    except RuntimeError as e:  # its ERROR report raises in the background
        nothing = str(e)
    check("Edit Mode with nothing selected: cancelled, and says why", "Select one or more edge loops" in nothing, nothing.strip())
    for o in objs:
        bm = bmesh.from_edit_mesh(o.data)
        ring = parallel(bm, 5)
        for vert in ring:
            vert.co *= 0.9
        select_loop(bm, ring)
        bmesh.update_edit_mesh(o.data)
    result = bpy.ops.asset_validator.set_flow()
    meshes = [bmesh.from_edit_mesh(o.data) for o in objs]  # kept: a freed bmesh frees its vertices
    errors = [radius_error(parallel(bm, 5)) for bm in meshes]
    check("two objects in Edit Mode: both fixed", result == {"FINISHED"} and max(errors) < 0.1, f"{result} {errors}")
    bpy.ops.object.mode_set(mode="OBJECT")
    # Alt+D: a linked duplicate, same mesh. 5.2 already puts only one of them in Edit Mode, so this guards the
    # behaviour, not objects_in_mode_unique_data (unchecked on 4.2)
    twin = objs[0].copy()
    scene.collection.objects.link(twin)
    for o in objs:
        o.select_set(False)
    objs[0].select_set(True); twin.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    bm = bmesh.from_edit_mesh(objs[0].data)
    ring = parallel(bm, 5)
    for vert in ring:
        vert.co *= 0.9
    select_loop(bm, ring)
    bmesh.update_edit_mesh(objs[0].data)
    bpy.ops.asset_validator.set_flow(tension=0.5)
    bm = bmesh.from_edit_mesh(objs[0].data)
    linked = [vert.co.length for vert in parallel(bm, 5)]
    bpy.ops.object.mode_set(mode="OBJECT")
    bm = sphere(); ring = parallel(bm, 5)  # the same loop flowed once, on its own
    for vert in ring:
        vert.co *= 0.9
    select_loop(bm, ring)
    set_flow(bm, tension=0.5)
    alone = ring[0].co.length; bm.free()
    check("a linked duplicate in Edit Mode too: its mesh flowed once, as on its own",
          max(abs(r - alone) for r in linked) < 1e-5, f"{min(linked):.5f}..{max(linked):.5f} vs {alone:.5f}")
    check("Set Flow is in the Topology step's text", "Set Flow" in STEPS[2][1])

    # 8: speed
    bm = sphere(u=200, v=104)  # every other parallel: neighbouring ones selected together would select the meridians too
    edges = set()
    for ring in [parallel(bm, k) for k in range(3, 102, 2)]:  # all found before any moves
        for vert in ring:
            vert.co *= 0.99
        select_loop(bm, ring); edges |= {e for e in bm.edges if e.select}
    for e in edges:
        e.select = True
    t = time.perf_counter(); counts = set_flow(bm); took = time.perf_counter() - t
    check("10,000 selected vertices in under 2 s", counts["moved"] == 10_000 and took < 2, f"{took:.2f} s {counts}")
    bm.free()
except Exception:
    say("EXCEPTION\n" + traceback.format_exc())
say("DONE")
out.close()

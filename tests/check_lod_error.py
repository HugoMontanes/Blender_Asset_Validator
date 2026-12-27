"""Phase 4: check_lod_error, how far each LOD strays from its asset and the screen size from which that's under a
pixel, and the LOD Error heatmap."""
import sys, os, re, traceback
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
    bpy.ops.wm.read_factory_settings(use_empty=True)
    import blender_asset_validator as bav
    from blender_asset_validator.core import engine
    from blender_asset_validator.core.steps import STEPS
    from blender_asset_validator.checks.geometry import check_lod_error
    from blender_asset_validator.operations import lod as lod_ops
    from blender_asset_validator.operations.heatmap import HEAT, show_heatmap
    bav.register()
    scene = bpy.context.scene
    scene.asset_validator_engine = "unreal"
    cfg = engine.load_config()
    cfg["lod"]["quads"] = "never"  # the screen-size maths below was measured on triangle LODs

    def grid(name, bump=0.0, n=20):
        """A 2 x 2 m grid of n x n quads; the middle 5 x 5 vertices raised by `bump`."""
        mid = range(n // 2 - 2, n // 2 + 3)
        verts = [(x * 2 / n - 1, y * 2 / n - 1, bump if x in mid and y in mid else 0) for y in range(n + 1) for x in range(n + 1)]
        faces = [(y * (n + 1) + x, y * (n + 1) + x + 1, (y + 1) * (n + 1) + x + 1, (y + 1) * (n + 1) + x) for y in range(n) for x in range(n)]
        me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces)
        o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
        return o

    def notes(o, what="", c=cfg, severity=None):
        return [r for r in check_lod_error([o], c) if what in r.message and (severity is None or r.severity.name == severity)]

    def sizes(message):
        return [float(s) for s in re.findall(r"from screen size ([\d.]+)", message)]

    # 1: a sphere's generated LODs: error and screen size
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=64, v_segments=32, radius=1)  # LOD3 of a 32 x 16 one (51 tris) strays 1.4 %
    me = bpy.data.meshes.new("Ball"); bm.to_mesh(me); bm.free()
    ball = bpy.data.objects.new("Ball", me); scene.collection.objects.link(ball)
    lod_ops.generate_lods([ball], cfg)
    lods = lod_ops.lods_of(ball)
    strays, diagonal = lod_ops.lod_strays(ball, lods)
    info = notes(ball, severity="INFO")
    expected = [round(100 / (s * 1080), 2) for s in strays]
    check("a sphere's 3 generated LODs: one INFO, a screen size each, 100 / (% x 1080), 'any' past 1",
          len(info) == 1 and len(lods) == 3 and sizes(info[0].message) == [e for e in expected if e < 1]
          and info[0].message.count("at any screen size") == sum(e >= 1 for e in expected) == 1,
          f"{expected} {[r.message for r in info]}")
    check("... with the stray in % and mm of the world diagonal",
          all(f"{s:.1f} % ({s * diagonal * 10:.1f} mm)" in info[0].message for s in strays), info[0].message if info else "")
    tall = dict(cfg, lod=dict(cfg["lod"], screen_height=2160))
    check("lod.screen_height 2160: half the screen sizes",
          np.allclose(sizes(notes(ball, c=tall, severity="INFO")[0].message), [100 / (s * 2160) for s in strays], atol=0.006))
    check("good generated LODs: no warning", not notes(ball, severity="WARNING"), str([r.message for r in notes(ball, severity="WARNING")]))

    # 2: hand-made LODs
    bump = grid("Bump", bump=0.3)
    grid("Bump_LOD1")
    found = notes(bump, "strays", severity="WARNING")
    check("a hand-made LOD missing the asset's bump (a dent): warned", len(found) == 1 and "'Bump_LOD1'" in found[0].message,
          str([r.message for r in check_lod_error([bump], cfg)]))
    check("... and its INFO gives no screen size (it would round to 0.01)",
          "Bump_LOD1 10.5 % (300.0 mm), past lod.max_deviation, no screen size" in notes(bump, severity="INFO")[0].message
          and not sizes(notes(bump, severity="INFO")[0].message), notes(bump, severity="INFO")[0].message)
    flat = grid("Flat")
    grid("Flat_LOD1", bump=0.3)
    found = notes(flat, "strays", severity="WARNING")
    check("a hand-made LOD with a spike the asset doesn't have: warned", len(found) == 1 and "'Flat_LOD1'" in found[0].message,
          str([r.message for r in check_lod_error([flat], cfg)]))
    good = grid("Good")
    grid("Good_LOD1"); grid("Good_LOD2")
    check("a hand-made LOD matching its asset: only the INFO, 'at any screen size'",
          [r.severity.name for r in check_lod_error([good], cfg)] == ["INFO"] and "at any screen size" in notes(good)[0].message,
          str([r.message for r in check_lod_error([good], cfg)]))

    # 3: order
    order = grid("Order")
    grid("Order_LOD1", bump=0.01); grid("Order_LOD2")  # 1 cm: 0.4 %, within the limit
    found = notes(order, "strays more")
    check("LOD1 strays more than LOD2: warned", len(found) == 1 and "'Order_LOD1'" in found[0].message,
          str([r.message for r in check_lod_error([order], cfg)]))
    check("two LODs straying the same: no order warning", not notes(good, "strays more"))
    worse = grid("Worse")
    grid("Worse_LOD1", bump=0.3); grid("Worse_LOD2")
    check("LOD1 past the limit, LOD2 exact: its own warning only, no order one on top",
          len(notes(worse, "strays", severity="WARNING")) == 1 and not notes(worse, "strays more"),
          str([r.message for r in check_lod_error([worse], cfg)]))
    noise = grid("Noise")
    grid("Noise_LOD1", bump=0.001); grid("Noise_LOD2")
    check("LOD1 1 mm off, LOD2 exact: the same once rounded as shown, no order warning", not notes(noise, "strays more"),
          str([r.message for r in check_lod_error([noise], cfg)]))

    # 4: what exports, in the world
    shifted = grid("Shifted")
    grid("Shifted_LOD1")
    shifted.modifiers.new("Displace", "DISPLACE").strength = 0.3  # no texture: the whole grid moves 0.15 m along its normal
    check("the asset's modifiers count (a Displace moves it off its LOD)", len(notes(shifted, "strays", severity="WARNING")) == 1)
    scaled = grid("Scaled")
    grid("Scaled_LOD1").scale = (1.2, 1.2, 1.2)
    bpy.context.view_layer.update()
    check("a LOD scaled 1.2 strays (world, not local)", len(notes(scaled, "strays", severity="WARNING")) == 1)
    side = grid("Side")
    grid("Side_LOD1").location = (2.4, 0, 0)  # laid out beside its asset, as the stress scene's RockManual_LOD1
    bpy.context.view_layer.update()
    found = notes(side, "strays", severity="WARNING")
    check("a LOD beside its asset: the warning says how far it sits, and to move it", len(found) == 1
          and "sits 2.40 m from it" in found[0].message and found[0].fix_hint == "Move it onto its asset", str([r.message for r in found]))
    check("... a LOD that is only off in shape doesn't say it sits apart", "sits" not in notes(bump, "strays", severity="WARNING")[0].message)
    empty = grid("Hollow")
    bpy.data.objects.new("Hollow_LOD1", bpy.data.meshes.new("Hollow_LOD1"))
    scene.collection.objects.link(bpy.data.objects["Hollow_LOD1"])
    found = notes(empty, "strays", severity="WARNING")
    check("a LOD with no faces strays 100 %", len(found) == 1 and "100.0 %" in found[0].message, str([r.message for r in found]))

    import numpy as _np
    broken = grid("Broken")
    bad = grid("Broken_LOD1")
    loops = _np.zeros(len(bad.data.loops), _np.int32); bad.data.loops.foreach_get("vertex_index", loops)
    loops[3] = 99999; bad.data.loops.foreach_set("vertex_index", loops)  # a corner on a vertex that doesn't exist
    found = check_lod_error([broken], cfg)
    check("an invalid hand-made LOD: the check doesn't raise, the INFO says it can't be measured",
          len(found) == 1 and "Broken_LOD1 can't be measured: its mesh is invalid" in found[0].message, str([r.message for r in found]))

    # 5: the heatmap, each way on its own
    def heat(o):
        show_heatmap(o, "LOD_ERROR", cfg)
        return np.array([c.color[:] for c in o.data.color_attributes[HEAT].data]).reshape(-1, 4, 4)[:, 0, :3]
    red = lambda c: c[0] > 0.9 and c[2] < 0.1
    grid("Dome", bump=0.3)
    one = grid("Dome_LOD1", n=1)  # one quad: its triangle centres lie over flat ground, only the dome's vertices are off
    check("LOD Error: a one-quad LOD that lost the dome is red (what was lost)", red(heat(one)[0]), str(heat(one)))
    grid("Plate", n=1)
    spiked = grid("Plate_LOD1", bump=0.3)  # the plate's 4 corners land far from the spike: only its own centres see it
    colors = heat(spiked)
    middle, corner = 10 * 20 + 10, 0
    check("... a LOD with a spike the plate lacks: red at the spike (its own faces), blue at the corner",
          red(colors[middle]) and colors[corner, 2] > 0.9, f"{colors[middle]} {colors[corner]}")
    grid("Pin")
    pin = grid("Pin_LOD1")
    pin.data.vertices[10 * 21 + 10].co.z = 0.1  # one vertex pulled 10 cm (3.5 %): its triangles' centres sit a third of that out
    check("... a single vertex pulled out: the faces around it are red (corners, not only centres)",
          red(heat(pin)[10 * 20 + 10]), str(heat(pin)[10 * 20 + 10]))
    strap = grid("Strap", n=200)  # 40,401 vertices: _stray samples every 3rd
    strap.data.vertices[100 * 201 + 100].co.z = 0.3  # index 20200, between two samples
    strap.data.update()
    one = grid("Strap_LOD1", n=1)
    check("... a lost detail between the samples still shows (the heatmap reads every vertex)", red(heat(one)[0]), str(heat(one)))
    show_heatmap(bump, "LOD_ERROR", cfg)
    gray = np.array([c.color[:3] for c in bump.data.color_attributes[HEAT].data])
    check("... and all gray on an asset", np.allclose(gray, 0.5))

    # 6: step, and nothing without LODs
    check("an asset without LODs: nothing", not check_lod_error([grid("Alone")], cfg))
    check("check_lod_error is in Budget & LODs", "check_lod_error" in STEPS[4][2])
except Exception:
    say("EXCEPTION\n" + traceback.format_exc())
say("DONE")
out.close()

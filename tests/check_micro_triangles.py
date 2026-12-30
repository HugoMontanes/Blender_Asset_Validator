"""Phase 4: check_micro_triangles, triangles under a 2x2-pixel shading block at the smallest screen size each mesh
is shown at, and geometry.max_gpu_vertices (the mobile preset's 16-bit index limit) in check_shading."""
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
import bpy
try:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    import blender_asset_validator as bav
    from blender_asset_validator.core import engine
    from blender_asset_validator.core.steps import STEPS
    from blender_asset_validator.checks.geometry import check_micro_triangles
    from blender_asset_validator.checks.shading import check_shading
    bav.register()
    scene = bpy.context.scene
    scene.asset_validator_engine = "unreal"
    cfg = engine.load_config()

    def patch(n, size=1.0, at=0.0):
        """Verts and faces of a flat size x size grid of n x n quads, its corner at (at, 0)."""
        verts = [(at + x * size / n, y * size / n, 0) for y in range(n + 1) for x in range(n + 1)]
        faces = [(y * (n + 1) + x, y * (n + 1) + x + 1, (y + 1) * (n + 1) + x + 1, (y + 1) * (n + 1) + x) for y in range(n) for x in range(n)]
        return verts, faces

    def mesh(name, *parts):
        verts, faces = [], []
        for v, f in parts:
            faces += [tuple(i + len(verts) for i in face) for face in f]
            verts += v
        me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces)
        o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
        return o

    def notes(o, c=cfg, on=None):
        return [r for r in check_micro_triangles([o], c) if on is None or r.object_name == on]

    def messages(o, c=cfg):
        return str([r.message for r in check_micro_triangles([o], c)])

    # 1: no LODs, at lod.min_screen_size (0.1): a 1 m grid of 100 x 100 quads covers 0.3 px² a triangle
    fine = mesh("Fine", patch(100))
    found = notes(fine)
    check("100 x 100 quads on 1 m, no LODs: warned at screen size 0.10, all of them, 'Generate LODs'",
          len(found) == 1 and "at screen size 0.10" in found[0].message and "20,000 of its 20,000 triangles (100 %)" in found[0].message
          and "it has no LODs" in found[0].message and found[0].fix_hint == "Generate LODs", messages(fine))
    check("10 x 10 quads (29 px² a triangle): nothing", not notes(mesh("Coarse", patch(10))), messages(bpy.data.objects["Coarse"]))

    # 2: the asset is measured where its LOD1 takes over
    dense = mesh("Dense", patch(100))
    mesh("Dense_LOD1", patch(100)).location.z = 0.005  # 5 mm off: strays 0.35 %, takes over from 100 / (0.35 x 1080) = 0.26
    bpy.context.view_layer.update()
    found = notes(dense, on="Dense")
    check("an asset whose LOD1 strays 0.35 %: measured at 0.26, where it takes over",
          len(found) == 1 and "at screen size 0.26 (where 'Dense_LOD1' takes over)" in found[0].message, messages(dense))
    exact = mesh("Exact", patch(100))
    mesh("Exact_LOD1", patch(100))
    check("an exact LOD1 (it can take over at any size): the asset is measured at 1, and passes; the LOD at 0.10 doesn't",
          not notes(exact, on="Exact") and "at screen size 0.10" in notes(exact, on="Exact_LOD1")[0].message, messages(exact))

    off = mesh("Off", patch(100))
    mesh("Off_LOD1", patch(100)).location.z = 0.1  # 7 %: past lod.max_deviation, no screen size to switch at
    bpy.context.view_layer.update()
    found = notes(off, on="Off")
    check("a LOD1 past the limit: the asset is measured at lod.min_screen_size, and says why",
          len(found) == 1 and "at screen size 0.10 (lod.min_screen_size: the LODs after it are past lod.max_deviation" in found[0].message
          and not notes(off, on="Off_LOD1"), messages(off))
    full = mesh("Full", patch(10), patch(2, size=0.001, at=2))  # 0.07 px² a tiny triangle even filling the screen
    mesh("Full_LOD1", patch(10), patch(2, size=0.001, at=2))
    tight = dict(cfg, geometry=dict(cfg["geometry"], max_micro_triangles=0.01, min_micro_triangles=0))
    found = notes(full, tight, on="Full")
    check("an exact LOD1: the asset is still measured at 1, not 'any' (tiny triangles show even filling the screen)",
          len(found) == 1 and "at screen size 1.00" in found[0].message, messages(full, tight))

    floored = dict(cfg, lod=dict(cfg["lod"], min_screen_size=0.2))
    clamp = mesh("Clamp", patch(150))
    mesh("Clamp_LOD1", patch(150)).location.z = 0.008  # 0.57 %: would take over at 0.16, under min_screen_size 0.2
    bpy.context.view_layer.update()
    found = notes(clamp, floored, on="Clamp")
    check("a LOD taking over below lod.min_screen_size: the mesh before it is measured at min_screen_size, not under",
          len(found) == 1 and "at screen size 0.20 (where 'Clamp_LOD1' takes over)" in found[0].message, messages(clamp, floored))
    ooo = mesh("Ooo", patch(150))
    mesh("Ooo_LOD1", patch(150)).location.z = 0.00707  # 0.5 %: takes over at 0.19
    mesh("Ooo_LOD2", patch(150)).location.z = 0.00283  # 0.2 %: at 0.46, first, so LOD1 is never on screen
    bpy.context.view_layer.update()
    found = notes(ooo)
    check("LOD2 straying less than LOD1: the asset is measured where LOD2 takes over, LOD1 not at all (never shown)",
          "at screen size 0.46 (where 'Ooo_LOD2' takes over)" in notes(ooo, on="Ooo")[0].message and not notes(ooo, on="Ooo_LOD1"),
          messages(ooo))

    # 3: the last LOD at lod.min_screen_size
    shown = mesh("Shown", patch(20))
    mesh("Shown_LOD1", patch(20))  # 1.3 mm² triangles: 7 px² at 0.1, 1.8 px² at 0.05
    check("the last LOD passes at lod.min_screen_size 0.1", not notes(shown), messages(shown))
    any_count = dict(cfg, geometry=dict(cfg["geometry"], min_micro_triangles=0))  # these grids have 800 triangles
    low = dict(any_count, lod=dict(cfg["lod"], min_screen_size=0.05))
    found = notes(shown, low)
    check("... and is warned at 0.05", len(found) == 1 and found[0].object_name == "Shown_LOD1" and "at screen size 0.05" in found[0].message
          and "the smallest it's shown" in found[0].message, messages(shown, low))

    spread = mesh("Spread", patch(20), ([(10, 0, 0)], []))  # a stray vertex 10 m out: the asset's sphere is 10 m across
    mesh("Spread_LOD1", patch(20))  # the same grid (the 99th percentile ignores the stray vertex), 1.4 m across itself
    found = notes(spread, any_count, on="Spread_LOD1")
    check("a LOD is sized by its asset's sphere, not its own (screen size is the asset's): warned",
          len(found) == 1, messages(spread, any_count))

    # 4: the share, and the selection
    mixed = mesh("Mixed", patch(10), patch(2, size=0.01, at=2))  # 200 coarse triangles and 8 tiny ones: 4 %
    check("4 % micro, under geometry.max_micro_triangles (10 %): nothing", not notes(mixed), messages(mixed))
    few = dict(cfg, geometry=dict(cfg["geometry"], max_micro_triangles=0.01))
    check("... past 1 %, but 8 is under geometry.min_micro_triangles (1,000): nothing", not notes(mixed, few), messages(mixed, few))
    strict = dict(cfg, geometry=dict(cfg["geometry"], max_micro_triangles=0.01, min_micro_triangles=8))
    found = notes(mixed, strict)
    check("... warned at 8", len(found) == 1 and "8 of its 208 triangles" in found[0].message, messages(mixed, strict))
    found[0].select()
    bpy.ops.object.mode_set(mode="OBJECT")
    picked = [p.index for p in mixed.data.polygons if p.select]
    check("its select picks the tiny faces", picked == [100, 101, 102, 103], str(picked))
    mixed.modifiers.new("Bevel", "BEVEL").width = 0.0001
    check("with a modifier: no select (the exported faces aren't obj.data's)", notes(mixed, strict)[0].select is None)

    # The LODs aren't exported (Godot, no Engine): the asset is shown alone, at every size
    alone = dict(cfg, lod=dict(cfg["lod"], export_target="none"))
    found = notes(dense, alone)
    check("lod.export_target none: the asset is measured at min_screen_size, its LODs not at all",
          len(found) == 1 and found[0].object_name == "Dense" and "LODs aren't exported" in found[0].message, messages(dense, alone))

    # Nothing micro at min_screen_size (the smallest any mesh is shown): the LODs' strays aren't measured
    from blender_asset_validator.checks import geometry as geo
    real = geo.lod_strays
    def measured(*a):
        raise AssertionError("lod_strays was called")
    geo.lod_strays = measured
    try:
        cheap = mesh("Cheap", patch(10)); mesh("Cheap_LOD1", patch(10))
        check("a coarse asset with a LOD: nothing, and no strays measured", not check_micro_triangles([cheap], cfg))
    finally:
        geo.lod_strays = real

    # 5: geometry.max_gpu_vertices
    def gpu_error(o, c):
        return [r for r in check_shading([o], c) if "max_gpu_vertices" in r.message]
    big, small = mesh("Big", patch(260)), mesh("Small", patch(200))  # one normal, no UVs: a GPU vertex per vertex, 68,121 and 40,401
    check("no limit by default: nothing", not gpu_error(big, cfg))
    scene.asset_validator_preset = "mobile"
    mobile = engine.load_config()
    scene.asset_validator_preset = "NONE"
    found = gpu_error(big, mobile)
    check("the mobile preset: 68,121 GPU vertices is an error", len(found) == 1 and found[0].severity.name == "ERROR"
          and "68,121 GPU vertices, over geometry.max_gpu_vertices (65,535)" in found[0].message, str([r.message for r in found]))
    check("... 40,401 isn't", not gpu_error(small, mobile))
    quiet = dict(mobile, geometry=dict(mobile["geometry"], check_shading=False))
    check("geometry.check_shading false: the advice goes, the hard limit stays (and only it)",
          [r.message for r in check_shading([big], quiet)] == [r.message for r in gpu_error(big, mobile)],
          str([r.message for r in check_shading([big], quiet)]))

    # 6: step
    check("check_micro_triangles is in Budget & LODs", "check_micro_triangles" in STEPS[4][2])
except Exception:
    say("EXCEPTION\n" + traceback.format_exc())
say("DONE")
out.close()

"""Phase 5: Retopologize on a sculpt named <asset>_high makes its low, and takes a triangle target."""
import sys, os, io, traceback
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
from mathutils import Matrix
try:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    import blender_asset_validator as bav
    from blender_asset_validator.core import engine
    from blender_asset_validator.core.roles import role, highs_of
    from blender_asset_validator.checks.naming import check_bake_pairs
    bav.register()
    scene = bpy.context.scene
    config = engine.load_config()

    def sphere(name, u=64, v=32):
        bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=u, v_segments=v, radius=1.0)
        me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
        o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
        return o

    def tris(o): return sum(len(p.vertices) - 2 for p in o.data.polygons)

    def retopo(obj, **props):
        """(new objects, what the operator printed)."""
        bpy.ops.object.select_all(action="DESELECT"); obj.hide_set(False); obj.select_set(True); bpy.context.view_layer.objects.active = obj
        before, real, printed = set(bpy.data.objects), sys.stdout, io.StringIO()
        sys.stdout = printed
        try:
            bpy.ops.asset_validator.retopologize(**props)
        finally:
            sys.stdout = real
        return [o for o in bpy.data.objects if o not in before], printed.getvalue()

    # 1. a sculpt named as a high makes its low
    sculpt = sphere("Sculpt_high")
    new, note = retopo(sculpt)
    low = new[0] if len(new) == 1 else None
    check("high: the retopo is named as its low", low is not None and low.name == "Sculpt" and low.data.name == "Sculpt",
          f"{[o.name for o in new]} {note.strip()}")
    if low:
        check("high: the low is an asset, paired with the high", role(low, config) == "asset" and highs_of(low, config) == [sculpt])
    check("high: hidden", not sculpt.visible_get())
    check("high: no bake pairs warning", not check_bake_pairs([sculpt], config), str([r.message for r in check_bake_pairs([sculpt], config)]))

    # 2. its low exists already: <base>_Retopo, which isn't another high
    for base, taken in (("Taken", "Taken"), ("Paired", "Paired_low")):
        sphere(taken, 8, 4)
        new, note = retopo(sphere(f"{base}_high"))
        name = new[0].name if len(new) == 1 else None
        check(f"'{taken}' exists: named {base}_Retopo, an asset, and says why",
              name == f"{base}_Retopo" and role(new[0], config) == "asset" and f"'{taken}'" in note, f"{name} {note.strip()}")

    # an Armature holds the name: object names are file-wide, so the low can't have it either
    hero_rig = bpy.data.objects.new("Hero", bpy.data.armatures.new("Hero")); scene.collection.objects.link(hero_rig)
    new, note = retopo(sphere("Hero_high"))
    check("an Armature named 'Hero': Hero_Retopo, saying the name is taken",
          [o.name for o in new] == ["Hero_Retopo"] and "the name 'Hero' is taken" in note, f"{[o.name for o in new]} {note.strip()}")

    # 3. not a high: as before
    new, _ = retopo(sphere("Rock"))
    check("not a high: <name>_Retopo", [o.name for o in new] == ["Rock_Retopo"], str([o.name for o in new]))

    # 4. a triangle target, far below what the ratio's minimum reaches
    dense = sphere("Dense", 200, 200)
    say(f"   Dense: {tris(dense):,} tris")
    new, note = retopo(dense, triangles=2000)
    got = tris(new[0]) if new else 0
    # QuadriFlow, seed 0 and all, gave 1,192 to 2,050 across runs; without the target it's 39,834
    check("Target Triangles 2,000: between 1,000 and 3,000", 1000 <= got <= 3000, f"{got:,} {note.strip()}")

    # 5. the ratio stops at the polycount budget; a target doesn't
    scene.asset_validator_preset = "mobile"
    budget = engine.load_config()["geometry"]["max_triangles"]
    new, note = retopo(dense, ratio=0.5)
    got = tris(new[0]) if new else 0
    check(f"ratio 0.5 with a {budget:,} budget: under it, and says so", got <= budget and "budget" in note, f"{got:,} {note.strip()}")
    bm = bmesh.new(); bmesh.ops.create_monkey(bm); bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=3, use_grid_fill=True)
    me = bpy.data.meshes.new("Suzanne"); bm.to_mesh(me); bm.free()
    suzanne = bpy.data.objects.new("Suzanne", me); scene.collection.objects.link(suzanne)
    new, note = retopo(suzanne, ratio=0.5)
    got = tris(new[0]) if new else 0
    check(f"Suzanne capped: under the {budget:,} budget (5,092 aiming at it)", got <= budget and "still over" not in note, f"{got:,} {note.strip()}")
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=64, v_segments=32, radius=1.0)
    for i in range(500):  # 6,000 triangles in parts too small to remesh: they keep their faces
        bmesh.ops.create_cube(bm, size=0.02, matrix=Matrix.Translation((2 + i % 25 * 0.05, i // 25 * 0.05, 0)))
    me = bpy.data.meshes.new("Studs"); bm.to_mesh(me); bm.free()
    studs = bpy.data.objects.new("Studs", me); scene.collection.objects.link(studs)
    new, note = retopo(studs, ratio=0.9)
    got = tris(new[0]) if new else 0
    check("small parts keep it over the budget: says so", got > budget and "still over the polycount budget" in note, f"{got:,} {note.strip()}")
    new, note = retopo(dense, triangles=8000)
    got = tris(new[0]) if new else 0
    check("Target Triangles 8,000 past the budget: kept", got > budget * 1.1 and "budget" not in note, f"{got:,} {note.strip()}")
except Exception:
    say("EXCEPTION\n" + traceback.format_exc())
say("DONE")
out.close()

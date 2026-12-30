"""Phase 5: check_skin_weights, on meshes an Armature deforms: too many bone influences, vertices
with no bone weight, vertex groups that deform nothing."""
import sys, os, re, time, traceback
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
try:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    import blender_asset_validator as bav
    from blender_asset_validator.core import engine
    from blender_asset_validator.core.steps import STEPS
    from blender_asset_validator.checks import skinning
    bav.register()
    scene = bpy.context.scene

    def config_for(name, preset="NONE"):
        scene.asset_validator_engine, scene.asset_validator_preset = name, preset
        return engine.load_config()
    default, unreal, unreal_mobile = config_for("NONE"), config_for("unreal"), config_for("unreal", "mobile")

    arm_data = bpy.data.armatures.new("Rig"); arm = bpy.data.objects.new("Rig", arm_data); scene.collection.objects.link(arm)
    bpy.context.view_layer.objects.active = arm; bpy.ops.object.mode_set(mode="EDIT")
    for i, name in enumerate(["B0", "B1", "B2", "B3", "B4", "B5", "Bone2", "NoDeform"]):
        b = arm_data.edit_bones.new(name); b.head = (i, 0, 0); b.tail = (i, 0, 1)
    bpy.ops.object.mode_set(mode="OBJECT")
    arm_data.bones["NoDeform"].use_deform = False

    def body(name):
        bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=3, y_segments=3, size=1.0)
        me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
        o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
        return o
    def weights(o, v):
        return {o.vertex_groups[g.group].name: round(g.weight, 6) for g in o.data.vertices[v].groups}
    def results(objs, cfg, word):
        return [r for r in skinning.check_skin_weights(objs, cfg) if word in r.message]

    o = body("Body")
    groups = {n: o.vertex_groups.new(name=n) for n in ["B0", "B1", "B2", "B3", "B4", "Bone2", "NoDeform", "spine.001", "uv_importance", "thick"]}
    for n, w in zip(["B0", "B1", "B2", "B3", "B4"], [0.5, 0.4, 0.3, 0.2, 0.1]):
        groups[n].add([0], w, "REPLACE")
    groups["B0"].add(list(range(1, 13)), 1.0, "REPLACE")
    groups["NoDeform"].add([13], 1.0, "REPLACE")  # 13: only a bone that doesn't deform; 14: nothing; 15: no such bone
    groups["spine.001"].add([15], 1.0, "REPLACE")
    groups["uv_importance"].add([1], 1.0, "REPLACE")
    groups["thick"].add([2], 1.0, "REPLACE")
    o.modifiers.new("Solidify", "SOLIDIFY").vertex_group = "thick"
    o.modifiers.new("Armature", "ARMATURE").object = arm
    before = {v: weights(o, v) for v in range(1, 16)}

    # 1. influences
    over = results([o], default, "influences")
    check("influences: 1 vertex with up to 5 over the default 4", len(over) == 1 and "1 vertex" in over[0].message and "5" in over[0].message,
          over[0].message if over else "no result")
    check("influences: Unreal's 8 lets it through", not results([o], unreal, "influences"))
    check("influences: Unreal + mobile is back to 4", len(results([o], unreal_mobile, "influences")) == 1)
    over[0].fix()
    kept = weights(o, 0)
    check("influences Fix: keeps the 4 largest, summing to 1", set(kept) == {"B0", "B1", "B2", "B3"}
          and abs(sum(kept.values()) - 1) < 1e-6 and abs(kept["B0"] - 0.5 / 1.4) < 1e-5, str(kept))
    check("influences Fix: no other vertex changes", all(weights(o, v) == before[v] for v in range(1, 16)))
    check("influences: gone after the Fix", not results([o], default, "influences"))

    # 2. vertices with no bone weight. The FBX carries non-deforming bones' weights unless use_armature_deform_only
    deform_only = dict(default, export=dict(default["export"], use_armature_deform_only=True))
    bare = results([o], default, "no bone weight")
    check("no weight: the 2 vertices with no group or a misspelt bone (NoDeform's weight exports)",
          len(bare) == 1 and "2 vertices" in bare[0].message, bare[0].message if bare else "no result")
    only_deform = results([o], deform_only, "no bone weight")
    check("no weight, deform bones only: the NoDeform vertex too", len(only_deform) == 1 and "3 vertices" in only_deform[0].message,
          only_deform[0].message if only_deform else "no result")
    bpy.ops.object.select_all(action="DESELECT"); o.select_set(True); bpy.context.view_layer.objects.active = o
    only_deform[0].select()
    bpy.ops.object.mode_set(mode="OBJECT")
    selected = {v.index for v in o.data.vertices if v.select}
    check("no weight: Show selects just those", selected == {13, 14, 15}, str(sorted(selected)))
    check("no weight: no Fix", bare[0].fix is None)

    # 3. groups that deform nothing
    stray = results([o], default, "vertex group")
    msg = stray[0].message if stray else "no result"
    named = set(re.findall(r"'([^']+)' \(", msg))
    # B4 too: the influences Fix took its only weight
    check("groups: names the misspelt bone and the empty bone groups only", len(stray) == 1 and named == {"spine.001", "Bone2", "B4"}, msg)
    stray[0].fix()
    names = set(o.vertex_groups.keys())
    check("groups Fix: removes those, keeps the rest", names == {"B0", "B1", "B2", "B3", "NoDeform", "uv_importance", "thick"}, str(sorted(names)))

    # 4. what isn't skinned
    static = body("Static")
    no_object = body("NoObject"); no_object.modifiers.new("Armature", "ARMATURE")
    envelopes = body("Envelopes"); m = envelopes.modifiers.new("Armature", "ARMATURE"); m.object = arm; m.use_vertex_groups = False
    lod = body("Body_LOD1")
    found = skinning.check_skin_weights([static, no_object, envelopes, lod], default)
    check("not skinned: no results", not found, "; ".join(r.message for r in found))

    # 5. speed
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=400, v_segments=250, radius=1.0)
    me = bpy.data.meshes.new("Big"); bm.to_mesh(me); bm.free()
    big = bpy.data.objects.new("Big", me); scene.collection.objects.link(big)
    n = len(me.vertices)
    for name in ("B0", "B1", "B2"):
        big.vertex_groups.new(name=name).add(list(range(n)), 0.3, "REPLACE")
    big.modifiers.new("Armature", "ARMATURE").object = arm
    t = time.perf_counter(); found = skinning.check_skin_weights([big], default); dt = time.perf_counter() - t
    check(f"speed: {n:,} vertices with 3 weights each under 1 s", dt < 1.0 and not found, f"{dt:.2f} s, {len(found)} results")

    # 7. a non-deforming bone's weight is an influence in the FBX
    helper = body("Helper")
    for n in ("B0", "B1", "B2", "B3", "NoDeform"):
        helper.vertex_groups.new(name=n).add(list(range(16)), 0.2, "REPLACE")
    helper.modifiers.new("Armature", "ARMATURE").object = arm
    check("influences: a non-deforming bone counts when it exports, not with deform bones only",
          len(results([helper], default, "influences")) == 1 and not results([helper], deform_only, "influences"))

    # 8. a garment whose groups a Data Transfer fills above the Armature
    src = body("Source")
    for n in ("B0", "B1", "B2", "B3", "B4"):
        src.vertex_groups.new(name=n).add(list(range(16)), 0.2, "REPLACE")
    garment = body("Garment")
    for n in ("B0", "B1", "B2", "B3", "B4"):
        garment.vertex_groups.new(name=n)  # empty here: Data Transfer fills them
    dt = garment.modifiers.new("DataTransfer", "DATA_TRANSFER"); dt.object = src; dt.use_vert_data = True; dt.data_types_verts = {"VGROUP_WEIGHTS"}
    garment.modifiers.new("Armature", "ARMATURE").object = arm
    found = skinning.check_skin_weights([garment], default)
    over = [r for r in found if "influences" in r.message]
    check("Data Transfer: its weights are read, so no empty groups and no unweighted vertices",
          not any("no bone weight" in r.message or "vertex group" in r.message for r in found), "; ".join(r.message for r in found))
    check("Data Transfer: the 5 influences it gives are warned, with no Fix or Show on the garment's own weights",
          len(over) == 1 and over[0].fix is None and over[0].select is None and "modifiers above" in over[0].message,
          over[0].message if over else "no result")
    check("Data Transfer: the Armature is back on after reading", garment.modifiers["Armature"].show_viewport)

    # 9. Cloth and Soft Body name their groups in their settings
    skirt = body("Skirt")
    skirt.vertex_groups.new(name="B0").add(list(range(16)), 1.0, "REPLACE")
    skirt.vertex_groups.new(name="pin").add([0, 1], 1.0, "REPLACE")
    skirt.vertex_groups.new(name="goal").add([2], 1.0, "REPLACE")
    skirt.modifiers.new("Armature", "ARMATURE").object = arm
    skirt.modifiers.new("Cloth", "CLOTH").settings.vertex_group_mass = "pin"
    skirt.modifiers.new("SoftBody", "SOFT_BODY").settings.vertex_group_goal = "goal"
    check("Cloth pin and Soft Body goal groups are left alone", not results([skirt], default, "vertex group"),
          "; ".join(r.message for r in results([skirt], default, "vertex group")))

    # 6. guided mode
    check("step: in Mesh integrity", "check_skin_weights" in STEPS[1][2])
except Exception:
    say("EXCEPTION\n" + traceback.format_exc())
say("DONE")
out.close()

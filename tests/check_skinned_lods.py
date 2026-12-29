"""Phase 5: Generate LODs on a mesh an Armature deforms keeps the Armature, with the weights carried over."""
import sys, os, math, random, traceback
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
    from blender_asset_validator.operations import lod as lod_ops
    from blender_asset_validator.checks.geometry import check_lod_deform
    bav.register()
    scene = bpy.context.scene
    config = engine.load_config()
    config["lod"]["levels"] = [{"suffix": "_LOD1", "ratio": 0.5}, {"suffix": "_LOD2", "ratio": 0.25}]
    limit = config["skinning"]["max_influences"]

    def rig(name, bones):
        data = bpy.data.armatures.new(name); obj = bpy.data.objects.new(name, data); scene.collection.objects.link(obj)
        bpy.context.view_layer.objects.active = obj; bpy.ops.object.mode_set(mode="EDIT")
        made = []
        for bname, head, tail in bones:
            b = data.edit_bones.new(bname); b.head, b.tail = head, tail
            if made: b.parent, b.use_connect = made[-1], made[-1].tail == b.head
            made.append(b)
        bpy.ops.object.mode_set(mode="OBJECT")
        return obj

    def skinned(name, bm, armature):
        me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
        for p in me.polygons: p.use_smooth = True
        o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
        o.modifiers.new("Armature", "ARMATURE").object = armature
        return o

    def bone_weights(o, v):
        bones = {b.name for m in o.modifiers if m.type == "ARMATURE" for b in m.object.data.bones}
        return {o.vertex_groups[g.group].name: g.weight for g in v.groups if g.weight > 0 and o.vertex_groups[g.group].name in bones}

    # An arm along Z: Upper 0-1, Lower 1-2, blended around the elbow; generated with the elbow bent 80°
    arm_rig = rig("ArmRig", [("Upper", (0, 0, 0), (0, 0, 1)), ("Lower", (0, 0, 1), (0, 0, 2))])
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=0.2, radius2=0.2, depth=2)
    bmesh.ops.subdivide_edges(bm, edges=[e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) > 1], cuts=63)
    # 63 rings, 13 of them blended: with 31, LOD2's ~8 rings can't hold the elbow (1.5 % bent)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, 1))
    arm = skinned("Arm", bm, arm_rig)
    upper, lower = arm.vertex_groups.new(name="Upper"), arm.vertex_groups.new(name="Lower")
    for v in arm.data.vertices:
        w = min(1.0, max(0.0, (v.co.z - 0.8) / 0.4))
        if w < 1: upper.add([v.index], 1 - w, "REPLACE")
        if w > 0: lower.add([v.index], w, "REPLACE")
    elbow = arm_rig.pose.bones["Lower"]; elbow.rotation_mode = "XYZ"; elbow.rotation_euler = (math.radians(80), 0, 0)
    arm_mods = [(m.name, m.show_viewport) for m in arm.modifiers]

    # A strip whose columns each weigh on 4 of 8 bones, shifting by one per column; a Subdivision after the Armature
    strip_rig = rig("StripRig", [(f"S{i}", (i * 0.25 - 1, 0, 0), (i * 0.25 - 1, 0, 0.25)) for i in range(8)])
    bm = bmesh.new(); bmesh.ops.create_grid(bm, x_segments=31, y_segments=8, size=1.0)
    random.seed(1)
    for v in bm.verts: v.co.z = random.uniform(-0.05, 0.05)  # not flat: the planar dissolve would crush it
    strip = skinned("Strip", bm, strip_rig)
    groups = [strip.vertex_groups.new(name=f"S{i}") for i in range(8)]
    for v in strip.data.vertices:
        col = round((v.co.x + 1) / 2 * 31)
        for j, w in enumerate((0.4, 0.3, 0.2, 0.1)):
            groups[(col + j) % 8].add([v.index], w, "REPLACE")
    strip.modifiers.new("Subdivision", "SUBSURF").levels = 1
    strip.shape_key_add(name="Basis"); strip.shape_key_add(name="Bulge")
    strip_tris = sum(len(p.vertices) - 2 for p in strip.data.polygons)

    bpy.context.view_layer.update()
    log = lod_ops.generate_lods([arm, strip], config)
    say("\n".join(log))
    arm_lods, strip_lods = lod_ops.lods_of(arm), lod_ops.lods_of(strip)
    check("two LODs each", len(arm_lods) == 2 and len(strip_lods) == 2, str([o.name for o in arm_lods + strip_lods]))

    # 1. the arm's LODs follow the rig
    check("arm: each LOD deforms with an Armature of the same rig",
          all([(m.type, m.object) for m in lod.modifiers] == [("ARMATURE", arm_rig)] for lod in arm_lods))
    check("arm: every LOD vertex has a bone weight",
          all(bone_weights(lod, v) for lod in arm_lods for v in lod.data.vertices))
    bent, _ = lod_ops.lod_strays(arm, arm_lods)
    check(f"arm: bent 80°, the LODs stray under {config['lod']['max_deviation']} %", max(bent) < config["lod"]["max_deviation"], str(bent))
    check("arm: the elbow's loops kept, LOD1 bent under 0.25 % (0.32 without the joints protected)", bent[0] < 0.25, str(bent[0]))
    elbow.rotation_euler = (0, 0, 0); bpy.context.view_layer.update()
    straight, _ = lod_ops.lod_strays(arm, arm_lods)
    check(f"arm: straightened after, they follow it: under {config['lod']['max_deviation']} %", max(straight) < config["lod"]["max_deviation"], str(straight))
    elbow.rotation_euler = (math.radians(80), 0, 0); bpy.context.view_layer.update()

    # 2. influences cut to the limit, and said
    most = max(len(bone_weights(lod, v)) for lod in strip_lods for v in lod.data.vertices)
    check(f"strip: no LOD vertex over {limit} influences", most <= limit, f"up to {most}")
    check("strip: the log says the weights were cut", any(f"kept the {limit} largest bone weights" in line for line in log),
          str([line for line in log if "Strip" in line]))
    check("strip: the cut weights sum to 1", all(abs(sum(bone_weights(lod, v).values()) - 1) < 1e-4
                                                 for lod in strip_lods for v in lod.data.vertices))

    # 3. only the Armature stays; the Subdivision after it is baked in
    check("strip: LOD modifiers are only its Armature", all([m.type for m in lod.modifiers] == ["ARMATURE"] for lod in strip_lods))
    lod1_tris = sum(len(p.vertices) - 2 for p in strip_lods[0].data.polygons)
    check("strip: the Subdivision is baked into LOD1", lod1_tris > strip_tris, f"{lod1_tris:,} vs {strip_tris:,} unsubdivided")

    # 4. the source is left as it was
    check("arm: its modifiers are back on", [(m.name, m.show_viewport) for m in arm.modifiers] == arm_mods)
    check("arm: the rig keeps its pose", abs(elbow.rotation_euler.x - math.radians(80)) < 1e-6)

    # 5. check_lod_deform: nothing about the Armature, still the shape keys
    deform = check_lod_deform([arm, strip], config)
    check("lod_deform: no Armature warning", not any("Armature" in r.message for r in deform), str([r.message for r in deform]))
    check("lod_deform: still warns about the strip's shape keys", any("shape keys" in r.message and "Strip" in r.message for r in deform))
    check("log: no 'without it' for the Armature", not any("Armature" in line for line in log))

    # 6. an Armature deforming by envelopes, no weights: still no planar dissolve
    env = bpy.data.objects.new("EnvArm", arm.data.copy()); scene.collection.objects.link(env)
    env.vertex_groups.clear()
    mod = env.modifiers.new("Armature", "ARMATURE"); mod.object = arm_rig; mod.use_vertex_groups = False; mod.use_bone_envelopes = True
    bpy.context.view_layer.update()
    say("\n".join(lod_ops.generate_lods([env], config)))
    env_bent, _ = lod_ops.lod_strays(env, lod_ops.lods_of(env))
    check("envelopes: bent, LOD1 strays under 1 % (33 with the planar dissolve)", env_bent[0] < 1, str(env_bent))

    # 7. automatic weights blend most of a limb: only the real joints are protected
    auto = bpy.data.objects.new("AutoArm", arm.data.copy()); scene.collection.objects.link(auto)
    auto.vertex_groups.clear()
    bpy.ops.object.select_all(action="DESELECT"); auto.select_set(True); arm_rig.select_set(True)
    bpy.context.view_layer.objects.active = arm_rig
    bpy.ops.object.parent_set(type="ARMATURE_AUTO")
    lod_ops._write_protect_group(auto, {"Upper", "Lower"})
    group = auto.vertex_groups[lod_ops._PROTECT_GROUP].index
    share = sum(1 for v in auto.data.vertices for g in v.groups if g.group == group and g.weight < 0.5) / len(auto.data.vertices)
    blended = sum(1 for v in auto.data.vertices if len([g for g in v.groups if g.weight > 0 and g.group != group]) > 1) / len(auto.data.vertices)
    check("automatic weights: under a quarter protected, of the blended share", share < 0.25, f"{share:.0%} protected, {blended:.0%} blended")
except Exception:
    say("EXCEPTION\n" + traceback.format_exc())
say("DONE")
out.close()

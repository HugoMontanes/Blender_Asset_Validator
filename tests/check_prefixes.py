"""Phase 3: engine name prefixes (SM_/SK_, M_/MI_, T_ with a suffix for what the texture feeds) and the material budget."""
import sys, os, traceback, json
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
    from blender_asset_validator.checks.naming import check_naming
    from blender_asset_validator.checks.materials import check_materials
    bav.register()
    scene = bpy.context.scene

    def config_for(name):
        scene.asset_validator_engine = name
        return engine.load_config()

    def mk(name, *mats, faces=6):
        bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
        me = bpy.data.meshes.new(name + "Mesh"); bm.to_mesh(me); bm.free()
        for m in mats:
            me.materials.append(m)
        for i, p in enumerate(me.polygons):
            p.material_index = min(i, faces - 1) % max(len(mats), 1)
        o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
        return o

    def material(name, wire=None):
        mat = bpy.data.materials.new(name); mat.use_nodes = True
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        nodes.clear()
        bsdf = nodes.new("ShaderNodeBsdfPrincipled")
        links.new(bsdf.outputs[0], nodes.new("ShaderNodeOutputMaterial").inputs["Surface"])
        if wire:
            wire(nodes, links, bsdf)
        return mat

    def tex(nodes, name, path=None):
        img = bpy.data.images.new(name, 8, 8)
        if path:
            img.source, img.filepath = "FILE", path
        n = nodes.new("ShaderNodeTexImage"); n.image = img
        return n

    def about(results, *words):
        return [r.message for r in results if all(w in r.message for w in words)]

    def prefix_notes(results):
        return [r.message for r in results if "prefix" in r.message or "should end" in r.message]

    unreal = config_for("unreal")

    # 1: SM_, and everything named after the asset follows its Fix
    crate = mk("Crate", material("M_Crate"))
    ucx = mk("UCX_Crate_01"); lod = mk("Crate_LOD1", material("M_Crate2"))
    r = check_naming([crate], unreal)
    sm = [x for x in r if "SM_" in x.message]
    note = sm[0].fix() if sm and sm[0].fix else ""
    check("SM_: an unprefixed asset warns; Fix renames it and its collision and hand-made LOD follow",
          len(sm) == 1 and crate.name == "SM_Crate" and ucx.name == "UCX_SM_Crate_01" and lod.name == "SM_Crate_LOD1",
          f"{[x.message for x in r]} {note} {crate.name} {ucx.name} {lod.name}")
    pipe, pipe_lod = mk("Pipe"), mk("Pipe_LOD1")
    check("SM_: a LOD isn't judged (it carries its asset's name), its asset is",
          not prefix_notes(check_naming([pipe_lod], unreal)) and prefix_notes(check_naming([pipe], unreal)))

    messy = mk("crate box.001", material("M_Messy"))
    for o in scene.objects:
        o.select_set(o == messy)
    bpy.context.view_layer.objects.active = messy
    bpy.ops.asset_validator.validate(); bpy.ops.asset_validator.fix_all()
    check("Fix All on a name that breaks the pattern and lacks SM_: both Fixes hold, in whichever order they run",
          messy.name == "SM_Crate_box_001", messy.name)

    # 2: SK_ for a skinned asset, a wrong prefix swapped rather than stacked
    rig = bpy.data.objects.new("Rig", bpy.data.armatures.new("RigData")); scene.collection.objects.link(rig)
    hero = mk("Hero", material("M_Hero")); hero.modifiers.new("Armature", "ARMATURE").object = rig
    child = mk("Cape", material("M_Cape")); child.parent = rig; child.parent_type = "ARMATURE"  # parented with deform
    prop = mk("Sword", material("M_Sword")); prop.parent = rig  # carried, not deformed: a static mesh
    box = mk("SK_Box", material("M_Box"))
    r = {o.name: [x for x in check_naming([o], unreal) if "prefix" in x.message] for o in (hero, child, prop, box)}
    check("SK_: an Armature modifier or an armature parent with deform asks for SK_; a mesh only carried by it, SM_",
          all(len(r[n]) == 1 and "SK_" in r[n][0].message for n in ("Hero", "Cape")) and "SM_" in r["Sword"][0].message,
          str({k: [x.message for x in v] for k, v in r.items()}))
    r["SK_Box"][0].fix() if r["SK_Box"] and r["SK_Box"][0].fix else None
    check("SK_: a static SK_ asset is renamed SM_, not SM_SK_", box.name == "SM_Box", box.name)

    # 3: M_ on materials, shared material renamed once, MI_ accepted
    wood = material("Wood")
    a, b = mk("SM_A", wood, material("MI_Glass"), wood), mk("SM_B", wood)  # A holds Wood in two slots
    found = [x for o in (a, b) for x in check_materials([o], unreal) if "prefix" in x.message]
    notes = [x.fix() for x in found if x.fix]
    check("M_: a material without M_ or MI_ warns once per object; its Fix renames it once", len(found) == 2 and wood.name == "M_Wood"
          and not any("Glass" in x.message for x in found), f"{[x.message for x in found]} {notes} {wood.name}")

    # 4: T_ and the suffix for what the image feeds (the file's name, without a UDIM mark)
    def textures(n, l, bsdf):
        l.new(tex(n, "a", "//tex/Wood_D.png").outputs["Color"], bsdf.inputs["Base Color"])
        nm = n.new("ShaderNodeNormalMap"); l.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
        l.new(tex(n, "b", "//tex/T_Wood_D.png").outputs["Color"], nm.inputs["Color"])
        nm2 = n.new("ShaderNodeNormalMap")
        l.new(tex(n, "c", "//tex/T_Wood_N.png").outputs["Color"], nm2.inputs["Color"]); l.new(nm2.outputs["Normal"], bsdf.inputs["Coat Normal"])
        sep = n.new("ShaderNodeSeparateColor")
        l.new(tex(n, "d", "//tex/T_Wood_ORM.png").outputs["Color"], sep.inputs["Color"]); l.new(sep.outputs[1], bsdf.inputs["Roughness"])
        l.new(tex(n, "T_Glow_E").outputs["Color"], bsdf.inputs["Emission Color"])
        l.new(tex(n, "e", "//tex/T_Tile_BC.<UDIM>.png").outputs["Color"], bsdf.inputs["Specular Tint"])
        mixed = tex(n, "f", "//tex/T_Mixed.png")
        l.new(mixed.outputs["Color"], bsdf.inputs["Sheen Tint"]); l.new(mixed.outputs["Color"], bsdf.inputs["Metallic"])
    textured = mk("SM_Textured", material("M_Textured", textures))
    r = prefix_notes(check_materials([textured], unreal))
    expect = {"Wood_D": "prefix", "T_Wood_D": "_N"}
    got = {k: [m for m in r if f"'{k}'" in m] for k in ("Wood_D", "T_Wood_D", "T_Wood_N", "T_Wood_ORM", "T_Glow_E", "T_Tile_BC", "T_Mixed")}
    check("T_: a texture without T_ warns of the prefix only; a normal map named _D is told to end in _N",
          all(len(got[k]) == 1 and w in got[k][0] for k, w in expect.items()), str(got))
    check("T_: right suffixes (_N normal, _ORM data, _E and _BC colour, UDIM mark left out) and an image feeding two kinds don't warn",
          not any(got[k] for k in got if k not in expect) and len(r) == len(expect), str(r))
    named = [x for x in check_materials([textured], unreal) if "texture" in x.message and ("prefix" in x.message or "should end" in x.message)]
    check("T_: texture names have no Fix (the name is the file's)", len(named) == 2 and all(x.fix is None for x in named))

    # 5: profiles without prefixes stay quiet
    plain = mk("Plain", material("Oak", textures))
    quiet = {e: prefix_notes(check_naming([plain], config_for(e)) + check_materials([plain], config_for(e))) for e in ("unity", "godot", "NONE")}
    check("prefixes: Unity, Godot and the default profile ask for none", not any(quiet.values()), str(quiet))

    # 6: material budget
    unreal = config_for("unreal")
    five = [material(f"M_Part{i}") for i in range(5)]
    over = mk("SM_Over", *five, faces=5)
    fits = mk("SM_Fits", *five[:4], five[0], material("M_Unused"), faces=5)
    for p in fits.data.polygons:
        p.material_index = min(p.index, 4)
    budget = {o.name: about(check_materials([o], unreal), "materials (") for o in (over, fits)}
    check("budget: 5 distinct materials over max_materials 4 warn; a repeated material and an unused slot don't count",
          len(budget["SM_Over"]) == 1 and "5 materials" in budget["SM_Over"][0] and not budget["SM_Fits"], str(budget))
    limits = {p: json.load(open(os.path.join(REPO, "blender_asset_validator", "config", *p.split("/")))).get("materials", {}).get("max_materials")
              for p in ("default.json", "presets/mobile.json", "presets/cinematic.json")}
    check("budget: 4 default, 2 mobile, 8 cinematic", limits == {"default.json": 4, "presets/mobile.json": 2, "presets/cinematic.json": 8}, str(limits))
except Exception:
    say("EXCEPTION\n" + traceback.format_exc())
say("DONE")
out.close()

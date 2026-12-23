"""Phase 3: texture checks in check_materials (power of 2, max size per profile, colour space)."""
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
    from blender_asset_validator.checks.materials import check_materials
    bav.register()
    CONFIG_DIR = os.path.join(REPO, "blender_asset_validator", "config")
    cfg = json.load(open(os.path.join(CONFIG_DIR, "default.json")))
    cfg["materials"]["max_texture_size"] = 512

    def image(name, w, h, data=False):
        img = bpy.data.images.new(name, w, h)
        img.colorspace_settings.name = "Non-Color" if data else "sRGB"
        return img

    def material(name, wire):
        """wire(nodes, links, bsdf) builds the graph around a Principled BSDF."""
        mat = bpy.data.materials.new(name)
        mat.use_nodes = True
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        nodes.clear()
        bsdf = nodes.new("ShaderNodeBsdfPrincipled")
        links.new(bsdf.outputs[0], nodes.new("ShaderNodeOutputMaterial").inputs["Surface"])
        wire(nodes, links, bsdf)
        return mat

    def tex(nodes, img):
        n = nodes.new("ShaderNodeTexImage"); n.image = img
        return n

    def obj_with(name, *mats):
        bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
        me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
        for m in mats:
            me.materials.append(m)
        for i, p in enumerate(me.polygons):
            p.material_index = i % len(mats)
        o = bpy.data.objects.new(name, me); bpy.context.scene.collection.objects.link(o)
        return o

    def texture_results(o, config=cfg):
        return [r for r in check_materials([o], config) if "no file on disk" not in r.message]

    def about(results, img):
        return [r for r in results if f"'{img}'" in r.message]

    # 1-2: sizes
    sizes = {"Npot": (300, 256), "Rect": (512, 256), "Big": (1024, 512), "Edge": (512, 512)}
    imgs = {k: image(k, *wh) for k, wh in sizes.items()}
    size_mat = material("SizeMat", lambda n, l, b: [l.new(tex(n, img).outputs["Color"], b.inputs["Base Color"]) for img in imgs.values()])
    r = texture_results(obj_with("Sizes", size_mat))
    check("textures: a side that isn't a power of 2 warns with its name and size",
          len(about(r, "Npot")) == 1 and "300×256" in about(r, "Npot")[0].message and "power of 2" in about(r, "Npot")[0].message, str([x.message for x in r]))
    check("textures: a power-of-2 rectangle inside the limit doesn't warn", not about(r, "Rect"), str([x.message for x in about(r, "Rect")]))
    check("textures: a side over materials.max_texture_size warns, one equal to it doesn't",
          len(about(r, "Big")) == 1 and "512" in about(r, "Big")[0].message and not about(r, "Edge"), str([x.message for x in r]))
    profiles = {p: json.load(open(os.path.join(CONFIG_DIR, *p.split("/")))).get("materials", {}).get("max_texture_size")
                for p in ("default.json", "presets/mobile.json", "presets/cinematic.json")}
    check("textures: profile limits are 4096 default, 2048 mobile, 8192 cinematic",
          profiles == {"default.json": 4096, "presets/mobile.json": 2048, "presets/cinematic.json": 8192}, str(profiles))

    # 3-5: colour space
    def normal_wire(n, l, b):
        nm = n.new("ShaderNodeNormalMap")
        l.new(tex(n, image("NormalSrgb", 64, 64)).outputs["Color"], nm.inputs["Color"]); l.new(nm.outputs["Normal"], b.inputs["Normal"])
    def orm_wire(n, l, b):
        sep = n.new("ShaderNodeSeparateColor")
        l.new(tex(n, image("OrmSrgb", 64, 64)).outputs["Color"], sep.inputs["Color"]); l.new(sep.outputs[1], b.inputs["Roughness"])
        math = n.new("ShaderNodeMath")
        l.new(tex(n, image("MaskSrgb", 64, 64)).outputs["Color"], math.inputs[0]); l.new(math.outputs[0], b.inputs["Metallic"])
    def albedo_wire(n, l, b):
        l.new(tex(n, image("AlbedoData", 64, 64, data=True)).outputs["Color"], b.inputs["Base Color"])
        l.new(tex(n, image("EmitData", 64, 64, data=True)).outputs["Color"], b.inputs["Emission Color"])
        l.new(tex(n, image("AlphaData", 64, 64, data=True)).outputs["Alpha"], b.inputs["Alpha"])
    def ambiguous_wire(n, l, b):
        both = tex(n, image("BothSrgb", 64, 64))
        l.new(both.outputs["Color"], b.inputs["Base Color"]); l.new(both.outputs["Color"], b.inputs["Roughness"])
        group = n.new("ShaderNodeGroup"); group.node_tree = bpy.data.node_groups.new("G", "ShaderNodeTree")
        group.node_tree.interface.new_socket("In", in_out="INPUT", socket_type="NodeSocketColor")
        grouped = tex(n, image("GroupSrgb", 64, 64))
        l.new(grouped.outputs["Color"], group.inputs[0]); l.new(grouped.outputs["Color"], b.inputs["Metallic"])
        fine = n.new("ShaderNodeNormalMap")
        l.new(tex(n, image("NormalFine", 64, 64, data=True)).outputs["Color"], fine.inputs["Color"]); l.new(fine.outputs["Normal"], b.inputs["Normal"])
    space = obj_with("Spaces", material("NormalMat", normal_wire), material("OrmMat", orm_wire),
                     material("AlbedoMat", albedo_wire), material("AmbMat", ambiguous_wire))
    r = texture_results(space)
    data_srgb = {k: about(r, k) for k in ("NormalSrgb", "OrmSrgb", "MaskSrgb")}
    check("textures: sRGB into a Normal Map, through Separate Color or into Math warns as data, with a Fix",
          all(len(v) == 1 and "Non-Color" in v[0].message and v[0].fix for v in data_srgb.values()), str({k: [x.message for x in v] for k, v in data_srgb.items()}))
    colour_data = {k: about(r, k) for k in ("AlbedoData", "EmitData")}
    check("textures: Non-Color into Base Color or Emission Color warns, with a Fix",
          all(len(v) == 1 and "sRGB" in v[0].message and v[0].fix for v in colour_data.values()), str({k: [x.message for x in v] for k, v in colour_data.items()}))
    quiet = {k: [x.message for x in about(r, k)] for k in ("AlphaData", "BothSrgb", "GroupSrgb", "NormalFine")}
    check("textures: Alpha output, both kinds of input, a node group and a correct Normal Map don't warn",
          not any(quiet.values()), str(quiet))
    notes = [x.fix() for x in r if x.fix]
    after = texture_results(space)
    check("textures: the Fixes set the colour spaces and the warnings go",
          not after and bpy.data.images["NormalSrgb"].colorspace_settings.name == "Non-Color"
          and bpy.data.images["AlbedoData"].colorspace_settings.name == "sRGB" and all(notes), f"{notes} {[x.message for x in after]}")

    # 6: once per object
    shared = image("Shared", 100, 64)
    twice = obj_with("Twice", *[material(f"Twice{i}", lambda n, l, b: [l.new(tex(n, shared).outputs["Color"], b.inputs["Base Color"]) for _ in range(2)])
                               for i in range(2)])
    r = about(texture_results(twice), "Shared")
    check("textures: an image used by two slots and two nodes warns once per object", len(r) == 1, str([x.message for x in r]))
    off = dict(cfg, materials=dict(cfg["materials"], check_textures=False))
    check("textures: materials.check_textures off turns the texture checks off", not about(texture_results(twice, off), "Shared"))
except Exception:
    say("EXCEPTION\n" + traceback.format_exc())
say("DONE")
out.close()

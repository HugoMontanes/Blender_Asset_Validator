import sys, os, traceback, json, math, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
OUT_DIR = os.path.join(HERE, "_out")
os.makedirs(OUT_DIR, exist_ok=True)
OUT = os.path.join(OUT_DIR, os.path.splitext(os.path.basename(__file__))[0] + ".txt")
sys.path.insert(0, REPO)

WORK = os.path.join(OUT_DIR, "work")
os.makedirs(WORK, exist_ok=True)

log = open(OUT, "w", encoding="utf-8")


def say(msg):
    log.write(msg + "\n"); log.flush()


def check(name, cond, extra=""):
    say(f"{'PASS' if cond else 'FAIL'}  {name}  {extra}")


import bpy, bmesh

try:
    import blender_asset_validator as bav
    from blender_asset_validator.core import engine, state
    from blender_asset_validator.operators import export as export_mod, lod as lod_mod
    from blender_asset_validator.operations import decimate, lod as lod_ops
    from blender_asset_validator.checks import geometry
    bav.register()
    say("register OK, Blender " + bpy.app.version_string)
except Exception:
    say("IMPORT/REGISTER FAILED\n" + traceback.format_exc()); raise SystemExit

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.app.handlers.load_post.clear() if False else None
bav.unregister(); bav.register()  # re-register after factory reset


class _Safe:
    def __init__(self, op): self.op = op
    def __call__(self, *a, **k):
        try: return self.op(*a, **k)
        except RuntimeError as e:
            say("   (op error: %s)" % str(e).strip().splitlines()[-1][:160]); return {"CANCELLED"}
    def poll(self, *a): return self.op.poll(*a)
class _AV:
    def __getattr__(self, n): return _Safe(getattr(bpy.ops.asset_validator, n))
AV = _AV()

def results():
    return state.get_results()


def msgs(check_name=None):
    return [(r.check_name, r.severity.value, r.message) for r in (results() or []) if check_name in (None, r.check_name)]


def make_mesh(name, bm_fill, mat=True, uv=True, apply_scale=True):
    mesh = bpy.data.meshes.new(name)
    bm = bmesh.new(); bm_fill(bm)
    if uv:
        bm.loops.layers.uv.new("UVMap")
    bm.to_mesh(mesh); bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    if mat:
        m = bpy.data.materials.new(name + "Mat"); m.use_nodes = True
        obj.data.materials.append(m)
    return obj


def cube(bm): bmesh.ops.create_cube(bm, size=1.0)


def unwrap_cube_uv(obj):
    bm = bmesh.new(); bm.from_mesh(obj.data)
    uvl = bm.loops.layers.uv.active
    # give every face its own non-overlapping cell; 0.22 of 2048 px on a 1 m face is 450 px/m, inside the 512 ±20% default
    for i, f in enumerate(bm.faces):
        ox, oy = (i % 4) * 0.25, (i // 4) * 0.25
        for j, l in enumerate(f.loops):
            l[uvl].uv = (ox + [0, .22, .22, 0][j % 4], oy + [0, 0, .22, .22][j % 4])
    bm.to_mesh(obj.data); bm.free()


def select(*objs):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs: o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]


# ---------- 1. clean asset passes ----------
good = make_mesh("GoodCube", cube); unwrap_cube_uv(good)
select(good)
r = AV.validate()
check("validate operator runs", r == {"FINISHED"}, str(r))
errs = [m for m in msgs() if m[1] == "ERROR"]
check("clean cube has no errors", not errs, str(msgs()))

# ---------- 2. bad assets ----------
bad_name = make_mesh("bad_name", cube); unwrap_cube_uv(bad_name)
no_uv = make_mesh("NoUv", cube, uv=False)
no_mat = make_mesh("NoMat", cube, mat=False); unwrap_cube_uv(no_mat)
scaled = make_mesh("Scaled", cube); unwrap_cube_uv(scaled); scaled.scale = (2, 2, 2); scaled.location = (3, 0, 0)

def ngon(bm):
    vs = [bm.verts.new((math.cos(a * 2 * math.pi / 6), math.sin(a * 2 * math.pi / 6), 0)) for a in range(6)]
    bm.faces.new(vs)
ng = make_mesh("Ngon", ngon)

def overlap_uv_fill(bm):
    bmesh.ops.create_grid(bm, x_segments=2, y_segments=2, size=1)
overlap = make_mesh("Overlap", overlap_uv_fill)
bm = bmesh.new(); bm.from_mesh(overlap.data); uvl = bm.loops.layers.uv.active
for f in bm.faces:
    for l in f.loops: l[uvl].uv = (0.0 + 0.01 * (l.vert.co.x > 0), 0.0 + 0.01 * (l.vert.co.y > 0))  # all faces stacked
bm.to_mesh(overlap.data); bm.free()

# adjacent-quads grid with a proper layout: must NOT flag overlap
adj = make_mesh("Adjacent", overlap_uv_fill)
bm = bmesh.new(); bm.from_mesh(adj.data); uvl = bm.loops.layers.uv.active
for f in bm.faces:
    for l in f.loops: l[uvl].uv = ((l.vert.co.x + 1) / 2, (l.vert.co.y + 1) / 2)
bm.to_mesh(adj.data); bm.free()

def degen(bm):
    bmesh.ops.create_cube(bm, size=1.0)
    v = [bm.verts.new((5, 0, 0)), bm.verts.new((6, 0, 0)), bm.verts.new((7, 0, 0))]
    bm.faces.new(v)  # collinear => zero area
degen_obj = make_mesh("Degen", degen); unwrap_cube_uv(degen_obj)

def ico(bm): bmesh.ops.create_icosphere(bm, subdivisions=7, radius=1.0)  # ~164k tris
heavy = make_mesh("Heavy", ico)
bm = bmesh.new(); bm.from_mesh(heavy.data)
# trivial per-face unique UV to avoid UV noise; skip, just copy UV from planar projection
uvl = bm.loops.layers.uv.active
for f in bm.faces:
    for l in f.loops: l[uvl].uv = ((l.vert.co.x + 1) / 2, (l.vert.co.y + 1) / 2)
bm.to_mesh(heavy.data); bm.free()

# textures
img_missing = bpy.data.images.new("tmp", 4, 4); img_missing.source = "FILE"; img_missing.filepath = os.path.join(WORK, "does_not_exist.png")
tex_obj = make_mesh("TexMissing", cube); unwrap_cube_uv(tex_obj)
mt = tex_obj.data.materials[0]; n = mt.node_tree.nodes.new("ShaderNodeTexImage"); n.image = img_missing
_t = bpy.data.images.new("t1001", 4, 4); _t.filepath_raw = os.path.join(WORK, "tex.1001.png"); _t.file_format = "PNG"; _t.save()
udim = bpy.data.images.load(os.path.join(WORK, "tex.1001.png")); udim.name = "udim"; udim.source = "TILED"; udim.filepath = os.path.join(WORK, "tex.<UDIM>.png")
udim_obj = make_mesh("TexUdim", cube); unwrap_cube_uv(udim_obj)
n2 = udim_obj.data.materials[0].node_tree.nodes.new("ShaderNodeTexImage"); n2.image = udim
generated = bpy.data.images.new("gen", 4, 4)  # source GENERATED, no file
gen_obj = make_mesh("TexGen", cube); unwrap_cube_uv(gen_obj)
n3 = gen_obj.data.materials[0].node_tree.nodes.new("ShaderNodeTexImage"); n3.image = generated

all_objs = [good, bad_name, no_uv, no_mat, scaled, ng, overlap, adj, degen_obj, heavy, tex_obj, udim_obj, gen_obj]
select(*all_objs)
AV.validate()
M = msgs()
for m in M: say("   " + " | ".join(m))

def has(check_name, obj, sev=None):
    return any(c == check_name and f"'{obj}'" in t and (sev is None or s == sev) for c, s, t in M)

check("naming flags bad_name", has("naming", "bad_name", "ERROR"))
check("no UV flagged", has("uvs", "NoUv", "ERROR"))
check("no material flagged", has("materials", "NoMat", "ERROR"))
check("ngon flagged", has("ngons", "Ngon"))
check("UV overlap flagged on stacked UVs", has("uvs", "Overlap", "WARNING"))
check("UV overlap NOT flagged on adjacent quads", not has("uvs", "Adjacent"))
check("degenerate face flagged", has("geometry_cleanup", "Degen", "ERROR"))
check("polycount flagged on heavy", has("polycount", "Heavy", "ERROR"))
check("missing texture file flagged", any("does_not_exist" in t for _, _, t in M))
check("UDIM image not reported missing", not any("udim" in t.lower() and "missing" in t for _, _, t in M))
check("generated image reported as no file on disk (expected)", any("gen" in t and "no file on disk" in t for _, _, t in M))
check("good cube still clean in mixed run", not any("'GoodCube'" in t for _, s, t in M if s != "INFO"))

# import names get a Fix that brings them to the pattern, and renames what points at them (stress: 939 on a robot)
from blender_asset_validator.checks import naming
cfg_names = dict(engine.load_config(), roles={"collision": r"^UCX_(?P<owner>.+?)(_\d+)?$"})
imported = make_mesh("body_panel.001", cube); imported.data.name = "mesh part-3"
ucx = make_mesh("UCX_body_panel.001_01", cube); high = make_mesh("body_panel.001_high", cube)
taken = make_mesh("Body_panel_001", cube)  # the sanitised name is taken: the Fix picks the next free one
odd = make_mesh("ñandú", cube)  # nothing to sanitise into the pattern: no Fix offered
res = {(r.object_name, r.severity.value): r for r in naming.check_naming([imported, odd], cfg_names)}
check("naming: an import name has a Fix", res[("body_panel.001", "ERROR")].fix is not None)
check("naming: a name it can't sanitise has no Fix", res[("ñandú", "ERROR")].fix is None and odd.name in {o.name for o in bpy.data.objects})
res[("body_panel.001", "ERROR")].fix()
check("naming Fix: object renamed to the pattern, the free name", imported.name == "Body_panel_001_2", imported.name)
check("naming Fix: its collision and high follow", (ucx.name, high.name) == ("UCX_Body_panel_001_2_01", "Body_panel_001_2_high"), f"{ucx.name}, {high.name}")
fresh = make_mesh("fresh part", cube); fresh.data.name = "fresh part.002"
fresh_res = naming.check_naming([fresh], cfg_names)
for r in fresh_res: r.fix()  # what Fix All does: the object's Fix, then its mesh data's in the same pass
check("naming Fix All: object and mesh data renamed in one pass", (fresh.name, fresh.data.name) == ("Fresh_part",) * 2
      and len(fresh_res) == 2, f"{fresh.name}, {fresh.data.name}")
bpy.data.objects.remove(fresh)
data_res = [r for r in naming.check_naming([imported], cfg_names)]
check("naming: the mesh data warning has a Fix", len(data_res) == 1 and data_res[0].severity.value == "WARNING" and data_res[0].fix is not None,
      str([(r.severity.value, r.message) for r in data_res]))
data_res[0].fix()
check("naming Fix: the mesh data takes the object's name", imported.data.name == imported.name and not naming.check_naming([imported], cfg_names), imported.data.name)
for o in (imported, ucx, high, taken, odd): bpy.data.objects.remove(o)

# ngons are counted on what exports: an unapplied Boolean makes them, a Triangulate removes them
cutter = make_mesh("NgonCutter", lambda bm: bmesh.ops.create_cone(bm, cap_ends=True, segments=32, radius1=0.2, radius2=0.2, depth=2))
boxed = make_mesh("BoolBox", cube)
boxed.modifiers.new("Boolean", "BOOLEAN").object = cutter
tri_ng = make_mesh("TriNgon", ngon); tri_ng.modifiers.new("Triangulate", "TRIANGULATE")
from blender_asset_validator.operations import hard_surface
crate = make_mesh("BevelCrate", lambda bm: (cube(bm), bmesh.ops.inset_individual(bm, faces=bm.faces[:], thickness=0.08, depth=-0.03)))
hard_surface.prep_mesh(crate, engine.load_config(), math.radians(30), bevel=True); hard_surface.add_modifiers(crate, 2)
boxed.modifiers.new("Bevel", "BEVEL")  # a Bevel next to the Boolean must not hide the Boolean's ngons
ngon_res = {r.object_name for r in geometry.check_ngons([boxed, tri_ng, crate], {})}
check("ngons: unapplied Boolean's 32-gons flagged, Bevel alongside", "BoolBox" in ngon_res, str(ngon_res))
check("ngons: ngon under a Triangulate not flagged", "TriNgon" not in ngon_res, str(ngon_res))
check("ngons: Prep + Bevel's own planar ngons not flagged", "BevelCrate" not in ngon_res, str(ngon_res))
check("ngons: the Bevel is back on", all(m.show_viewport for m in crate.modifiers), str([m.show_viewport for m in crate.modifiers]))
for o in (cutter, boxed, tri_ng, crate): bpy.data.objects.remove(o)

# The mesh checks also run on what exports: a modifier's damage is reported, what obj.data already shows isn't again
from blender_asset_validator.core import roles
from blender_asset_validator.core.result import Severity
cfg = engine.load_config()
mod_res = lambda o: [r for r in engine.run_validation(cfg, [o]) if r.check_name == "modifiers"]
shell = make_mesh("ZeroShell", lambda bm: bmesh.ops.create_grid(bm, x_segments=3, y_segments=3, size=1.0)); unwrap_cube_uv(shell)
shell.modifiers.new("Solidify", "SOLIDIFY").thickness = 0.0
r = mod_res(shell)
check("modifiers: a Solidify of thickness 0 exports degenerate faces, named with the modifier, no Fix",
      any("degenerate" in x.message and "Solidify" in x.message and x.severity == Severity.ERROR and x.fix is None for x in r),
      str([(x.severity.value, x.message) for x in r]))
def cube_and_sliver(bm):
    cube(bm)
    bm.faces.new([bm.verts.new((x, 2, 0)) for x in (0, 1, 2, 3)])  # collinear: a degenerate face
row = make_mesh("ArrayRow", cube_and_sliver); unwrap_cube_uv(row)
row.modifiers.new("Array", "ARRAY").count = 3  # 3 times the sliver obj.data already reports: nothing new
check("modifiers: an Array repeating what obj.data shows adds nothing",
      any("degenerate" in m for _, _, m in [(r.check_name, 0, r.message) for r in engine.run_validation(cfg, [row])])
      and not mod_res(row), str([x.message for x in mod_res(row)]))
def grid_and_sliver(bm):
    bmesh.ops.create_grid(bm, x_segments=3, y_segments=3, size=1.0)
    bm.faces.new([bm.verts.new((x, 3, 0)) for x in (0, 1, 2, 3)])
thin = make_mesh("SliverShell", grid_and_sliver); unwrap_cube_uv(thin)
thin.modifiers.new("Solidify", "SOLIDIFY").thickness = 0.0  # obj.data has 1 degenerate face, the export many more
check("modifiers: a kind obj.data already has still counts when the modifier adds more",
      any("degenerate" in x.message for x in mod_res(thin)), str([x.message for x in mod_res(thin)]))
from blender_asset_validator.core import registry
key = next(k for k, c in registry._CHECKS.items() if c.__name__ == "check_degenerate_faces")
real, calls = registry._CHECKS[key], []
def counted(objects, config):
    calls.append(1)
    return real(objects, config)
counted.__name__, counted.roles, counted.whole_set = real.__name__, real.roles, real.whole_set
before = [x.message for x in mod_res(thin)]
calls.clear()
registry._CHECKS[key] = counted
try:
    after = [x.message for x in mod_res(thin)]
finally:  # a raise here must not leave the later cases counting
    registry._CHECKS[key] = real
check("modifiers: obj.data's checks run once a validation (a 5M-tri mesh spent 130 s redoing them), the export once more",
      len(calls) == 2 and after == before and not registry.found, f"{len(calls)} calls, {after} vs {before}")
linked = make_mesh("ObjectMaterial", cube, mat=False); unwrap_cube_uv(linked)
linked.data.materials.append(None)
linked.material_slots[0].link, linked.material_slots[0].material = "OBJECT", bpy.data.materials.new("OnObject")
linked.modifiers.new("Mirror", "MIRROR")
check("modifiers: a material linked to the object is no empty slot", not [x for x in mod_res(linked) if "slot" in x.message],
      str([x.message for x in mod_res(linked)]))
from blender_asset_validator.operators.export import _build_export_kwargs
check("export: FBX writes the viewport modifiers, what the checks evaluate", _build_export_kwargs({})["use_mesh_modifiers_render"] is False)
for o in (thin, linked): bpy.data.objects.remove(o)
crate = make_mesh("PrepCrate", lambda bm: (cube(bm), bmesh.ops.inset_individual(bm, faces=bm.faces[:], thickness=0.08, depth=-0.03)))
hard_surface.prep_mesh(crate, cfg, math.radians(30), bevel=True); hard_surface.add_modifiers(crate, 2)
check("modifiers: Prep's own Bevel + Weighted Normal output isn't judged", not mod_res(crate), str([x.message for x in mod_res(crate)]))
check("modifiers: the Bevel is back on", all(m.show_viewport for m in crate.modifiers))
check("modifiers: the temporary mesh is gone", not [m for m in bpy.data.meshes if m.users == 0 and m.name.startswith("ZeroShell")],
      str([m.name for m in bpy.data.meshes if m.users == 0]))
rig = bpy.data.objects.new("FlipRig", bpy.data.armatures.new("FlipRig")); bpy.context.scene.collection.objects.link(rig)
bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode="EDIT")
bone = rig.data.edit_bones.new("Bone"); bone.head, bone.tail = (0, 0, 0), (0, 0, 1)
bpy.ops.object.mode_set(mode="OBJECT")
rig.pose.bones["Bone"].scale = (-1, 1, 1)  # the pose turns the mesh inside out; the export is the rest mesh
skinned = make_mesh("SkinnedBox", cube); unwrap_cube_uv(skinned)
skinned.vertex_groups.new(name="Bone").add(list(range(len(skinned.data.vertices))), 1.0, "REPLACE")
skinned.modifiers.new("Armature", "ARMATURE").object = rig
check("modifiers: an Armature's pose isn't judged", not mod_res(skinned), str([x.message for x in mod_res(skinned)]))
for o in (skinned, rig): bpy.data.objects.remove(o)
knife = make_mesh("KnifeCutter", lambda bm: bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=0.2, radius2=0.2, depth=2))
knife.display_type = "WIRE"
cut = make_mesh("CutBox", cube); unwrap_cube_uv(cut)
cut.modifiers.new("Boolean", "BOOLEAN").object = knife
check("cutter: a hidden Boolean operand is a cutter, the cut mesh an asset",
      roles.role(knife, cfg) == "cutter" and roles.role(cut, cfg) == "asset", f"{roles.role(knife, cfg)} {roles.role(cut, cfg)}")
check("cutter: not validated", not [r for r in engine.run_validation(cfg, [knife, cut]) if r.object_name == "KnifeCutter"])
gang = bpy.data.collections.new("Cutters"); gang.objects.link(knife)
cut.modifiers["Boolean"].operand_type, cut.modifiers["Boolean"].collection = "COLLECTION", gang
check("cutter: in a Boolean's collection operand too", roles.role(knife, cfg) == "cutter", roles.role(knife, cfg))
cut.modifiers["Boolean"].show_viewport = False
check("cutter: a switched-off Boolean cuts nothing, its operand is an asset", roles.role(knife, cfg) == "asset", roles.role(knife, cfg))
for o in (shell, row, crate, knife, cut): bpy.data.objects.remove(o)

# Small stress gaps: what exported broken or got dropped without a word
found = lambda objs, name, c=cfg: [r for r in engine.run_validation(c, objs) if r.check_name == name]
nanv = make_mesh("NaNVertex", cube); unwrap_cube_uv(nanv); nanv.data.vertices[0].co.x = float("nan")  # inf: the API clamps it to FLT_MAX
r = found([nanv], "mesh_data")
check("NaN: the invalid mesh data error names the NaN vertices", len(r) == 1 and "1 vertex(es) with NaN" in r[0].message, str([x.message for x in r]))
r[0].fix()
check("NaN: its Fix leaves every coordinate finite", all(map(math.isfinite, nanv.data.vertices[0].co)), str(tuple(nanv.data.vertices[0].co)))
nant = make_mesh("NaNMove", cube); unwrap_cube_uv(nant); nant.location.x = float("nan")
check("NaN: a NaN location is reported", any("location" in x.message for x in found([nant], "transforms")))
nant.scale.x = float("nan")  # its dimensions turn NaN: the size check leaves it to the transforms one
flat = make_mesh("UVAllZero", cube); flat.data.uv_layers[0].data.foreach_set("uv", [0.0] * 2 * len(flat.data.loops))
check("UV with no area: every UV on one point is reported", any("one point" in x.message for x in found([flat], "uvs")),
      str([x.message for x in found([flat], "uvs")]))
swatch = make_mesh("UVSwatches", cube)
for i, d in enumerate(swatch.data.uv_layers[0].data):
    d.uv = (0.1 + 0.2 * (i // 4 % 4), 0.1)  # palette: each face on its own point
check("UV with no area: a palette of points isn't", not [x for x in found([swatch], "uvs") if "one point" in x.message])
slots = make_mesh("SpareSlots", cube); unwrap_cube_uv(slots)
for n in ("Used", "Spare"):
    slots.data.materials.append(bpy.data.materials.new(n))
slots.data.polygons[0].material_index = 5  # past the last slot: Blender draws it with the last one
r = [x for x in found([slots], "materials") if "no face" in x.message]
check("unused slots: the slot no face uses is named, the clamped last one isn't", len(r) == 1 and "'Used'" in r[0].message
      and "'Spare'" not in r[0].message and r[0].severity == Severity.WARNING, str([x.message for x in found([slots], "materials")]))
rimmed = make_mesh("RimPanel", lambda bm: bmesh.ops.create_grid(bm, x_segments=2, y_segments=2, size=1.0)); unwrap_cube_uv(rimmed)
rimmed.data.materials.append(bpy.data.materials.new("Rim"))
rim = rimmed.modifiers.new("Solidify", "SOLIDIFY"); rim.thickness, rim.material_offset_rim = 0.1, 1
check("unused slots: a slot only a Solidify's rim uses is used", not [x for x in engine.run_validation(cfg, [rimmed]) if "no face" in x.message],
      str([x.message for x in engine.run_validation(cfg, [rimmed]) if "no face" in x.message]))
bpy.data.objects.remove(rimmed)
points = bpy.data.meshes.new("Points"); points.from_pydata([(0, 0, 0), (1, 1, 1)], [], [])
dots = bpy.data.objects.new("Dots", points); bpy.context.scene.collection.objects.link(dots)
dots.data.materials.append(bpy.data.materials.new("DotMat"))
check("unused slots: a mesh with no faces isn't judged", not [x for x in found([dots], "materials") if "no face" in x.message])
screw = make_mesh("Screw", lambda bm: bmesh.ops.create_cube(bm, size=0.006)); unwrap_cube_uv(screw)
square = lambda s: (lambda bm: bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=s / 2))
km, past = make_mesh("Km", square(1000)), make_mesh("PastKm", square(1001))
km.data.vertices[0].co.x -= 0.0001  # what float32 gives a 1 km terrain: 1000.0001 m
sizes = {r.object_name for r in found([screw, km, past, nant, dots], "size")}
check("size: 6 mm and 1,001 m warned; 1 km, a NaN scale and a 1 m point cloud not", sizes == {"Screw", "PastKm"}, str(sizes))
check("size: the project's limits win", not found([screw], "size", dict(cfg, geometry=dict(cfg["geometry"], min_size=0.001))))
lod_cfg = dict(cfg, roles={"socket": "^SOCKET_"})
orphan = bpy.data.objects.new("SOCKET_Orphan", None); bpy.context.scene.collection.objects.link(orphan)
held = bpy.data.objects.new("SOCKET_Held", None); bpy.context.scene.collection.objects.link(held); held.parent = screw
rig = bpy.data.objects.new("Rig", None); bpy.context.scene.collection.objects.link(rig)
on_empty = bpy.data.objects.new("SOCKET_OnEmpty", None); bpy.context.scene.collection.objects.link(on_empty); on_empty.parent = rig
select(screw, orphan, held, on_empty)
check("sockets: selected socket empties are in the validation set", {orphan, held} <= set(engine.get_validation_objects(lod_cfg)))
r = found([screw, orphan, held, on_empty], "sockets", lod_cfg)
check("sockets: none or a plain Empty above it is warned, one on its mesh isn't",
      sorted(x.object_name for x in r) == ["SOCKET_OnEmpty", "SOCKET_Orphan"], str([x.message for x in r]))
for o in (nanv, nant, flat, swatch, slots, dots, screw, km, past, orphan, held, on_empty, rig): bpy.data.objects.remove(o)

# Last stress gaps: the Mirror's open seam, concave UCX, a far pivot, hand-made LODs
def half_cylinder(shift):
    def fill(bm):
        bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=0.5, radius2=0.5, depth=1)
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if v.co.x < -1e-4], context="VERTS")
        bmesh.ops.translate(bm, vec=(shift, 0, 0), verts=bm.verts[:])
    return fill
seams = {}
for name, shift, merge in (("SeamOpen", 0, False), ("SeamMerged", 0, True), ("SeamGap", 0.2, False)):
    o = make_mesh(name, half_cylinder(shift)); unwrap_cube_uv(o)
    o.modifiers.new("Mirror", "MIRROR").use_mirror_merge = merge
    seams[name] = [x for x in found([o], "modifiers") if "Merge off" in x.message]
check("mirror: vertices on the plane without Merge warn; with Merge or off the plane, not",
      [n for n, r in seams.items() if r] == ["SeamOpen"] and seams["SeamOpen"][0].severity == Severity.WARNING, str({n: [x.message for x in r] for n, r in seams.items()}))
ucx_cfg = dict(cfg, roles={"collision": r"^UCX_(?P<owner>.+?)(_\d+)?$"})
box = make_mesh("Box", cube); unwrap_cube_uv(box)
dent = make_mesh("UCX_Box_01", lambda bm: (cube(bm), bmesh.ops.translate(bm, vec=(-0.4, -0.4, -0.4), verts=[v for v in bm.verts if min(v.co) > 0])), mat=False, uv=False)
hull = make_mesh("UCX_Box_02", cube, mat=False, uv=False)
sheet = make_mesh("UCX_Box_03", lambda bm: (cube(bm), bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.normal.z > 0.5], context="FACES_ONLY")), mat=False, uv=False)
flipped = make_mesh("UCX_Box_04", lambda bm: (cube(bm), bmesh.ops.reverse_faces(bm, faces=bm.faces[:1])), mat=False, uv=False)
concave = {x.object_name for x in found([dent, hull, sheet, flipped], "collisions", ucx_cfg) if "concave" in x.message}
check("UCX: a dented box is concave; a box, an open box and a box with a flipped face aren't", concave == {"UCX_Box_01"}, str(concave))
from mathutils import Matrix
far = make_mesh("FarPivot", cube); unwrap_cube_uv(far); far.data.transform(Matrix.Translation((10000, 0, 0)))
corner = make_mesh("CornerPivot", cube); unwrap_cube_uv(corner); corner.data.transform(Matrix.Translation((0.5, 0.5, 0.5)))
pivots = {x.object_name for x in found([far, corner, box], "pivot")}
check("pivot: 10 km from its geometry warns; at a corner or inside, not", pivots == {"FarPivot"}, str(pivots))
from blender_asset_validator.operations import lod as lod_ops_
rock_a = make_mesh("RockA", cube); unwrap_cube_uv(rock_a)
rock_lod = make_mesh("RockA_LOD1", cube); unwrap_cube_uv(rock_lod)
lone = make_mesh("Wall_LOD1", cube); unwrap_cube_uv(lone)
check("manual LOD: <asset>_LOD1 next to its asset is its LOD 1", roles.role(rock_lod, cfg) == "lod" and roles.lod_source(rock_lod) == rock_a
      and lod_ops_.lods_of(rock_a) == [rock_lod], f"{roles.role(rock_lod, cfg)} {roles.lod_source(rock_lod)} {lod_ops_.lods_of(rock_a)}")
check("manual LOD: with no such asset it's an asset", roles.role(lone, cfg) == "asset")
unreal_cfg = dict(cfg, lod=dict(cfg["lod"], export_target="unreal"))
check("manual LOD: exported in its asset's file", rock_lod in export_mod._parts(rock_a, unreal_cfg))
pointer = rock_lod.as_pointer()  # read by pointer: a deleted LOD would crash every later line
lines = lod_ops_.generate_lods([rock_a], cfg)
kept = bpy.data.objects.get("RockA_LOD1")
check("manual LOD: Generate LODs keeps it and skips the asset, saying so", kept is not None and kept.as_pointer() == pointer
      and [o.name for o in lod_ops_.lods_of(rock_a)] == ["RockA_LOD1"] and any("hand-made" in l for l in lines), str(lines))
rock_lod = kept or make_mesh("RockA_LOD1", cube)
other_scene = bpy.data.scenes.new("Elsewhere")
elsewhere = bpy.data.objects.new("RockA_LOD2", make_mesh("Tmp", cube).data); other_scene.collection.objects.link(elsewhere)
bpy.data.objects.remove(bpy.data.objects["Tmp"])
check("manual LOD: one in another scene isn't this scene's asset's", lod_ops_.lods_of(rock_a) == [rock_lod], str(lod_ops_.lods_of(rock_a)))
from blender_asset_validator.operations import decimate as decimate_
check("manual LOD: the polycount Fix decimates a hand-made LOD",
      decimate_.fix_polycount(rock_lod, dict(cfg, geometry=dict(cfg["geometry"], max_triangles=4))) is not None)
imported = make_mesh("rock.001", cube); imported_lod = make_mesh("rock.001_LOD1", cube)
fix = [r for r in naming.check_naming([imported], cfg) if r.object_name == "rock.001" and r.fix][0]
fix.fix()
check("manual LOD: the naming Fix renames it with its asset", (imported.name, imported_lod.name) == ("Rock_001", "Rock_001_LOD1")
      and roles.lod_source(imported_lod) == imported, f"{imported.name} {imported_lod.name}")
for o in (*[bpy.data.objects[n] for n in seams], box, dent, hull, sheet, flipped, far, corner, rock_a, rock_lod, lone, elsewhere, imported, imported_lod):
    bpy.data.objects.remove(o)
bpy.data.scenes.remove(other_scene)

# Transform Fix: a root's rotation and scale are applied; a child's own rotation is a moving part's pivot
import numpy as np
from blender_asset_validator.checks import transforms
no_loc = dict(cfg, transforms={"check_location": False})
def world_normals(o):
    nm, mw, me = o.matrix_world.to_3x3().inverted().transposed(), o.matrix_world, o.data
    return {(tuple(round(x, 4) for x in mw @ me.vertices[me.loops[li].vertex_index].co), tuple(round(x, 4) for x in mw @ p.center)):
            tuple(round(x, 3) for x in (nm @ me.corner_normals[li].vector).normalized()) for p in me.polygons for li in p.loop_indices}
def world_verts(o): return np.array([o.matrix_world @ v.co for v in o.data.vertices])
root = make_mesh("ImportRoot", cube); unwrap_cube_uv(root)
root.location, root.rotation_euler, root.scale = (2, 0, 0), (math.radians(-90), 0, 0), (0.034, 0.034, -0.034)  # an FBX root, mirrored
root.data.normals_split_custom_set([(0.6, 0.0, 0.8)] * len(root.data.loops))
pivot = make_mesh("SlidePivot", cube); pivot.parent, pivot.location, pivot.rotation_euler = root, (0, 5, 0), (0, math.radians(30), 0)
static = make_mesh("StaticPart", cube); static.parent, static.location = root, (5, 0, 0)
bolt = make_mesh("StaticBolt", cube); bolt.parent, bolt.location = static, (0, 0, 2)  # a grandchild: applied after its parent
root_lod = make_mesh("ImportRoot_LOD1", cube)  # a LOD copies its asset's transform
root_lod.location, root_lod.rotation_euler, root_lod.scale = root.location, root.rotation_euler, root.scale
bpy.context.view_layer.update()
before = {o.name: (world_verts(o), o.matrix_world.to_3x3().normalized()) for o in (root, pivot, static, bolt, root_lod)}
normals_before = world_normals(root)
res = transforms.check_transforms([root, pivot, static], no_loc)
root_res = [r for r in res if r.object_name == "ImportRoot" and "unapplied" in r.message]
pivot_res = [r for r in res if r.object_name == "SlidePivot" and "rotation" in r.message]
check("transform Fix: a root's rotation and scale have one, a child's rotation none, with the pivot hint",
      len(root_res) == 2 and all(r.fix for r in root_res) and len(pivot_res) == 1 and pivot_res[0].fix is None
      and "pivot" in pivot_res[0].fix_hint, str([(r.object_name, r.message, bool(r.fix)) for r in res]))
first, second = root_res[0].fix(), root_res[1].fix()
bpy.context.view_layer.update()
check("transform Fix: applied once, Fix All's second call does nothing", first and "3 child" in first and second is None, f"{first} / {second}")
check("transform Fix: its LOD is applied with it, in place", "1 LOD" in first and root_lod.matrix_basis.to_3x3() == Matrix.Identity(3)
      and np.abs(world_verts(root_lod) - before["ImportRoot_LOD1"][0]).max() < 1e-5, f"{first} {root_lod.matrix_basis}")
check("transform Fix: the root has no rotation or scale and keeps its location",
      root.matrix_basis.to_3x3() == Matrix.Identity(3) and tuple(root.location) == (2, 0, 0), str(root.matrix_basis))
check("transform Fix: root and children stay where they were", all(np.abs(world_verts(o) - before[o.name][0]).max() < 1e-5 for o in (root, pivot, static)))
check("transform Fix: the mirror's faces point out", sum(p.normal.dot(p.center) * p.area for p in root.data.polygons) > 0)
normals_after = world_normals(root)
check("transform Fix: custom normals keep their direction under the negative scale",
      normals_after == normals_before, f"{sum(normals_after.get(k) == v for k, v in normals_before.items())}/{len(normals_before)}")
check("transform Fix: a rotation-0 child and its rotation-0 child are applied too", static.matrix_basis.to_3x3() == Matrix.Identity(3)
      and bolt.matrix_basis.to_3x3() == Matrix.Identity(3) and np.abs(world_verts(bolt) - before["StaticBolt"][0]).max() < 1e-5, f"{static.matrix_basis} {bolt.matrix_basis}")
check("transform Fix: a rotated child keeps its world axes (the baked mirror may flip them), its scale applied",
      all(abs(abs(pivot.matrix_world.to_3x3().normalized().col[i].dot(before["SlidePivot"][1].col[i])) - 1) < 1e-5 for i in range(3))
      and all(abs(s - 1) < 1e-5 for s in pivot.scale), f"{pivot.matrix_world.to_3x3()} {tuple(pivot.scale)}")
left = [(r.object_name, r.message) for r in transforms.check_transforms([root, pivot, static, bolt], no_loc) if "unapplied" in r.message]
check("transform Fix: only the pivot's rotation is left", left == [("SlidePivot", "'SlidePivot' has unapplied rotation")], str(left))
shared = make_mesh("SharedRoot", cube); shared.rotation_euler.x = 1
twin = bpy.data.objects.new("Twin", shared.data); bpy.context.scene.collection.objects.link(twin)
spun = make_mesh("SpunRoot", cube); spun.rotation_euler.x = 1; spun.keyframe_insert("rotation_euler")
driven = make_mesh("DrivenRoot", cube); driven.scale.x = 2; driven.driver_add("rotation_euler", 0).driver.expression = "0.5"
lib_src = make_mesh("LinkedRoot", cube); lib_src.scale.x = 2; lib_path = os.path.join(WORK, "lib.blend")
bpy.data.libraries.write(lib_path, {lib_src}); bpy.data.objects.remove(lib_src)
with bpy.data.libraries.load(lib_path, link=True) as (src, dst): dst.objects = ["LinkedRoot"]
linked = dst.objects[0]; bpy.context.scene.collection.objects.link(linked)  # Apply raises on it: Fix All would stop
check("transform Fix: none on a shared mesh, an animated, driven or linked root",
      not [r for r in transforms.check_transforms([shared, spun, driven, linked], no_loc) if r.fix], str([r.object_name for r in transforms.check_transforms([shared, spun, driven, linked], no_loc) if r.fix]))
for o in (root, pivot, static, bolt, root_lod, shared, twin, spun, driven, linked): bpy.data.objects.remove(o)

# Generated LODs keep the Armature but bake the shape keys: an asset is told when its LODs won't follow it
rig = bpy.data.objects.new("DeformRig", bpy.data.armatures.new("DeformRig")); bpy.context.scene.collection.objects.link(rig)
arm = make_mesh("SkinArm", cube); arm.modifiers.new("Armature", "ARMATURE").object = rig
morph = make_mesh("MorphRock", cube); morph.shape_key_add(name="Basis"); morph.shape_key_add(name="Squash")
basis = make_mesh("BasisRock", cube); basis.shape_key_add(name="Basis")
bare = make_mesh("BareArm", cube); bare.modifiers.new("Armature", "ARMATURE").object = rig  # no LODs yet
hand = make_mesh("HandArm", cube); hand.modifiers.new("Armature", "ARMATURE").object = rig
hand_lod = make_mesh("HandArm_LOD1", cube); hand_lod.modifiers.new("Armature", "ARMATURE").object = rig  # made by hand, skinned
lines = lod_ops_.generate_lods([arm, morph, basis], cfg)
check("LOD deform: Generate LODs keeps the Armature", all([m.object for m in l.modifiers] == [rig] for l in lod_ops_.lods_of(arm)))
lod_ops_.lods_of(arm)[-1].modifiers.clear()  # as an older, static LOD3
deform = {(r.object_name, "Armature" in r.message): r for r in geometry.check_lod_deform([arm, morph, basis, bare, hand], cfg)}
check("LOD deform: a static LOD of a skinned asset and a morphing asset warn, naming those LODs; a lone Basis, no LODs or skinned LODs don't",
      set(deform) == {("SkinArm", True), ("MorphRock", False)} and "SkinArm_LOD3" in deform[("SkinArm", True)].message
      and "SkinArm_LOD2" not in deform[("SkinArm", True)].message
      and all(r.severity == Severity.WARNING for r in deform.values()), str([(r.object_name, r.message) for r in deform.values()]))
check("LOD deform: in the Budget & LODs step", "check_lod_deform" in bav.core.steps.STEPS[4][2])
for o in (*lod_ops_.lods_of(arm), *lod_ops_.lods_of(morph), *lod_ops_.lods_of(basis), arm, morph, basis, bare, hand, hand_lod, rig):
    bpy.data.objects.remove(o)

# ---------- 3. Fix All ----------
AV.validate()
r = AV.fix_all()
check("fix_all runs", r == {"FINISHED"}, str(r))
M = msgs()
check("degenerate fixed after Fix All", not has("geometry_cleanup", "Degen"))
mod = heavy.modifiers.get("AssetValidator_Decimate")
check("heavy got decimate modifier", mod is not None, f"ratio={mod.ratio if mod else None}")
check("heavy polycount cleared after Fix All (single pass)", not has("polycount", "Heavy"),
      f"tris={geometry.evaluated_triangle_count(heavy)}")
# second Fix must not reset ratio upward
ratio_before = mod.ratio
AV.validate(); AV.fix_all()
check("decimate ratio never increases on repeated Fix", heavy.modifiers["AssetValidator_Decimate"].ratio <= ratio_before + 1e-9)

# ---------- 4. fix_result with bad index / stale ----------
r = AV.fix_result(result_index=9999)
check("fix_result out-of-range cancelled", r == {"CANCELLED"}, str(r))

# ---------- 5. presets ----------
bpy.context.scene.asset_validator_preset = "mobile"
check("changing preset clears results", results() is None)
select(good); AV.validate()
bpy.context.scene.asset_validator_preset = "cinematic"
check("preset cleared again", results() is None)
bpy.context.scene.asset_validator_preset = "NONE"

# ---------- 6. LODs ----------
select(good, bad_name)
r = AV.generate_lods()
check("generate_lods runs", r == {"FINISHED"}, str(r))
lods = [o for o in bpy.data.objects if o.get("asset_validator_lod")]
check("6 LOD objects (2 src x 3)", len(lods) == 6, str([o.name for o in lods]))
check("LOD names exact", {"GoodCube_LOD1", "GoodCube_LOD2", "GoodCube_LOD3"} <= {o.name for o in lods})
select(good, bad_name)
AV.generate_lods()
lods = [o for o in bpy.data.objects if o.get("asset_validator_lod")]
check("regenerating LODs does not duplicate", len(lods) == 6, str(sorted(o.name for o in lods)))
select(good)
check("unselected LODs not in validation set", all(o not in engine.get_validation_objects(engine.load_config()) for o in lods))
select(*[o for o in lods if o.name.startswith("GoodCube")])
check("selected LODs validate on their own", AV.validate() == {"FINISHED"} and len(engine.get_validation_objects(engine.load_config())) == 3)

# ---------- 7. Export ----------
select(good)
r = AV.export()
check("export blocked for unsaved blend w/ relative path", r == {"CANCELLED"}, str(r))

blend = os.path.join(WORK, "t.blend")
bpy.ops.wm.save_as_mainfile(filepath=blend)
check("save_as_mainfile works", os.path.exists(blend))
exports = os.path.join(WORK, "exports")

def run_export(target, individual=True, objs=None):
    import shutil; shutil.rmtree(exports, ignore_errors=True)
    orig = engine.load_config
    def patched():
        c = orig(); c["lod"]["export_target"] = target; c["export"]["individual_files"] = individual; return c
    export_mod.load_config = patched
    try:
        select(*(objs or [good]))
        r = AV.export()
    finally:
        export_mod.load_config = orig
    files = sorted(os.listdir(exports)) if os.path.isdir(exports) else []
    return r, files

select(good); AV.generate_lods()
stray = bpy.data.objects.new("SOCKET_Stray", None); bpy.context.scene.collection.objects.link(stray)
orig_cfg = engine.load_config
export_mod.load_config = lambda: dict(orig_cfg(), roles={"socket": "^SOCKET_"})
try:
    select(good, stray); AV.export()
finally:
    export_mod.load_config = orig_cfg
check("export gate: a selected orphan socket is warned", any(r.check_name == "sockets" for r in results() or []), str(msgs("sockets")))
bpy.data.objects.remove(stray)
r, files = run_export("none")
check("export none -> 1 fbx", r == {"FINISHED"} and files == ["GoodCube.fbx"], f"{r} {files}")
r, files = run_export("unreal")
check("export unreal -> 1 fbx per asset", r == {"FINISHED"} and files == ["GoodCube.fbx"], f"{r} {files}")
sz_none = os.path.getsize(os.path.join(exports, "GoodCube.fbx"))
r, files = run_export("unity")
check("export unity -> 1 fbx per asset, LODs inside", r == {"FINISHED"} and files == ["GoodCube.fbx"], f"{r} {files}")
check("export unity: names restored", good.name == "GoodCube" and lod_ops.lods_of(good)[0].name == "GoodCube_LOD1")
r, files = run_export("unreal", objs=[good, *lod_ops.lods_of(good)])
check("selected LODs not exported twice", r == {"FINISHED"} and files == ["GoodCube.fbx"], f"{r} {files}")
lod1 = lod_ops.lods_of(good)[0]; lod1.name = "bad lod"
r, files = run_export("unreal")
check("export gate validates the LODs it writes", r == {"CANCELLED"} and not files, f"{r} {files}")
lod1.name = "GoodCube_LOD1"
r, files = run_export("unreal", individual=False)
check("export combined unreal -> 1 fbx", r == {"FINISHED"} and len(files) == 1, f"{r} {files}")

# export gate uses validated objects, not live selection: select only a bad object -> blocked
bad_name.name = "bad_name"  # Fix All renamed it: an unfixed error again
r, files = run_export("none", objs=[bad_name])
check("export blocked when validation errors exist", r == {"CANCELLED"} and not files, f"{r} {files}")

# selection restored after export
select(good)
run_export("none")
check("selection restored after export", bpy.context.view_layer.objects.active == good and good.select_get())

# ---------- 8. Edit mode gating ----------
select(good)
bpy.ops.object.mode_set(mode="EDIT")
check("validate polls False in Edit Mode", not AV.validate.poll())
check("export polls False in Edit Mode", not AV.export.poll())
bpy.ops.object.mode_set(mode="OBJECT")
check("validate polls True in Object Mode", AV.validate.poll())

# ---------- 9. file load clears results ----------
select(good); AV.validate()
check("results exist before load", results() is not None)
bpy.ops.wm.open_mainfile(filepath=blend)
check("load_post handler clears results", results() is None)

# ---------- 10. no objects ----------
for o in list(bpy.context.scene.objects): o.select_set(False)
r = AV.validate()
check("validate with nothing selected cancelled", r == {"CANCELLED"}, str(r))

# A real asset's stale edit-mode selection made bmesh.from_mesh crash Blender (ROADMAP); the API can't
# write one, so duplicate faces, which Blender's validate repairs too, stand in for it here
dup_mesh = bpy.data.meshes.new("DupFaces")
dup_mesh.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [], [(0, 1, 2, 3), (1, 2, 3, 0)])
dup = bpy.data.objects.new("DupFaces", dup_mesh); bpy.context.scene.collection.objects.link(dup)
dup_mesh.materials.append(bpy.data.materials.new("DupMat"))
plain = make_mesh("PlainNeighbour", cube)
found = engine.run_validation(engine.load_config(), [dup, plain])
mine = [r for r in found if r.object_name == "DupFaces"]
check("invalid mesh data: one error with a Fix, none of the other checks read it",
      len(mine) == 1 and mine[0].check_name == "mesh_data" and mine[0].severity.value == "ERROR" and mine[0].fix is not None,
      str([(r.check_name, r.message[:60]) for r in mine]))
check("invalid mesh data: the other objects are still checked", any(r.object_name == "PlainNeighbour" for r in found))
check("invalid mesh data: the check doesn't change the mesh", len(dup_mesh.polygons) == 2)
mine[0].fix()
check("invalid mesh data: Fix repairs it and its checks run again",
      not any(r.check_name == "mesh_data" for r in engine.run_validation(engine.load_config(), [dup])) and len(dup_mesh.polygons) == 1)
# Fix All: the repaired mesh's own checks (a face flipped inward here) only run after the repair
bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
verts, faces = [v.co[:] for v in bm.verts], [[v.index for v in f.verts] for f in bm.faces]; bm.free()
broken_mesh = bpy.data.meshes.new("DupFlipped")
broken_mesh.from_pydata(verts, [], [faces[0][::-1]] + faces[1:] + [faces[2]])
broken_mesh.materials.append(bpy.data.materials.new("DupFlippedMat"))
broken = bpy.data.objects.new("DupFlipped", broken_mesh); bpy.context.scene.collection.objects.link(broken)
select(broken); AV.validate(); AV.fix_all()
left = [(r.check_name, r.message[:50]) for r in results() if r.object_name == "DupFlipped" and r.fix is not None]
check("Fix All also applies the fixes a mesh_data repair uncovers", not left, str(left))
# A two-sided card stores its back face on the same vertices, reversed: validate() deleted it (stress
# LeavesTwoSided). The repair gives it its own vertices instead, as an engine needs for its normals
leaf_mesh = bpy.data.meshes.new("Leaf")
leaf_mesh.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [], [(0, 1, 2, 3), (3, 2, 1, 0), (0, 1, 2, 3)])
leaf_mesh.uv_layers.new(name="UVMap")
leaf = bpy.data.objects.new("Leaf", leaf_mesh); bpy.context.scene.collection.objects.link(leaf)
mesh_utils_mod = __import__("blender_asset_validator.core.mesh_utils", fromlist=["x"])
check("two-sided card: repaired", mesh_utils_mod.repair_invalid([leaf]) == ["Leaf"])
normals = sorted(round(p.normal.z) for p in leaf_mesh.polygons)
check("two-sided card: both sides kept, the copy of the front dropped", normals == [-1, 1], str(normals))
check("two-sided card: each side on its own vertices", len(leaf_mesh.vertices) == 8 and not leaf_mesh.copy().validate(clean_customdata=False),
      f"{len(leaf_mesh.vertices)} vertices")
check("two-sided card: UVs kept on both sides", len(leaf_mesh.uv_layers) == 1 and len(leaf_mesh.uv_layers[0].data) == 8)
# Every tool repairs first: bmesh drops duplicate faces on its own, so a spy, not the mesh, tells here
from blender_asset_validator.core import mesh_utils
from blender_asset_validator.operators import uvs as op_uvs, topology as op_topo, lod as op_lod, hard_surface as op_hs
real_repair, repaired_by = mesh_utils.repair_invalid, set()
spied = (op_uvs, op_topo, op_lod, op_hs, mesh_utils)
for module in spied:
    module.repair_invalid = lambda objects, operator=None: (
        repaired_by.add(type(operator).bl_idname if operator else "select") if dup in objects else None,
        real_repair(objects, operator))[1]
select(plain)
mesh_utils.select_in_edit_mode(dup, "FACE", [0])  # Show on a result whose object isn't selected
bpy.ops.object.mode_set(mode="OBJECT")
check("Show repairs invalid mesh data first, even on an object that isn't selected", "select" in repaired_by)
repaired_by.clear()
select(dup)
tools = (("auto_unwrap", {}), ("set_texel_density", {"density": 512}), ("hard_surface_prep", {}),
         ("clean_topology", {}), ("generate_lods", {}), ("retopologize", {}))  # last: it hides the original
for name, kwargs in tools:
    getattr(AV, name)(**kwargs)
check("every mesh tool repairs invalid mesh data before reading the selection",
      repaired_by == {f"asset_validator.{name}" for name, _ in tools}, str(sorted(repaired_by)))
for module in spied:
    module.repair_invalid = real_repair

# ---------- 10b. Validate in steps (modal: status bar, Esc) ----------
# The whole stress scene sat 25 min in Validate with no sign of life and no way out
saved, engine._STATUS_EVERY = engine._STATUS_EVERY, 0.0  # a status line between every two objects
objs = [make_mesh(f"Stepped{i}", fill) for i, fill in enumerate((cube, ngon, overlap_uv_fill, cube))]
steps = engine.validation_steps(engine.load_config(), objs)
lines = []
try:
    while True:
        lines.append(next(steps))
except StopIteration as end:
    stepped = end.value
engine._STATUS_EVERY = saved
plain = engine.run_validation(engine.load_config(), objs)
check("validation in steps: a status line between objects, the same results as in one go",
      len(lines) > len(objs) and [r.message for r in stepped] == [r.message for r in plain], f"{len(lines)} lines: {lines[:2]}")
parent, child = make_mesh("LinkParent", cube), make_mesh("LinkChild", cube)
child.parent = parent
cfg = engine.load_config(); cfg["export"]["individual_files"] = False
drops = lambda objs: [r.object_name for r in engine.run_validation(cfg, objs) if "drops that link" in r.message]
check("checks that compare objects still see the whole set: a child exported with its parent keeps the link",
      drops([child]) == ["LinkChild"] and drops([parent, child]) == [], f"{drops([child])} {drops([parent, child])}")

# ---------- 11. unregister clean ----------
try:
    bav.unregister(); say("PASS  unregister clean")
except Exception:
    say("FAIL  unregister\n" + traceback.format_exc())

# decimate self-check
decimate_ok = True
say("DONE")

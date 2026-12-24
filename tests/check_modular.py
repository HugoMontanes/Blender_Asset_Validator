"""Phase 3: modular pieces on the grid (check_modular) and Set Pivot (base centre or corner, asset to the world origin)."""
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
import bpy, bmesh
import numpy as np
from mathutils import Matrix
try:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    import blender_asset_validator as bav
    from blender_asset_validator.core import engine
    from blender_asset_validator.core.mesh_utils import read_array, to_world
    from blender_asset_validator.checks.geometry import check_modular
    bav.register()
    scene = bpy.context.scene
    scene.asset_validator_engine = "unreal"
    base = engine.load_config()
    cfg = dict(base, modular=dict(base["modular"], pattern="(?i)wall|floor"))

    def box(name, sx, sy, sz, at=(0, 0, 0)):
        bm = bmesh.new(); bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts)
        bmesh.ops.translate(bm, vec=at, verts=bm.verts)
        me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
        o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
        return o

    def plane(name, hole=False):
        """A one-sided 4 x 3 m wall in XZ, from a 4 x 3 grid of 1 m quads; hole: the middle quad of row 1 gone."""
        bm = bmesh.new()
        v = [[bm.verts.new((x, 0, z)) for x in range(5)] for z in range(4)]
        for z in range(3):
            for x in range(4):
                if not (hole and (x, z) == (1, 1)):
                    bm.faces.new((v[z][x], v[z][x + 1], v[z + 1][x + 1], v[z + 1][x]))
        me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
        o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
        return o

    def grid_notes(o, c=cfg):
        return [r for r in check_modular([o], c) if "grid" in r.message]

    def edge_notes(o, c=cfg):
        return [r for r in check_modular([o], c) if "open edge" in r.message]

    def world(o):
        return to_world(read_array(o.data.vertices, "co", 3, np.float64), o.matrix_world)

    def select_only(*objs):
        for o in scene.objects:
            o.select_set(o in objs)
        bpy.context.view_layer.objects.active = objs[0]

    # 1: off without a pattern, or for a name it doesn't match
    off = box("WallOff", 3.98, 0.2, 3)
    crate = box("Crate", 0.37, 0.41, 0.5)
    check("no pattern: no grid notes", not check_modular([off], base), str([r.message for r in check_modular([off], base)]))
    check("a name the pattern doesn't match: no notes", not check_modular([crate], cfg))

    # 2: sides on the grid, thin ones free, the exported mesh and the scale
    wall = box("Wall", 4, 0.2, 3)
    check("4 x 0.2 x 3 on a 1 m grid: the 20 cm thickness isn't judged", not check_modular([wall], cfg),
          str([r.message for r in check_modular([wall], cfg)]))
    short = grid_notes(off)
    check("3.98 x 0.2 x 3 warns of X alone, by -2 cm", len(short) == 1 and "X 3.98" in short[0].message
          and "-2 cm" in short[0].message and "Z" not in short[0].message.split("grid:")[1],
          str([r.message for r in short]))
    check("within the 1 mm tolerance: no note", not grid_notes(box("WallNear", 3.9995, 0.2, 3)))
    arrayed = box("WallArray", 1.5, 0.2, 3, at=(0.75, 0, 0))
    check("control: 1.5 m on its own warns", len(grid_notes(arrayed)) == 1)
    mod = arrayed.modifiers.new("Array", "ARRAY"); mod.count = 2; mod.use_merge_vertices = True
    check("an Array making it 3 m: the exported mesh fits", not grid_notes(arrayed), str([r.message for r in grid_notes(arrayed)]))
    scaled = box("WallScaled", 2, 0.1, 1.5); scaled.scale = (2, 2, 2)
    off_scaled = box("WallScaledOff", 1.99, 0.1, 1.5); off_scaled.scale = (2, 2, 2)
    bpy.context.view_layer.update()
    check("scale 2 on a 2 x 0.1 x 1.5 mesh: fits; on 1.99 wide, X warns",
          not grid_notes(scaled) and len(grid_notes(off_scaled)) == 1 and "X 3.98" in grid_notes(off_scaled)[0].message,
          str([r.message for r in grid_notes(scaled) + grid_notes(off_scaled)]))
    holder = bpy.data.objects.new("KitHolder", None); scene.collection.objects.link(holder); holder.scale = (0.5, 0.5, 0.5)
    under = box("WallUnder", 3, 0.2, 2); under.parent = holder
    bpy.context.view_layer.update()
    check("under an empty scaled 0.5, a 3 m mesh exports 1.5 m: X warns",
          len(grid_notes(under)) == 1 and "X 1.5" in grid_notes(under)[0].message, str([r.message for r in grid_notes(under)]))

    # 3: open edges inside the piece
    sheet, holed = plane("WallSheet"), plane("WallHoled", hole=True)
    check("a one-sided wall open around its outline: no note", not check_modular([sheet], cfg),
          str([r.message for r in check_modular([sheet], cfg)]))
    gap = edge_notes(holed)
    check("a hole in it: 4 open edges inside the piece", len(gap) == 1 and "4 open edge" in gap[0].message,
          str([r.message for r in gap]))
    select_only(holed)
    gap[0].select()
    bpy.ops.object.mode_set(mode="OBJECT")
    picked = sorted(e.index for e in holed.data.edges if e.select)
    expected = sorted(e.index for e in holed.data.edges
                      if {tuple(holed.data.vertices[i].co) for i in e.vertices} <= {(1, 0, 1), (2, 0, 1), (1, 0, 2), (2, 0, 2)})
    check("its select opens Edit Mode on exactly the hole's edges", picked == expected and len(picked) == 4, f"{picked} {expected}")
    slab = box("FloorSlab", 2, 2, 0.1)
    bm = bmesh.new(); bm.from_mesh(slab.data)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.normal.z < -0.5], context="FACES_ONLY")
    bm.to_mesh(slab.data); bm.free()
    check("a 2 x 2 x 0.1 slab open at the bottom: its open ring lies on the X/Y faces, no note",
          not edge_notes(slab), str([r.message for r in edge_notes(slab)]))

    # 4: Set Pivot
    for where, want in (("BASE", (0, 0, 0)), ("CORNER", (0, 0, 0))):
        piece = box(f"Floor{where}", 2, 2, 1, at=(0.3, -0.2, 0.4)); piece.location = (5, 1, 2)
        bpy.context.view_layer.update()
        before = world(piece) - world(piece).min(0)
        select_only(piece)
        result = bpy.ops.asset_validator.set_pivot(where=where)
        bpy.context.view_layer.update()
        lo, hi = world(piece).min(0), world(piece).max(0)
        anchor = lo if where == "CORNER" else np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]])
        check(f"Set Pivot {where}: location 0, that point of the box at the origin, the shape unchanged",
              result == {"FINISHED"} and tuple(piece.location) == (0, 0, 0) and np.allclose(anchor, want, atol=1e-6)
              and np.allclose(world(piece) - lo, before, atol=1e-6), f"{tuple(piece.location)} {anchor}")

    # 5: what fits the asset follows it
    owner = box("WallKit", 4, 0.2, 3, at=(1, 0, 1.5)); owner.location = (3, 0, 0)
    ucx = box("UCX_WallKit_01", 4, 0.2, 3, at=(1, 0, 1.5)); ucx.location = (3, 0, 0)
    lod = box("WallKit_LOD1", 4, 0.2, 3, at=(1, 0, 1.5)); lod.location = (3, 0, 0)
    high = box("WallKit_high", 4, 0.2, 3); high.location = (4, 0, 1.5)  # same place, its own origin
    lod_ucx = box("UCX_WallKit_LOD1_01", 4, 0.2, 3, at=(1, 0, 1.5)); lod_ucx.location = (3, 0, 0)
    socket = bpy.data.objects.new("SOCKET_Torch", None); scene.collection.objects.link(socket)
    socket.parent = owner; socket.location = (0, -0.1, 2)  # in owner's space: on its face, 2 m up
    elsewhere = bpy.data.scenes.new("Layout")  # a generated LOD of WallKit that lives in another scene
    far_lod = bpy.data.objects.new("WallKit_LOD2_Layout", box("Tmp", 1, 1, 1).data); elsewhere.collection.objects.link(far_lod)
    far_lod["asset_validator_lod"], far_lod["asset_validator_lod_source"], far_lod["asset_validator_lod_level"] = True, owner, 2
    far_lod.location = (3, 0, 0)
    bpy.context.view_layer.update()
    rel = lambda o: (world(o) if o.type == "MESH" else np.array([o.matrix_world.translation])) - world(owner).min(0)
    followers = (ucx, lod, lod_ucx, high, socket)
    before = {o.name: rel(o) for o in followers}
    select_only(owner)
    bpy.ops.asset_validator.set_pivot(where="CORNER")
    bpy.context.view_layer.update()
    kept = {o.name: np.allclose(rel(o), before[o.name], atol=1e-6) for o in followers}
    check("its collision, LOD and the LOD's collision, high (own origin) and socket keep their place on the geometry",
          all(kept.values()), str(kept))
    check("a LOD of it in another scene is left alone", tuple(far_lod.location) == (3, 0, 0), str(tuple(far_lod.location)))

    # 1 of the review: a part parented to the asset is a part, not a root
    rig = box("Rig", 1, 1, 1); rig.location = (5, 0, 0)
    part = box("RigPart", 0.5, 0.5, 0.5, at=(0.1, 0.1, 0.1)); part.parent = rig; part.location = (0, 0, 2)
    bpy.context.view_layer.update()
    part_rel = world(part) - world(rig).min(0)
    select_only(rig, part)
    bpy.ops.asset_validator.set_pivot(where="CORNER")
    bpy.context.view_layer.update()
    check("a parented part stays on its root; only its origin moves, to its own corner",
          tuple(rig.location) == (0, 0, 0) and np.allclose(world(part) - world(rig).min(0), part_rel, atol=1e-6)
          and np.allclose(np.array(part.matrix_world.translation), world(part).min(0), atol=1e-6),
          f"{tuple(part.matrix_world.translation)} {world(part).min(0)}")

    # 2 of the review: shape keys move with the mesh
    morph = box("Morph", 2, 2, 2, at=(3, 1, 1)); morph.location = (4, 0, 0)  # its corner off the origin: a pivot to move
    morph.shape_key_add(name="Basis"); key = morph.shape_key_add(name="Stretch"); key.value = 1.0
    for d in key.data:
        d.co.x *= 1.5
    bpy.context.view_layer.update()
    def evaluated_world(o):
        ev = o.evaluated_get(bpy.context.evaluated_depsgraph_get()); me = ev.to_mesh()
        try:
            return to_world(read_array(me.vertices, "co", 3, np.float64), o.matrix_world)
        finally:
            ev.to_mesh_clear()
    shape = evaluated_world(morph) - evaluated_world(morph).min(0)
    select_only(morph)
    bpy.ops.asset_validator.set_pivot(where="CORNER")
    bpy.context.view_layer.update()
    got = evaluated_world(morph)
    check("shape keys move with the mesh: the morphed shape has its corner at the origin, unchanged",
          np.allclose(got.min(0), 0, atol=1e-5) and np.allclose(got - got.min(0), shape, atol=1e-5), str(got.min(0)))
    check("the collision and LOD that shared its transform end at location 0 too",
          tuple(ucx.location) == (0, 0, 0) and tuple(lod.location) == (0, 0, 0), f"{tuple(ucx.location)} {tuple(lod.location)}")

    # 6: refused without changing anything
    shared = box("WallShared", 1, 1, 1); twin = bpy.data.objects.new("WallTwin", shared.data); scene.collection.objects.link(twin)
    shared.location = twin.location = (2, 0, 0)
    select_only(shared)
    try:
        refused = bpy.ops.asset_validator.set_pivot(where="BASE")
    except RuntimeError as e:
        refused = str(e)
    check("a shared mesh: refused, untouched", "shares its mesh" in str(refused) and tuple(shared.location) == (2, 0, 0)
          and tuple(shared.data.vertices[0].co) == tuple(twin.data.vertices[0].co), str(refused))
    path = os.path.join(OUT_DIR, "check_modular_lib.blend")
    lib_mesh = bpy.data.meshes.new("LinkedWall"); bpy.data.libraries.write(path, {lib_mesh})
    with bpy.data.libraries.load(path, link=True) as (src, dst):
        dst.meshes = ["LinkedWall"]
    linked = bpy.data.objects.new("WallLinked", dst.meshes[0]); scene.collection.objects.link(linked)
    linked.location = (1, 0, 0)
    select_only(linked)
    try:
        refused = bpy.ops.asset_validator.set_pivot(where="BASE")
    except RuntimeError as e:
        refused = str(e)
    check("a linked mesh: refused, untouched", "linked" in str(refused) and tuple(linked.location) == (1, 0, 0), str(refused))
    animated = box("WallDoor", 1, 1, 1); animated.location = (2, 0, 0)
    animated.keyframe_insert("location", frame=1)
    v0 = tuple(animated.data.vertices[0].co)
    select_only(animated)
    try:
        refused = bpy.ops.asset_validator.set_pivot(where="BASE")
    except RuntimeError as e:
        refused = str(e)
    check("an animated asset: refused, untouched", "animated" in str(refused) and tuple(animated.location) == (2, 0, 0)
          and tuple(animated.data.vertices[0].co) == v0, str(refused))
    select_only(lod)
    try:
        refused = bpy.ops.asset_validator.set_pivot(where="BASE")
    except RuntimeError as e:
        refused = str(e)
    check("a LOD selected: refused", "Select an asset mesh" in str(refused), str(refused))
except Exception:
    say("EXCEPTION\n" + traceback.format_exc())
say("DONE")
out.close()

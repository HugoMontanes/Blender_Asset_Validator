"""Phase 4: check_surface, on the mesh that exports: faces lying on each other (z-fighting), a piece passing through
itself, T-junctions and tiny pieces (Fix deletes those)."""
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
try:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    import blender_asset_validator as bav
    from blender_asset_validator.core import engine
    from blender_asset_validator.core.steps import STEPS
    from blender_asset_validator.checks.integrity import check_surface
    bav.register()
    scene = bpy.context.scene
    scene.asset_validator_engine = "unreal"
    cfg = engine.load_config()

    def mesh(name, verts, faces):
        me = bpy.data.meshes.new(name); me.from_pydata(verts, [], faces)
        o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
        return o

    def cube(at=(0, 0, 0), r=1.0):
        """Verts and faces of a closed box of half-size r, centred at `at`."""
        v = [(at[0] + x * r, at[1] + y * r, at[2] + z * r) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
        return v, [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]

    def join(*parts):
        verts, faces = [], []
        for v, f in parts:
            faces += [tuple(i + len(verts) for i in face) for face in f]
            verts += v
        return verts, faces

    def quad(z, flip=False):
        """A 2 x 2 quad at height z over the unit cube's top, facing up (or down)."""
        f = (0, 1, 2, 3) if not flip else (3, 2, 1, 0)
        return [(-1, -1, z), (1, -1, z), (1, 1, z), (-1, 1, z)], [f]

    def notes(o, what, c=cfg):
        return [r for r in check_surface([o], c) if what in r.message]

    # 1: faces lying on each other
    near = mesh("TopCopy", *join(cube(), quad(1.00005)))
    found = notes(near, "lying on another")
    check("a copy of the top face 0.05 mm above: 2 faces z-fight", len(found) == 1 and "has 2 face(s)" in found[0].message,
          str([r.message for r in found]))
    far = mesh("FarCopy", *join(cube(), quad(1.00005)))
    far.location = (1000, 0, 0)
    bpy.context.view_layer.update()
    check("... and the same 1 km from the origin (float32 trees, centred)", len(notes(far, "lying on another")) == 1,
          str([r.message for r in check_surface([far], cfg)]))
    check("a 1 mm decal doesn't", not notes(mesh("Decal", *join(cube(), quad(1.001))), "lying on another"))
    check("the copy facing down (two-sided) doesn't", not notes(mesh("TwoSided", *join(cube(), quad(1.00005, flip=True))), "lying on another"))
    grid = mesh("Grid", [(x, y, 0) for y in range(4) for x in range(4)],
                [(y * 4 + x, y * 4 + x + 1, y * 4 + x + 5, y * 4 + x + 4) for y in range(3) for x in range(3)])
    check("a grid of coplanar neighbours: nothing at all", not check_surface([grid], cfg), str([r.message for r in check_surface([grid], cfg)]))
    fine = mesh("FineGrid", [(x * 1e-4, y * 1e-4, 0) for y in range(4) for x in range(4)],
                [(y * 4 + x, y * 4 + x + 1, y * 4 + x + 5, y * 4 + x + 4) for y in range(3) for x in range(3)])
    check("0.1 mm faces (a dense scan): neighbours closer than weld_distance still don't z-fight", not notes(fine, "lying on another"))

    # 2: a piece passing through itself
    fold = mesh("Fold", [(0, 0, 0), (2, 0, 0), (2, 1, 0), (0, 1, 0), (2, 0, 1), (2, 1, 1), (1, 1, -1), (1, 0, -1)],
                [(0, 1, 2, 3), (1, 4, 5, 2), (4, 7, 6, 5)])
    found = notes(fold, "passing through")
    check("a strip folded back through itself: self-intersection", len(found) == 1 and "has 2 face(s)" in found[0].message,
          str([r.message for r in check_surface([fold], cfg)]))
    kit = mesh("Kitbash", *join(cube(), cube((1, 0.5, 0.3), 0.6)))
    check("two loose boxes through each other (kitbash): nothing at all", not check_surface([kit], cfg),
          str([r.message for r in check_surface([kit], cfg)]))
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=1)
    sphere = bpy.data.meshes.new("Sphere"); bm.to_mesh(sphere); bm.free()
    sphere = bpy.data.objects.new("Sphere", sphere); scene.collection.objects.link(sphere)
    check("a clean cube and a UV sphere: nothing at all", not check_surface([mesh("Cube", *cube()), sphere], cfg))
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=512, v_segments=256, radius=1)
    dense = bpy.data.meshes.new("Dense"); bm.to_mesh(dense); bm.free()
    dense = bpy.data.objects.new("Dense", dense); scene.collection.objects.link(dense)
    check("a 260k-triangle sphere: neighbours touching at a corner aren't self-intersection (BVH overlap reports some)",
          not notes(dense, "passing through"), str([r.message for r in check_surface([dense], cfg)]))

    # 3: T-junctions
    def tee(x=1.0):
        """A 1 x 2 quad on the left; on the right two 1 x 1 quads, not sewn on, their middle vertex at x."""
        return mesh("Tee", [(0, 0, 0), (1, 0, 0), (1, 2, 0), (0, 2, 0), (1, 0, 0), (2, 0, 0), (2, 1, 0), (x, 1, 0), (2, 2, 0), (1, 2, 0)],
                    [(0, 1, 2, 3), (4, 5, 6, 7), (7, 6, 8, 9)])
    t = tee()
    found = notes(t, "T-junction")
    check("a vertex resting on the other quad's edge: 1 T-junction", len(found) == 1 and "has 1 vertex" in found[0].message,
          str([r.message for r in check_surface([t], cfg)]))
    found[0].select()
    bpy.ops.object.mode_set(mode="OBJECT")
    check("... as INFO (real models keep many with no crack)", found[0].severity.name == "INFO")
    check("its select picks that vertex", [v.index for v in t.data.vertices if v.select] == [7],
          str([v.index for v in t.data.vertices if v.select]))
    sewn = mesh("Sewn", [(x, y, 0) for y in range(3) for x in range(3)], [(0, 1, 4, 3), (1, 2, 5, 4), (3, 4, 7, 6), (4, 5, 8, 7)])
    check("the same layout sewn: nothing", not notes(sewn, "T-junction"))
    check("the vertex 1 mm off the edge: nothing", not notes(tee(1.001), "T-junction"))
    upright = mesh("Upright", [(0, 0, 0), (1, 0, 0), (1, 2, 0), (0, 2, 0), (1, 0, 0), (1, 0, 1), (1, 1, 1), (1, 1, 0), (1, 2, 1), (1, 2, 0)],
                   [(0, 1, 2, 3), (4, 5, 6, 7), (7, 6, 8, 9)])
    check("the right quads standing at 90° (a part resting on another): nothing", not notes(upright, "T-junction"),
          str([r.message for r in check_surface([upright], cfg)]))
    seam = mesh("Seam", [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (1, 0.00005, 0), (2, 0, 0), (2, 1, 0), (1, 1, 0)],
                [(0, 1, 2, 3), (4, 5, 6, 7)])
    check("a seam vertex 0.05 mm from the corner (a Merge by Distance, not a T-junction): nothing", not notes(seam, "T-junction"))

    # 4: tiny pieces, and their Fix
    def crumb(at, r):
        return [(at, 0, 0), (at + r, 0, 0), (at, r, 0)], [(0, 1, 2)]
    crumbs = mesh("Crumbs", *join(cube(), crumb(3, 0.0004)))
    found = notes(crumbs, "min_piece_size")
    check("a 0.5 mm fragment by a cube: 1 tiny piece, with a Fix", len(found) == 1 and "has 1 face(s)" in found[0].message
          and found[0].fix is not None, str([r.message for r in found]))
    found[0].fix()
    check("Fix deletes it and leaves the cube whole", len(crumbs.data.polygons) == 6 and len(crumbs.data.vertices) == 8
          and not notes(crumbs, "min_piece_size"), f"{len(crumbs.data.polygons)} faces")
    late = mesh("LateMirror", *join(cube(), crumb(3, 0.0004)))
    fix = notes(late, "min_piece_size")[0].fix
    late.modifiers.new("Mirror", "MIRROR")
    check("a modifier added after the check: Fix touches nothing (the indices aren't obj.data's)",
          fix() is None and len(late.data.polygons) == 7, f"{len(late.data.polygons)} faces")
    gone = mesh("Gone", *join(cube(), crumb(3, 0.0004)))
    fix = notes(gone, "min_piece_size")[0].fix
    gone.data.clear_geometry()
    check("every face gone since the check: Fix does nothing, no error", fix() is None)
    check("a 1 cm bolt doesn't", not notes(mesh("Bolt", *join(cube(), cube((3, 0, 0), 0.005))), "min_piece_size"))
    check("an object that is all one tiny piece doesn't (check_size's)", not notes(mesh("Speck", *cube(r=0.0002)), "min_piece_size"))
    scaled = mesh("Scaled", *join(cube(), crumb(3, 0.0016)))
    check("a 2 mm fragment passes at scale 1", not notes(scaled, "min_piece_size"))
    scaled.scale = (0.1, 0.1, 0.1)
    bpy.context.view_layer.update()
    check("... and is tiny at scale 0.1 (world size)", len(notes(scaled, "min_piece_size")) == 1)

    # 5: the mesh that exports
    plank = mesh("Planks", *cube(r=0.5))
    plank.data.transform(((1, 0, 0, 0), (0, 0.2, 0, 0), (0, 0, 0.05, 0), (0, 0, 0, 1)))
    array = plank.modifiers.new("Array", "ARRAY")
    array.count, array.relative_offset_displace = 3, (0.5, 0, 0)
    found = notes(plank, "lying on another")
    check("an Array overlapping planks: z-fighting on the exported mesh, no select or Fix",
          len(found) == 1 and found[0].select is None and found[0].fix is None, str([r.message for r in check_surface([plank], cfg)]))
    check("without modifiers the warning selects", notes(near, "lying on another")[0].select is not None)
    # The Fold's last two vertices start 3 m up (nothing crosses) and a bone pulls them through the strip
    rest = mesh("Posed", [(0, 0, 0), (2, 0, 0), (2, 1, 0), (0, 1, 0), (2, 0, 1), (2, 1, 1), (1, 1, 3), (1, 0, 3)],
                [(0, 1, 2, 3), (1, 4, 5, 2), (4, 7, 6, 5)])
    rest.vertex_groups.new(name="Pull").add([6, 7], 1.0, "REPLACE")
    rig = bpy.data.objects.new("Rig", bpy.data.armatures.new("Rig")); scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    bone = rig.data.edit_bones.new("Pull"); bone.head, bone.tail = (1, 0, 3), (1, 0, 4)
    bpy.ops.object.mode_set(mode="OBJECT")
    rest.modifiers.new("Armature", "ARMATURE").object = rig
    rig.pose.bones["Pull"].location = (0, -4, 0)  # the bone's Y is world Z
    bpy.context.view_layer.update()
    posed_z = rest.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.vertices[6].co.z
    check("a pose folding the mesh through itself: nothing (the rest mesh exports)",
          posed_z < 0 and not notes(rest, "passing through"), f"posed z {posed_z:.2f} {[r.message for r in check_surface([rest], cfg)]}")

    # 6: switch, step, and speed
    off = dict(cfg, geometry=dict(cfg["geometry"], check_surface=False))
    check("geometry.check_surface false: nothing", not check_surface([near, fold, t], off))
    check("check_surface is in Mesh integrity", "check_surface" in STEPS[1][2])
except Exception:
    say("EXCEPTION\n" + traceback.format_exc())
say("DONE")
out.close()

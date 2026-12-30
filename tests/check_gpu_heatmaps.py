"""Phase 6: heatmaps drawn as a GPU overlay, without touching the mesh. Headless, gpu can't build a batch:
these read what would be drawn; the drawing itself is checked with the UI (see the ROADMAP)."""
import sys, os, math, traceback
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
    from blender_asset_validator.operations import heatmap
    bav.register()
    scene = bpy.context.scene
    AV = bpy.ops.asset_validator

    def mk(name, build):
        bm = bmesh.new(); build(bm)
        me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
        o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
        return o

    def select(*objs):
        bpy.ops.object.select_all(action="DESELECT")
        for o in objs: o.select_set(True)
        bpy.context.view_layer.objects.active = objs[0]

    def warped_grid(bm):
        bmesh.ops.create_grid(bm, x_segments=2, y_segments=1, size=1.0)
        max(bm.verts, key=lambda v: v.co.x + v.co.y).co.z = 0.6
        bm.faces.new([bm.verts.new(p) for p in ((3, 0, 0), (4, 0, 0), (3, 0.5, 0))])

    def entry(o): return heatmap._SHOWN.get(o.session_uid)

    # 1. the mesh and the viewport are left alone
    hm = mk("Heat", warped_grid)
    attrs, active = len(hm.data.color_attributes), hm.data.color_attributes.active_color_name
    select(hm)
    check("operator FINISHED", AV.show_heatmap(metric="WARP") == {"FINISHED"})
    check("no color attribute added, the active one unchanged",
          len(hm.data.color_attributes) == attrs and hm.data.color_attributes.active_color_name == active)

    # 2. what's drawn: 3 corners per triangle, each triangle in its face's color
    hm.data.calc_loop_triangles()
    tris = len(hm.data.loop_triangles)
    e = entry(hm)
    check("3 corners per triangle", e is not None and len(e["pos"]) == len(e["color"]) == 3 * tris, f"{tris} triangles")
    faces = [tuple(round(c, 2) for c in rgb) for rgb in heatmap.shown_colors(hm)]
    check("warped quad red, flat quad blue, triangle gray",
          sorted(faces[:2]) == [(0.0, 0.2, 1.0), (1.0, 0.1, 0.0)] and faces[2] == (0.5, 0.5, 0.5), str(faces))
    poly = [t.polygon_index for t in hm.data.loop_triangles]
    check("each triangle drawn in its face's color, at 80 %",
          all(np.allclose(e["color"][3 * i + k, :3], heatmap.shown_colors(hm)[p]) and math.isclose(e["color"][3 * i + k, 3], 0.8, abs_tol=1e-6)
              for i, p in enumerate(poly) for k in range(3)))
    lift = np.abs(e["pos"] - np.array([hm.data.vertices[v].co for t in hm.data.loop_triangles for v in t.vertices])).max()
    check("drawn on the surface, lifted under a thousandth of its size", 0 < lift < 1e-3 * 4.6, f"{lift:.2e}")

    # 3. modifiers: a posed Armature is followed, a Subdivision is drawn on the cage and said
    rig = bpy.data.objects.new("Rig", bpy.data.armatures.new("Rig")); scene.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig; bpy.ops.object.mode_set(mode="EDIT")
    bone = rig.data.edit_bones.new("B"); bone.head, bone.tail = (0, 0, 0), (0, 0, 1)
    bpy.ops.object.mode_set(mode="OBJECT")
    posed = mk("Posed", lambda bm: bmesh.ops.create_cube(bm, size=1))
    posed.vertex_groups.new(name="B").add(list(range(8)), 1.0, "REPLACE")
    posed.modifiers.new("Armature", "ARMATURE").object = rig
    rig.pose.bones["B"].location = (0, 2, 0)  # the bone's Y is the world's Z here: the cube moves up 2
    bpy.context.view_layer.update()
    heatmap.show_heatmap(posed, "WARP", {})
    check("Armature: drawn where the pose puts it", entry(posed) and float(entry(posed)["pos"][:, 2].min()) > 1.4,
          f"lowest z {float(entry(posed)['pos'][:, 2].min()):.2f}" if entry(posed) else "")
    rig.pose.bones["B"].location = (0, 3, 0); bpy.context.view_layer.update()
    check("Armature: another pose removes it", entry(posed) is None)
    heatmap.show_heatmap(posed, "WARP", {})
    sub = mk("Sub", lambda bm: bmesh.ops.create_cube(bm, size=1))
    sub.modifiers.new("Subdivision", "SUBSURF")
    note = heatmap.show_heatmap(sub, "WARP", {})
    check("Subdivision: drawn on the cage, and said", len(entry(sub)["pos"]) == 36 and "before its modifiers" in note, note)

    # 4. moving keeps it, editing drops it
    hm.location.x += 3; bpy.context.view_layer.update()
    check("moved: still shown", entry(hm) is not None)
    hm.data.vertices[0].co.z += 0.1; hm.data.update(); bpy.context.view_layer.update()
    check("a vertex edited: gone", entry(hm) is None)

    # review: renamed, a metric that reads the transform, a LOD's asset edited, Edit Mode
    ren = mk("Ren", lambda bm: bmesh.ops.create_cube(bm, size=1))
    heatmap.show_heatmap(ren, "WARP", {}); ren.name = "Ren_old"
    taker = mk("Ren", lambda bm: bmesh.ops.create_cube(bm, size=1))
    bpy.context.view_layer.update()
    check("renamed: kept on it, not on the object that took its name",
          heatmap.shown_colors(ren) is not None and heatmap.shown_colors(taker) is None
          and heatmap._object_of(ren.session_uid, heatmap._SHOWN[ren.session_uid]) == ren)
    cfg = {"uv": {"texture_size": 1024, "texel_density": 512}}
    td = mk("Td", lambda bm: bmesh.ops.create_cube(bm, size=1))
    td.data.uv_layers.new()
    heatmap.show_heatmap(td, "TEXEL_DENSITY", cfg); td.scale = (2, 2, 2); bpy.context.view_layer.update()
    check("Texel Density: scaling removes it (the density changed)", heatmap.shown_colors(td) is None)
    asset = mk("Pillar", lambda bm: bmesh.ops.create_cube(bm, size=1))
    lod1 = mk("Pillar_LOD1", lambda bm: bmesh.ops.create_cube(bm, size=1))
    heatmap.show_heatmap(lod1, "LOD_ERROR", {}); bpy.context.view_layer.update()
    shown_lod = heatmap.shown_colors(lod1) is not None
    asset.data.vertices[0].co.z += 0.2; asset.data.update(); bpy.context.view_layer.update()
    check("LOD Error: editing its asset removes it", shown_lod and heatmap.shown_colors(lod1) is None)
    select(ren); heatmap.show_heatmap(ren, "WARP", {})
    bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.object.mode_set(mode="OBJECT"); bpy.context.view_layer.update()
    check("Edit Mode, even without an edit, removes it (as the README says)", heatmap.shown_colors(ren) is None)
    heatmap.show_heatmap(ren, "WARP", {})

    # 5. Clear, an old AV_heat, and the export
    select(hm); AV.show_heatmap(metric="WARP")
    old = mk("Old", lambda bm: bmesh.ops.create_cube(bm, size=1))
    old.data.color_attributes.new(heatmap.HEAT, "FLOAT_COLOR", "CORNER")
    check("Clear: removes every heatmap and an old AV_heat", AV.clear_heatmap() == {"FINISHED"}
          and not heatmap._SHOWN and heatmap.HEAT not in old.data.color_attributes, str(list(heatmap._SHOWN)))
    old.data.color_attributes.new(heatmap.HEAT, "FLOAT_COLOR", "CORNER")
    select(old); AV.show_heatmap(metric="WARP")
    check("strip_old_heatmap: the attribute goes, the overlay stays",
          heatmap.strip_old_heatmap(old) and heatmap.HEAT not in old.data.color_attributes and entry(old) is not None)
except Exception:
    say("EXCEPTION\n" + traceback.format_exc())
say("DONE")
out.close()

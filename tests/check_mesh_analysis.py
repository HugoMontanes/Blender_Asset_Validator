"""Phase 3: the Mesh Analysis button turns on Blender's own overlay instead of reimplementing it.
Headless there is no 3D view, so the overlay itself is checked with the interface (see the ROADMAP)."""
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
    bav.register()
    scene = bpy.context.scene
    statvis = scene.tool_settings.statvis

    def call(analysis):
        try:
            return bpy.ops.asset_validator.mesh_analysis(analysis=analysis)
        except RuntimeError as e:
            return str(e)

    bpy.ops.mesh.primitive_cube_add()
    cube = bpy.context.active_object
    bpy.ops.mesh.primitive_uv_sphere_add(location=(3, 0, 0))
    sphere = bpy.context.active_object
    empty = bpy.data.objects.new("Holder", None); scene.collection.objects.link(empty)
    for o in scene.objects:
        o.select_set(o in (cube, sphere, empty))
    bpy.context.view_layer.objects.active = empty  # an empty active: a mesh must take its place
    result = call("THICKNESS")
    check("Object Mode: every selected mesh goes to Edit Mode, with the analysis set",
          result == {"FINISHED"} and bpy.context.mode == "EDIT_MESH" and statvis.type == "THICKNESS"
          and cube.mode == sphere.mode == "EDIT", f"{result} {bpy.context.mode} {statvis.type}")
    result = call("INTERSECT")
    check("in Edit Mode: only the analysis changes", result == {"FINISHED"} and bpy.context.mode == "EDIT_MESH"
          and statvis.type == "INTERSECT", f"{result} {statvis.type}")
    check("Off: back to Object Mode (where Check Step works), the analysis kept", call("OFF") == {"FINISHED"}
          and statvis.type == "INTERSECT" and bpy.context.mode == "OBJECT", bpy.context.mode)
    check("Off in Object Mode: nothing to leave", call("OFF") == {"FINISHED"} and bpy.context.mode == "OBJECT")

    # invalid mesh data crashes Blender entering Edit Mode; duplicate faces stand in for it (see check_validation)
    dup_mesh = bpy.data.meshes.new("DupFaces")
    dup_mesh.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0)], [], [(0, 1, 2, 3), (1, 2, 3, 0)])
    dup = bpy.data.objects.new("DupFaces", dup_mesh); scene.collection.objects.link(dup)
    for o in scene.objects:
        o.select_set(o == dup)
    bpy.context.view_layer.objects.active = dup
    result = call("DISTORT")
    check("an invalid mesh is repaired before Edit Mode", result == {"FINISHED"} and len(dup_mesh.polygons) == 1
          and bpy.context.mode == "EDIT_MESH", f"{result} {len(dup_mesh.polygons)}")
    bpy.ops.object.mode_set(mode="OBJECT")

    path = os.path.join(OUT_DIR, "check_mesh_analysis_lib.blend")
    lib_mesh = bpy.data.meshes.new("LinkedBox"); lib_mesh.from_pydata([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [], [(0, 1, 2)])
    bpy.data.libraries.write(path, {lib_mesh})
    with bpy.data.libraries.load(path, link=True) as (src, dst):
        dst.meshes = ["LinkedBox"]
    linked = bpy.data.objects.new("Linked", dst.meshes[0]); scene.collection.objects.link(linked)
    for o in scene.objects:
        o.select_set(o == linked)
    bpy.context.view_layer.objects.active = linked
    result = call("SHARP")
    check("a linked mesh: a clear error, no traceback, still in Object Mode",
          "Edit Mode" in str(result) and "Traceback" not in str(result) and bpy.context.mode == "OBJECT", str(result))
    for o in scene.objects:
        o.select_set(o == empty)
    bpy.context.view_layer.objects.active = empty
    statvis.type = "INTERSECT"
    result = call("DISTORT")
    check("no mesh selected: refused, still in Object Mode, the analysis untouched", "Select at least one mesh" in str(result)
          and bpy.context.mode == "OBJECT" and statvis.type == "INTERSECT", str(result))
except Exception:
    say("EXCEPTION\n" + traceback.format_exc())
say("DONE")
out.close()

"""Records a demo video of the add-on driving itself over demo/Showroom.blend (build it first with build_showroom.py).
Leave the Blender window alone while it records; frames come from Blender's own framebuffer.
    1. blender --factory-startup demo/Showroom.blend --python demo/record_demo.py      (records demo/video/frames)
    2. blender -b --factory-startup --python demo/record_demo.py                        (makes demo/video/asset_validator_demo.mp4)"""
import math
import os
import shutil
import sys

import bpy
from mathutils import Euler, Quaternion, Vector

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VIDEO = os.path.join(REPO, "demo", "video")
FRAMES = os.path.join(VIDEO, "frames")
FPS = 12


def sec(s):
    return int(s * FPS)


# ---------------------------------------------------------------- assembly (background)
def assemble():
    files = sorted(f for f in os.listdir(FRAMES) if f.endswith(".png"))
    scene = bpy.context.scene
    se = scene.sequence_editor_create()
    strips = se.strips if hasattr(se, "strips") else se.sequences  # an empty collection is falsy
    strip = strips.new_image("frames", os.path.join(FRAMES, files[0]), 1, 1)
    for f in files[1:]:
        strip.elements.append(f)
    r = scene.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = 1920, 1008, 100  # h264 needs even sizes
    r.fps, scene.frame_start, scene.frame_end = FPS, 1, len(files)
    if hasattr(r.image_settings, "media_type"):  # Blender 5: video is its own media type
        r.image_settings.media_type = "VIDEO"
    r.image_settings.file_format = "FFMPEG"
    r.ffmpeg.format, r.ffmpeg.codec, r.ffmpeg.constant_rate_factor = "MPEG4", "H264", "HIGH"
    r.filepath = os.path.join(VIDEO, "asset_validator_demo.mp4")
    r.use_file_extension = False
    bpy.ops.render.render(animation=True)
    print(f"Wrote {r.filepath}: {len(files)} frames, {len(files) / FPS:.0f} s")


# ---------------------------------------------------------------- recording (GUI)
caption = {"title": "", "text": ""}


def draw_caption():
    import blf
    import gpu
    from gpu_extras.batch import batch_for_shader
    if not caption["title"]:
        return
    x, y, w, h = 30, 40, 900, 110 if caption["text"] else 70
    shader = gpu.shader.from_builtin("UNIFORM_COLOR")
    gpu.state.blend_set("ALPHA")
    batch = batch_for_shader(shader, "TRIS", {"pos": [(x, y), (x + w, y), (x + w, y + h), (x, y + h)]}, indices=[(0, 1, 2), (0, 2, 3)])
    shader.uniform_float("color", (0.05, 0.05, 0.06, 0.78))
    batch.draw(shader)
    gpu.state.blend_set("NONE")
    blf.size(0, 34)
    blf.color(0, 1.0, 0.78, 0.35, 1.0)
    blf.position(0, x + 20, y + h - 48, 0)
    blf.draw(0, caption["title"])
    blf.size(0, 22)
    blf.color(0, 0.92, 0.92, 0.92, 1.0)
    blf.position(0, x + 20, y + 22, 0)
    blf.draw(0, caption["text"])


def view3d():
    win = bpy.context.window_manager.windows[0]
    area = max((a for a in win.screen.areas if a.type == "VIEW_3D"), key=lambda a: a.width * a.height)
    return win, area, next(r for r in area.regions if r.type == "WINDOW")


def run(idname, invoke=False, **props):
    win, area, region = view3d()
    module, name = idname.split(".")
    with bpy.context.temp_override(window=win, area=area, region=region):
        getattr(getattr(bpy.ops, module), name)("INVOKE_DEFAULT" if invoke else "EXEC_DEFAULT", **props)


def busy():
    win = bpy.context.window_manager.windows[0]
    return any(op.bl_idname.startswith("ASSET_VALIDATOR") for op in getattr(win, "modal_operators", ()))


def select(*names):
    for obj in bpy.context.view_layer.objects:
        obj.select_set(obj.name in names)
    bpy.context.view_layer.objects.active = bpy.data.objects[names[0]] if names else None


def framing(collection_name, tilt=55, zoom=1.0, only=()):
    objs = [o for o in bpy.data.collections[collection_name].all_objects
            if o.type in ("MESH", "FONT") and o.visible_get() and (not only or o.name in only)]
    corners = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    lo = Vector([min(c[i] for c in corners) for i in range(3)])
    hi = Vector([max(c[i] for c in corners) for i in range(3)])
    size = max(hi.x - lo.x, (hi.y - lo.y) * 1.6)
    dist = size * 0.95 * zoom
    center = (lo + hi) / 2 + Vector((dist * 0.12, 0, 0))  # the sidebar covers the right of the view
    return center, dist, Euler((math.radians(tilt), 0, 0)).to_quaternion()


def fly(target, seconds=1.6):
    """Moves the viewport to target = (center, distance, rotation), smoothstepped, one yield per frame."""
    r3d = view3d()[1].spaces.active.region_3d
    start = (r3d.view_location.copy(), r3d.view_distance, r3d.view_rotation.copy())
    n = max(1, sec(seconds))
    for i in range(1, n + 1):
        t = i / n
        t = t * t * (3 - 2 * t)
        r3d.view_location = start[0].lerp(target[0], t)
        r3d.view_distance = start[1] + (target[1] - start[1]) * t
        r3d.view_rotation = start[2].slerp(target[2], t)
        yield


def orbit(degrees, seconds):
    """Turns the view around the vertical axis through its center, one yield per frame."""
    r3d = view3d()[1].spaces.active.region_3d
    start, n = r3d.view_rotation.copy(), max(1, sec(seconds))
    for i in range(1, n + 1):
        r3d.view_rotation = Quaternion((0, 0, 1), math.radians(degrees) * i / n) @ start
        yield


def hold(seconds):
    for _ in range(sec(seconds)):
        yield


def wait_ops(max_seconds=120):
    yield  # the invoked operator starts on the next event loop pass
    for _ in range(sec(max_seconds)):
        if not busy():
            break
        yield


def say(title, text=""):
    caption["title"], caption["text"] = title, text


def checker_on(material_name):
    """A UV grid on the material's base color, so Solid / Texture shading shows the UVs."""
    image = bpy.data.images.get("UVGrid") or bpy.data.images.new("UVGrid", 1024, 1024)
    image.generated_type = "UV_GRID"
    tree = bpy.data.materials[material_name].node_tree
    tex = tree.nodes.new("ShaderNodeTexImage")
    tex.image = image
    tree.links.new(tex.outputs["Color"], tree.nodes["Principled BSDF"].inputs["Base Color"])
    tree.nodes.active = tex


def tally(results):
    count = lambda sev: sum(1 for r in results if r.severity.value == sev)
    return f"{count('ERROR')} errors, {count('WARNING')} warnings"


def script():
    from blender_asset_validator.core.state import clear_results, get_results
    win, area, region = view3d()
    space = area.spaces.active
    shading, overlay = space.shading, space.overlay
    space.show_region_ui = True
    overlay.show_floor = overlay.show_axis_x = overlay.show_axis_y = False
    with bpy.context.temp_override(window=win, area=area):
        bpy.ops.screen.screen_full_area()
    yield
    win, area, region = view3d()
    space = area.spaces.active
    shading, overlay = space.shading, space.overlay
    space.region_3d.view_perspective = "PERSP"
    select()

    # Overview
    rows = [c.name for c in bpy.context.scene.collection.children]
    center, dist, rot = framing(rows[0])
    space.region_3d.view_location, space.region_3d.view_distance, space.region_3d.view_rotation = center + Vector((0, -20, 0)), dist * 1.7, rot
    say("Blender Asset Validator", "Pipeline checks, one-click fixes and game-ready tools for 3D artists")
    yield from hold(3.5)

    # Checks
    yield from fly(framing("01 Checks"), 2.0)
    checks = [o.name for o in bpy.data.collections["01 Checks"].objects if o.type in ("MESH", "EMPTY")]  # SOCKET_Orphan is an empty
    say(f"{len(checks) - 1} pipeline checks", "N-gons, flipped normals, non-manifold, UV overlaps, naming, polycount, texel density...")  # CrateClean: none
    yield from hold(2.5)
    select(*checks)
    yield from hold(0.8)
    say("Validate Asset", "Runs every check on the selection, step by step, without freezing the UI")
    clear_results()
    run("asset_validator.validate", invoke=True)
    yield from wait_ops()
    say("Validate Asset", f"{tally(get_results())}: each one selectable, most with a Fix button")
    yield from hold(4.5)
    say("Fix All", "Every automatic fix in one undo step")
    yield from hold(1.2)
    run("asset_validator.fix_all")
    yield from hold(0.6)
    run("asset_validator.validate", invoke=True)
    yield from wait_ops()
    say("Fix All", f"Re-validated: {tally(get_results())} left, the ones that need an artist's call")
    yield from hold(4.0)
    select()

    # Heatmaps
    yield from fly(framing("07 Heatmaps", zoom=0.8), 2.2)
    say("Quality heatmaps", "Blue is fine, red is over the check's limit")
    for name, metric in (("HeatWarp", "WARP"), ("HeatSlivers", "TRI_QUALITY"), ("HeatStretch", "UV_STRETCH")):
        select(name)
        run("asset_validator.show_heatmap", metric=metric)
        yield from hold(1.3)
    select()
    say("Quality heatmaps", "Quad warp, sliver triangles, UV stretch, texel density, LOD error")
    yield from hold(2.5)
    shading.color_type = "MATERIAL"

    # Hard surface
    checker_on("02 Hard Surface_Mat")
    shading.color_type = "TEXTURE"
    yield from fly(framing("02 Hard Surface", zoom=0.75), 2.2)
    say("Hard Surface Prep", "Sharp edges, seams, UVs, bevel and weighted normals in one click")
    yield from hold(1.5)
    select("SciFiCrate")
    run("asset_validator.hard_surface_prep", invoke=True)
    yield from wait_ops()
    select()
    yield from hold(2.5)
    say("Auto Unwrap", "Seams, unwrap and a pack at one texel density")
    select("Canister")
    yield from hold(0.6)
    run("asset_validator.auto_unwrap", invoke=True)
    yield from wait_ops()
    select()
    yield from hold(3.0)
    shading.color_type = "MATERIAL"

    # Topology
    overlay.show_wireframes = True
    yield from fly(framing("03 Topology", zoom=0.75), 2.2)
    say("Topology tools", "Clean Topology merges triangles into quads; Retopologize rebuilds a quad mesh")
    yield from hold(1.5)
    select("Blob")
    run("asset_validator.clean_topology", invoke=True)
    yield from wait_ops()
    select()
    yield from hold(3.0)
    yield from fly(framing("03 Topology", zoom=1.8, only=("FlowSphere", "FlowSphere_Fixed")), 1.6)
    say("Set Flow", "A loop left flat or sunken by a bevel or a cut: select it in Edit Mode...")
    select("FlowSphere")
    run("object.mode_set", mode="EDIT")  # the loop was saved selected
    yield from hold(2.5)
    run("asset_validator.set_flow")
    say("Set Flow", "...and it moves onto the curve the surface around it follows")
    yield from hold(2.5)
    run("object.mode_set", mode="OBJECT")
    select()
    yield from hold(1.5)

    # LODs
    yield from fly(framing("04 LODs", zoom=0.75), 2.2)
    say("Generate LODs", "Shape-preserving LODs, checked against their source for deviation")
    from blender_asset_validator.operations.lod import lods_of
    statue = bpy.data.objects["Statue"]
    slots = {lod.name: lod.location.copy() for lod in lods_of(statue)}  # the showroom's spots, side by side
    select("Statue")
    yield from hold(1.0)
    run("asset_validator.generate_lods")
    for lod in lods_of(statue):  # regenerated on top of the Statue, as the engine wants them: back in line to be seen
        lod.location = slots.get(lod.name, lod.location)
        lod.hide_set(False)
    select()
    yield from hold(4.0)
    overlay.show_wireframes = False

    # Bake
    low = bpy.data.objects["Turret"]
    low.material_slots[0].material = low.material_slots[0].material.copy()  # the high-poly preview shares it
    tree = low.material_slots[0].material.node_tree
    normal_in = tree.nodes["Principled BSDF"].inputs["Normal"]
    normal_map = normal_in.links[0].from_node
    tree.links.remove(normal_in.links[0])
    overlay.show_wireframes = True
    yield from fly(framing("05 Bake", tilt=62, zoom=1.6, only=("Turret", "TurretPreview")), 2.2)
    say("Normal map bake", "Low-poly asset (left) and its high-poly: bevels and subdivision")
    yield from hold(3.0)
    overlay.show_wireframes = False
    shading.type = "MATERIAL"
    say("Normal map bake", "Without a normal map the low-poly's edges read hard and faceted")
    yield from hold(2.5)
    say("Bake Normals", "Cycles bakes the hidden Turret_high onto the low-poly: cage and ray distance measured")
    select("Turret")
    yield from hold(1.0)
    run("asset_validator.bake_normals")
    tree.links.new(normal_map.outputs["Normal"], normal_in)
    select()
    say("Bake Normals", "With the baked normal map: high-poly shading at low-poly cost")
    yield from orbit(25, 3.0)
    # Close-up on the rim and the block's corner, where the high-poly's bevels are: off / on, same framing
    close = low.matrix_world @ Vector((0.1, -0.25, 0.45))
    yield from fly((close, 1.3, Euler((math.radians(62), 0, math.radians(20))).to_quaternion()), 2.0)
    for _ in range(2):
        tree.links.remove(normal_in.links[0])
        say("Close-up: normal map OFF", "The low-poly's real geometry: hard 90 degree edges")
        yield from hold(1.8)
        tree.links.new(normal_map.outputs["Normal"], normal_in)
        say("Close-up: normal map ON", "The high-poly's bevels, baked: the edges catch the light")
        yield from hold(1.8)
    yield from orbit(-30, 3.0)
    say("")  # its caption is about Material Preview
    shading.type = "SOLID"

    # Export
    yield from fly(framing("06 Export", zoom=0.75), 2.2)
    say("Engine-ready export", "Unreal / Unity / Godot naming: LODs, UCX collision and sockets travel together")
    yield from hold(4.5)

    # Outro
    center, dist, rot = framing("01 Checks")
    yield from fly((center + Vector((0, -20, 0)), dist * 1.7, rot), 2.5)
    say("Blender Asset Validator", "Work in progress: a Tech Art pipeline tool")
    yield from hold(3.5)


def record():
    sys.path.insert(0, REPO)
    import blender_asset_validator as bav
    bav.register()
    shutil.rmtree(FRAMES, ignore_errors=True)
    os.makedirs(FRAMES)
    bpy.types.SpaceView3D.draw_handler_add(draw_caption, (), "WINDOW", "POST_PIXEL")
    steps, count = script(), [0]

    def tick():
        try:
            next(steps)
        except Exception as e:  # StopIteration is the end; anything else must not leave Blender open, stuck
            if not isinstance(e, StopIteration):
                import traceback
                with open(os.path.join(VIDEO, "error.txt"), "w", encoding="utf-8") as f:
                    f.write(traceback.format_exc())
            bpy.ops.wm.quit_blender()
            return None
        win, area, _ = view3d()
        try:  # read-only until the sidebar has drawn once, and reset by Toggle Maximize Area
            next(r for r in area.regions if r.type == "UI").active_panel_category = "Asset Validator"
        except (AttributeError, StopIteration):
            pass
        area.tag_redraw()
        with bpy.context.temp_override(window=win, area=area):
            bpy.ops.screen.screenshot(filepath=os.path.join(FRAMES, f"{count[0]:05d}.png"))
        count[0] += 1
        return 0.01

    bpy.app.timers.register(tick, first_interval=2.0)


assemble() if bpy.app.background else record()

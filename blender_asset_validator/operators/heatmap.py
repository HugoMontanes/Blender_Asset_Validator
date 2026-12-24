import bpy

from . import ObjectModeOnly
from ..core.engine import load_config
from ..core.mesh_utils import repair_invalid
from ..operations.heatmap import METRICS, clear_heatmap, show_heatmap


def _view3d_spaces(context):
    return [area.spaces.active for area in (context.screen.areas if context.screen else ()) if area.type == "VIEW_3D"]  # no screen headless


class ASSET_VALIDATOR_OT_show_heatmap(ObjectModeOnly, bpy.types.Operator):
    bl_idname = "asset_validator.show_heatmap"
    bl_label = "Heatmap"
    bl_description = "Color the faces of the selected meshes by a quality metric (blue fine, red bad, gray not applicable)"
    bl_options = {"REGISTER", "UNDO"}

    metric: bpy.props.EnumProperty(items=[(key, label, desc) for key, (label, desc, _) in METRICS.items()])

    def execute(self, context):
        objects = [obj for obj in context.selected_objects if obj.type == "MESH"]
        if not objects:
            self.report({"ERROR"}, "Select at least one mesh object first")
            return {"CANCELLED"}
        config = load_config()
        for mesh_owner in {obj.data: obj for obj in objects}.values():  # linked duplicates: once per mesh
            show_heatmap(mesh_owner, self.metric, config)
        for space in _view3d_spaces(context):
            space.shading.type = "SOLID"
            space.shading.color_type = "VERTEX"  # shown as "Attribute" in the UI
        self.report({"INFO"}, f"{METRICS[self.metric][0]}: blue fine, red bad, gray not applicable")
        return {"FINISHED"}


class ASSET_VALIDATOR_OT_mesh_analysis(bpy.types.Operator):
    bl_idname = "asset_validator.mesh_analysis"
    bl_label = "Mesh Analysis"
    bl_description = ("Blender's Mesh Analysis overlay on the selected meshes, in Edit Mode (the only mode it draws in): "
                      "thin walls, self-intersections, warped faces, sharp edges or overhangs, red where it's worst")
    bl_options = {"REGISTER", "UNDO"}

    analysis: bpy.props.EnumProperty(name="Analysis", items=[
        ("THICKNESS", "Thickness", "Walls thinner than the overlay's limit: they break in bakes and print through"),
        ("INTERSECT", "Intersect", "Faces cutting through other faces of the same mesh"),
        ("DISTORT", "Distortion", "Non-planar faces: they shade unevenly once triangulated"),
        ("SHARP", "Sharp", "Edges sharper than the limit"),
        ("OVERHANG", "Overhang", "Faces pointing down past the limit"),
        ("OFF", "Off", "Hide the overlay"),
    ])

    def execute(self, context):
        spaces = _view3d_spaces(context)
        if self.analysis == "OFF":
            for space in spaces:
                space.overlay.show_statvis = False
            if context.mode == "EDIT_MESH":
                bpy.ops.object.mode_set(mode="OBJECT")  # Check Step and Approve only work in Object Mode
            return {"FINISHED"}
        if context.mode != "EDIT_MESH":
            meshes = [obj for obj in context.selected_objects if obj.type == "MESH"]
            if not meshes:
                self.report({"ERROR"}, "Select at least one mesh object first")
                return {"CANCELLED"}
            repair_invalid(meshes, self)  # invalid mesh data crashes Blender entering Edit Mode
            if context.view_layer.objects.active not in meshes:
                context.view_layer.objects.active = meshes[0]
            try:
                bpy.ops.object.mode_set(mode="EDIT")  # every selected mesh enters with it
            except RuntimeError as e:  # a linked mesh, or another object held in Pose Mode
                self.report({"ERROR"}, f"Can't enter Edit Mode: {e}")
                return {"CANCELLED"}
            if context.mode != "EDIT_MESH":
                self.report({"ERROR"}, "Can't enter Edit Mode on the selected meshes (linked from another file?)")
                return {"CANCELLED"}
        context.scene.tool_settings.statvis.type = self.analysis
        for space in spaces:
            space.overlay.show_overlays = space.overlay.show_statvis = True
        self.report({"INFO"}, "Mesh Analysis: red is the worst; set the limits in Overlays > Mesh Analysis")
        return {"FINISHED"}


class ASSET_VALIDATOR_OT_clear_heatmap(ObjectModeOnly, bpy.types.Operator):
    bl_idname = "asset_validator.clear_heatmap"
    bl_label = "Clear Heatmap"
    bl_description = "Remove the heatmap colors from every mesh and go back to material colors"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        cleared = sum(clear_heatmap(obj) for obj in {o.data: o for o in context.scene.objects if o.type == "MESH"}.values())
        for space in _view3d_spaces(context):
            if space.shading.color_type == "VERTEX":
                space.shading.color_type = "MATERIAL"
        self.report({"INFO"}, f"Cleared {cleared} heatmap(s)")
        return {"FINISHED"}

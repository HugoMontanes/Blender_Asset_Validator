import bpy

from ..core.engine import load_config
from ..core.state import clear_results
from ..operations.pivot import set_pivot
from . import ObjectModeOnly
from .uvs import asset_meshes


class ASSET_VALIDATOR_OT_set_pivot(ObjectModeOnly, bpy.types.Operator):
    bl_idname = "asset_validator.set_pivot"
    bl_label = "Set Pivot"
    bl_description = (
        "Move each selected asset's origin to the centre of its base or to its corner, then place it at the "
        "world origin; its collisions, LODs, highs and sockets move with it"
    )
    bl_options = {"REGISTER", "UNDO"}

    where: bpy.props.EnumProperty(name="Pivot", items=[
        ("BASE", "Base Center", "The centre of the bottom of the bounding box: props, and pieces snapped by their middle"),
        ("CORNER", "Corner", "The -X -Y -Z corner of the bounding box: modular pieces snapped edge to edge on a grid"),
    ])

    def execute(self, context):
        config = load_config()
        targets = asset_meshes(context.selected_objects, config)
        if not targets:
            self.report({"ERROR"}, "Select an asset mesh: LODs and collision meshes follow their asset")
            return {"CANCELLED"}
        done, refused = [], []
        for obj in targets:  # one refused doesn't undo the others
            try:
                done.append(set_pivot(obj, self.where, config))
            except ValueError as e:
                refused.append(str(e))
        if not done:
            self.report({"ERROR"}, refused[0])
            return {"CANCELLED"}
        if refused:
            self.report({"WARNING"}, "Skipped: " + "; ".join(refused))
        clear_results()
        self.report({"INFO"}, "; ".join(done))
        return {"FINISHED"}

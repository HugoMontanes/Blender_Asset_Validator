import bpy

from ..core.engine import load_config
from ..core.state import clear_results
from ..operations.collision import generate_collision
from .uvs import asset_meshes


class ASSET_VALIDATOR_OT_generate_collision(bpy.types.Operator):
    bl_idname = "asset_validator.generate_collision"
    bl_label = "Generate Collision"
    bl_description = (
        "A collision mesh around each selected asset (Object Mode) or around the selected faces (Edit Mode), "
        "named the way the Engine reads collisions: UCX_ hull, UBX_ box, UCP_ capsule, USP_ sphere on Unreal"
    )
    bl_options = {"REGISTER", "UNDO"}

    shape: bpy.props.EnumProperty(name="Shape", items=[
        ("HULL", "Convex Hull", "The smallest convex shape around the vertices, up to collision.max_hull_verts"),
        ("BOX", "Box", "A box on the asset's local axes"),
        ("CAPSULE", "Capsule", "A capsule along the asset's longest local axis"),
        ("SPHERE", "Sphere", "A sphere around the vertices"),
    ])

    def execute(self, context):
        config = load_config()
        editing = context.mode == "EDIT_MESH"
        targets = asset_meshes([context.edit_object] if editing else context.selected_objects, config)
        try:
            if not targets:
                raise ValueError("Select an asset mesh: LODs and collision meshes get no collision of their own")
            if editing:
                bpy.ops.object.mode_set(mode="OBJECT")  # writes the edit mesh's selection into obj.data
                try:
                    faces = [p.index for p in targets[0].data.polygons if p.select]
                    if not faces:
                        raise ValueError("Select the faces to wrap first")
                    made = [generate_collision(targets[0], self.shape, config, faces)]
                finally:
                    bpy.ops.object.mode_set(mode="EDIT")
            else:  # one asset refused doesn't undo the others: a CANCELLED operator leaves no undo step for them
                made, refused = [], []
                for obj in targets:
                    try:
                        made.append(generate_collision(obj, self.shape, config))
                    except ValueError as e:
                        refused.append(str(e))
                if not made:
                    raise ValueError(refused[0])
                if refused:
                    self.report({"WARNING"}, "Skipped: " + "; ".join(refused))
        except ValueError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        clear_results()  # a new collision mesh changes what the collision checks see
        self.report({"INFO"}, "made " + ", ".join(f"{o.name} ({len(o.data.vertices)} vertices)" for o in made))
        return {"FINISHED"}

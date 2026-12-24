import bpy

from . import ObjectModeOnly, Steps
from ..core.engine import load_config
from ..core.mesh_utils import repair_invalid
from ..core.state import clear_results
from ..operations.collision import decompose_site, decompose_steps, generate_collision
from ..ui.redraw import redraw_view3d
from .uvs import asset_meshes


class ASSET_VALIDATOR_OT_decompose_collision(ObjectModeOnly, Steps, bpy.types.Operator):
    bl_idname = "asset_validator.decompose_collision"
    bl_label = "Decompose"
    bl_description = (
        "Split each selected asset into convex parts (CoACD) and make a collision hull of each, named for the "
        "Engine (UCX_<asset>_01, _02...): a concave asset collides along its shape. Runs in the background; Esc cancels"
    )
    bl_options = {"REGISTER", "UNDO"}

    def _begin(self, context) -> bool:
        self._config = load_config()
        self._objects = asset_meshes(context.selected_objects, self._config)
        if not self._objects:
            self.report({"ERROR"}, "Select an asset mesh: LODs and collision meshes get no collision of their own")
            return False
        try:
            self._site = decompose_site(self._config)
        except ValueError as e:  # the profile or the install: once, not once per asset
            self.report({"ERROR"}, str(e))
            return False
        repair_invalid(self._objects, self)
        self._made, self._failed = [], []
        return True

    def _work(self):
        for number, obj in enumerate(self._objects, 1):  # one refused or failed doesn't stop the others
            name, steps = obj.name, decompose_steps(obj, self._config, self._site)
            try:
                while True:
                    yield f"Decompose '{name}' ({number}/{len(self._objects)}): {next(steps)} — Esc to cancel"
            except StopIteration as end:
                self._made.append((name, end.value))
            except ValueError as e:
                self._failed.append(str(e))
            except OSError as e:  # no temp folder, the worker couldn't start, an antivirus holding its output
                self._failed.append(f"'{name}': {e}")
            finally:
                steps.close()

    def _finish(self, context):
        clear_results()  # new collision meshes change what the collision checks see
        redraw_view3d(context)
        done = "; ".join(f"'{name}': {len(parts)} part(s)" for name, parts in self._made)
        if self._cancelled:
            self.report({"WARNING"}, "Decompose cancelled" + (f", kept {done}" if done else ""))
        elif self._failed:
            self.report({"WARNING"} if self._made else {"ERROR"}, "; ".join(([done] if done else []) + self._failed))
        else:
            self.report({"INFO"}, done)
        return {"FINISHED"} if self._made else {"CANCELLED"}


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

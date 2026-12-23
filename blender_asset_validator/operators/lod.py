import bpy

from . import ObjectModeOnly
from ..core.engine import load_config
from ..core.mesh_utils import repair_invalid
from ..core.roles import LOD_MARKER
from ..operations.lod import STRAY, generate_lods, lods_of
from ..ui.redraw import redraw_view3d
from .uvs import asset_meshes


class ASSET_VALIDATOR_OT_generate_lods(ObjectModeOnly, bpy.types.Operator):
    bl_idname = "asset_validator.generate_lods"
    bl_label = "Generate LODs"
    bl_description = "Bake (or regenerate) shape-preserving LOD meshes of the selected objects (config 'lod')"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        config = load_config()
        objects = asset_meshes(context.selected_objects, config)  # not LODs, collision or high-poly meshes

        if not objects:
            self.report({"ERROR"}, "Select at least one asset mesh first")
            return {"CANCELLED"}
        repair_invalid(objects, self)

        created = generate_lods(objects, config)
        print("\n".join(created))

        lods = [lod for obj in objects for lod in lods_of(obj) if lod.get(LOD_MARKER)]  # not the hand-made ones
        strayed = [lod.name for lod in lods if STRAY in lod]
        notes = [line for line in created if not line.startswith("Generated")]  # skipped meshes, lost shape keys
        if strayed:
            notes.append(f"These stray from their source past lod.max_deviation, give them a higher ratio: {', '.join(strayed)}")
        if notes:
            self.report({"WARNING"}, " ".join([f"Generated {len(lods)} LOD object(s)."] + notes))
        elif lods:
            self.report({"INFO"}, f"Generated {len(lods)} LOD object(s)")
        else:
            self.report({"WARNING"}, "No LOD levels configured (config/default.json 'lod.levels')")

        redraw_view3d(context)
        return {"FINISHED"}

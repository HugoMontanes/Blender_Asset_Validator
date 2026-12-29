import os

import bmesh
import bpy

from . import ObjectModeOnly, Steps
from ..core.engine import load_config
from ..core.mesh_utils import repair_invalid
from ..core.roles import high_owner
from ..core.state import clear_results
from ..operations.topology import InstantMeshes, clean_topology, retopologize_steps, set_flow
from ..ui.redraw import redraw_view3d


def _selected_meshes(context):
    return [obj for obj in context.selected_objects if obj.type == "MESH"]


def instant_meshes_path(context) -> str:
    addon = context.preferences.addons.get(__package__.rpartition(".")[0])
    return addon.preferences.instant_meshes if addon else ""


class ASSET_VALIDATOR_OT_clean_topology(ObjectModeOnly, bpy.types.Operator):
    bl_idname = "asset_validator.clean_topology"
    bl_label = "Clean Topology"
    bl_description = (
        "Tris to quads, dissolve flat edge loops and relax the edge flow along the surface. "
        "Keeps shape, UVs, seams, sharp edges and materials. Works on LODs too"
    )
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        config = load_config()
        objects = _selected_meshes(context)
        if not objects:
            self.report({"ERROR"}, "Select at least one mesh object first")
            return {"CANCELLED"}
        repair_invalid(objects, self)

        cleaned, lines = set(), []
        for obj in objects:
            if obj.data in cleaned:
                continue  # linked duplicates share the mesh — clean it once
            cleaned.add(obj.data)
            lines.append(f"'{obj.name}': {clean_topology(obj, config)}")
        print("\n".join(lines))

        clear_results()  # the meshes changed under the old results
        redraw_view3d(context)
        self.report({"INFO"}, lines[0] if len(lines) == 1 else f"Cleaned {len(lines)} meshes — {'; '.join(lines)}")
        return {"FINISHED"}


def _name_as_low(new, high, config) -> str:
    """The retopo of a high is named after its low, so the two bake together; a note to add, '' for any other."""
    base = high_owner(high.name, config)
    if base is None:
        return ""  # <name>_Retopo, as named
    lows = (base, base + config.get("bake", {}).get("low_suffix", "_low"))
    taken = next((name for name in lows if name in bpy.data.objects), None)
    new.name = new.data.name = f"{base}_Retopo" if taken else base  # not <high>_Retopo: that's another high
    return f"; named '{new.name}': the name '{taken}' is taken" if taken else f"; the low of '{high.name}'"


class ASSET_VALIDATOR_OT_retopologize(ObjectModeOnly, Steps, bpy.types.Operator):
    bl_idname = "asset_validator.retopologize"
    bl_label = "Retopologize"
    bl_description = (
        "Build a new all-quads '<name>_Retopo' object whose edge flow follows the curvature (QuadriFlow), "
        "with materials, UVs and normals resampled from the original. The original is hidden. "
        "From a sculpt named '<asset>_high', the new object is its low, '<asset>', ready to bake. "
        "The remesher runs in its own process, part by part, with progress in the status bar; Esc cancels"
    )
    bl_options = {"REGISTER", "UNDO"}

    remesher: bpy.props.EnumProperty(
        name="Remesher",
        items=[("QUADRIFLOW", "QuadriFlow", "Blender's own, in a background Blender"),
               ("INSTANT_MESHES", "Instant Meshes", "The Instant Meshes executable set in the add-on's Preferences")],
    )
    ratio: bpy.props.FloatProperty(
        name="Triangle Ratio", description="Target triangle count as a fraction of the original",
        default=0.5, min=0.01, max=2.0,
    )
    triangles: bpy.props.IntProperty(
        name="Target Triangles", description="Triangles to aim for instead of the ratio; 0: the Triangle Ratio, "
                                             "up to the polycount budget (geometry.max_triangles)",
        default=0, min=0,
    )
    use_symmetry: bpy.props.BoolProperty(name="Symmetry", description="Mirror the result on X (QuadriFlow only)", default=False)

    # Modal (Steps): a car is thousands of loose parts and a QuadriFlow run each, in a worker process.
    # Esc closes _work, which frees the half-done object's data and kills the worker; finished objects stay

    def _begin(self, context) -> bool:
        self._objects = _selected_meshes(context)
        if not self._objects:
            self.report({"ERROR"}, "Select at least one mesh object first")
            return False
        self._path = instant_meshes_path(context) if self.remesher == "INSTANT_MESHES" else ""
        if self.remesher == "INSTANT_MESHES" and not os.path.isfile(self._path):
            self.report({"ERROR"}, "Set the Instant Meshes executable in Preferences > Add-ons > Asset Validator "
                                   "(download it from github.com/wjakob/instant-meshes)")
            return False
        repair_invalid(self._objects, self)
        self._created, self._notes, self._failed = [], [], []
        return True

    def _work(self):
        """Retopologizes the objects in turn, yielding a status line while the remesher runs."""
        config = load_config()
        merge_distance = config.get("optimization", {}).get("merge_distance", 0.0001)
        crease = config.get("topology", {}).get("feature_angle", 30.0)
        budget = config.get("geometry", {}).get("max_triangles", 0)
        for number, obj in enumerate(self._objects, 1):
            remesher = InstantMeshes(self._path, crease) if self._path else None
            steps = retopologize_steps(obj, self.ratio, self.use_symmetry, merge_distance, remesher, self.triangles, budget)
            try:
                while True:
                    done, total = next(steps)
                    step = f"part {done + 1} of {total}" if done < total else "rebuilding UVs and normals"
                    yield f"Retopologize '{obj.name}' ({number}/{len(self._objects)}): {step} — Esc to cancel"
            except StopIteration as end:
                new, note = end.value
                note += _name_as_low(new, obj, config)
                self._created.append(new)
                self._notes.append(f"'{obj.name}': {note}")
                obj.hide_set(True)
            except (RuntimeError, OSError) as e:  # OSError: temp folder full or unwritable
                self._failed.append(f"'{obj.name}': {str(e).strip().splitlines()[-1]}")
            finally:
                steps.close()

    def _finish(self, context):
        print("\n".join(self._notes + self._failed))

        if self._created:
            for obj in self._objects:
                obj.select_set(False)
            for new in self._created:
                new.select_set(True)
            context.view_layer.objects.active = self._created[0]

        clear_results()
        redraw_view3d(context)
        if self._cancelled:
            self.report({"WARNING"}, f"Retopologize cancelled — kept {len(self._created)} finished object(s)")
        elif self._failed:
            self.report({"WARNING"}, f"Retopologized {len(self._created)}, failed {len(self._failed)} — " + "; ".join(self._failed))
        else:
            self.report({"INFO"}, self._notes[0] if len(self._notes) == 1
                        else f"Created {len(self._created)} retopologized object(s) — {'; '.join(self._notes)}")
        return {"FINISHED"} if self._created else {"CANCELLED"}


class ASSET_VALIDATOR_OT_set_flow(bpy.types.Operator):
    bl_idname = "asset_validator.set_flow"
    bl_label = "Set Flow"
    bl_description = (
        "Edit Mode: move the selected edge loops onto the curve the surface around them follows "
        "(a loop left flat or sunken by a bevel, a cut or a collapse). Skips poles, borders, crossing loops "
        "and edges marked sharp"
    )
    bl_options = {"REGISTER", "UNDO"}

    tension: bpy.props.FloatProperty(
        name="Tension", description="How far off the straight line the loop bulges: 1 follows a circle through the neighbours, 0 the straight line",
        default=1.0, min=0.0, max=2.0,
    )
    iterations: bpy.props.IntProperty(
        name="Iterations", description="Repeat, for neighbouring loops selected together", default=1, min=1, max=50,
    )

    @classmethod
    def poll(cls, context):
        if context.mode == "EDIT_MESH":
            return True
        cls.poll_message_set("Select edge loops in Edit Mode first")
        return False

    def execute(self, context):
        totals = {}
        for obj in [o for o in context.objects_in_mode_unique_data if o.type == "MESH"]:
            bm = bmesh.from_edit_mesh(obj.data)
            if not any(e.select for e in bm.edges):
                continue
            for key, n in set_flow(bm, self.tension, self.iterations).items():
                totals[key] = totals.get(key, 0) + n
            bmesh.update_edit_mesh(obj.data)
        if not totals:
            self.report({"ERROR"}, "Select one or more edge loops first")
            return {"CANCELLED"}
        moved = totals.pop("moved")
        skipped = ", ".join(f"{n} {why}" for why, n in sorted(totals.items()))
        clear_results()
        redraw_view3d(context)
        self.report({"INFO"}, f"Set Flow: moved {moved} vertices" + (f", skipped {skipped}" if skipped else ""))
        return {"FINISHED"}

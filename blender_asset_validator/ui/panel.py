import blf
import bpy

from ..core.engine import get_validation_objects, load_config
from ..core.result import Severity
from ..core.state import get_results
from ..core.steps import STEPS, step_approved


_SEVERITY_ICON = {
    Severity.ERROR: "ERROR",
    Severity.WARNING: "QUESTION",
    Severity.INFO: "INFO",
}

# Tools that belong to a guided step (index into STEPS), drawn under its buttons, one list per row
_STEP_TOOLS = {
    0: [[("asset_validator.generate_collision", "MESH_ICOSPHERE", "shape"), ("asset_validator.decompose_collision", "MOD_EXPLODE")],
        [("asset_validator.set_pivot", "PIVOT_BOUNDBOX", "where")]],
    1: [[("asset_validator.mesh_analysis", "VIEWZOOM", "analysis")]],
    2: [[("asset_validator.clean_topology", "MOD_REMESH"), ("asset_validator.retopologize", "MESH_GRID")],
        [("asset_validator.set_flow", "CURVE_BEZCURVE")]],
    3: [[("asset_validator.hard_surface_prep", "MOD_BEVEL")],
        [("asset_validator.auto_unwrap", "UV"), ("asset_validator.set_texel_density", "TEXTURE")],
        [("asset_validator.map_to_trim", "UV_FACESEL")],
        [("asset_validator.make_high", "MOD_SUBSURF")],
        [("asset_validator.bake_normals", "IMAGE_DATA"), ("asset_validator.export_bake_pairs", "EXPORT")]],
    4: [[("asset_validator.generate_lods", "DUPLICATE")]],
    5: [[("asset_validator.export", "EXPORT")]],
}


_BUTTON_UNITS = {"select": 3.5, "fix": 3.0, "waive": 1.2}  # fixed widths, so the text gets the rest of its line
_MARGIN_UNITS = 4.0  # the tabs, panel padding and one box, fitted on 5.3 screenshots
_BOX_UNITS = 1.0  # each box nested inside that one


def wrap(text, width, measure, first_width=None):
    """Lines of whole words no wider than width (the first no wider than first_width); a lone word wider stays whole."""
    lines, line = [], ""
    for word in text.split():
        candidate = f"{line} {word}" if line else word
        if line and measure(candidate) > (first_width if first_width is not None and not lines else width):
            lines.append(line)
            line = word
        else:
            line = candidate
    return lines + [line] if line else lines


def text_measure(scale):
    """Width in px of a text in the interface font at this scale."""
    size = bpy.context.preferences.ui_styles[0].widget.points * scale

    def measure(s):
        blf.size(0, size)  # font 0 is shared: whatever drew last may have left another size on it
        return blf.dimensions(0, s)[0]
    return measure


class _Wrapper:
    """Draws labels wrapped to the region the panel is in, measured at each redraw."""
    # ponytail: re-measured every redraw (3 ms for 100 findings, 30 ms for 1,000); cache by (text, width) if big reports lag
    def __init__(self, context, nested=0):
        self.context, self.nested = context, nested
        self.unit = 20 * context.preferences.system.ui_scale
        self.width = context.region.width - (_MARGIN_UNITS + nested * _BOX_UNITS) * self.unit
        self.measure = text_measure(context.preferences.system.ui_scale)

    def inside_box(self):
        return _Wrapper(self.context, self.nested + 1)

    def lines(self, text, icon=False, button_units=0.0):
        width = self.width - (self.unit if icon else 0)  # every line of an icon's text is indented past it
        return wrap(text, width, self.measure, width - button_units * self.unit)

    def text_share(self, button_units):
        """The split factor that leaves button_units for the buttons on a row of the full width."""
        return max(0.3, 1 - button_units * self.unit / (self.width + self.unit))

    def label(self, layout, text, icon="NONE"):
        for i, line in enumerate(self.lines(text, icon != "NONE")):
            layout.label(text=line, icon=icon if i == 0 or icon == "NONE" else "BLANK1")


class ASSET_VALIDATOR_PT_main(bpy.types.Panel):
    bl_label = "Asset Validator"
    bl_idname = "ASSET_VALIDATOR_PT_main"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Asset Validator"

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        layout.prop(scene, "asset_validator_engine")
        layout.prop(scene, "asset_validator_preset")
        layout.prop(scene, "asset_validator_guided")
        try:
            config = load_config()
        except (OSError, ValueError) as e:  # usually a hand-edited asset_validator.json
            layout.label(text=f"Config error: {e}", icon="ERROR")
            return
        wrapper = _Wrapper(context)
        if scene.asset_validator_guided:
            _draw_guided(layout, scene, config, wrapper)
        else:
            _draw_all_at_once(layout, wrapper)


def _draw_all_at_once(layout, wrapper):
    results = get_results()

    col = layout.column(align=True)
    col.scale_y = 1.4
    col.operator("asset_validator.validate", icon="CHECKMARK")
    col.operator("asset_validator.fix_all", text="Fix All", icon="MOD_DECIM")

    layout.separator()
    lod_row = layout.row()
    lod_row.scale_y = 1.2
    lod_row.operator("asset_validator.generate_lods", icon="DUPLICATE")
    topo_row = layout.row(align=True)
    topo_row.operator("asset_validator.clean_topology", icon="MOD_REMESH")
    topo_row.operator("asset_validator.retopologize", icon="MESH_GRID")
    layout.operator("asset_validator.set_flow", icon="CURVE_BEZCURVE")
    layout.operator("asset_validator.hard_surface_prep", icon="MOD_BEVEL")
    uv_row = layout.row(align=True)
    uv_row.operator("asset_validator.auto_unwrap", icon="UV")
    uv_row.operator("asset_validator.set_texel_density", icon="TEXTURE")
    layout.operator("asset_validator.map_to_trim", icon="UV_FACESEL")
    collision_row = layout.row(align=True)
    collision_row.operator_menu_enum("asset_validator.generate_collision", "shape", icon="MESH_ICOSPHERE")
    collision_row.operator("asset_validator.decompose_collision", icon="MOD_EXPLODE")
    layout.operator_menu_enum("asset_validator.set_pivot", "where", icon="PIVOT_BOUNDBOX")
    layout.operator("asset_validator.make_high", icon="MOD_SUBSURF")
    bake_row = layout.row(align=True)
    bake_row.operator("asset_validator.bake_normals", icon="IMAGE_DATA")
    bake_row.operator("asset_validator.export_bake_pairs", icon="EXPORT")
    _draw_heatmap_row(layout)
    layout.operator_menu_enum("asset_validator.mesh_analysis", "analysis", icon="VIEWZOOM")

    if results is None:
        layout.separator()
        layout.label(text="Run Validate Asset to check this scene", icon="INFO")
        return

    errors = _draw_results(layout, results, wrapper)

    layout.separator()
    export_row = layout.row()
    export_row.enabled = not errors
    export_row.scale_y = 1.3
    export_row.operator("asset_validator.export", icon="EXPORT")

    if errors:
        layout.label(text="Fix errors to unlock export", icon="LOCKED")


def _draw_heatmap_row(layout):
    row = layout.row(align=True)
    row.operator_menu_enum("asset_validator.show_heatmap", "metric", text="Heatmap", icon="COLOR")
    row.operator("asset_validator.clear_heatmap", text="", icon="X")


def _draw_guided(layout, scene, config, wrapper):
    """Every step as a button (click one to start from it), then the current step's
    findings, fixes and tools, and Approve & Next."""
    current = scene.asset_validator_step
    objects = get_validation_objects(config)
    col = layout.column(align=True)
    for index, (label, _, _) in enumerate(STEPS):
        icon = "CHECKMARK" if step_approved(objects, index) else (
            "RADIOBUT_ON" if index == current else "RADIOBUT_OFF")
        op = col.operator("asset_validator.go_to_step", text=f"{index + 1}. {label}", icon=icon,
                          depress=index == current)
        op.index = index

    label, description, _ = STEPS[current]
    box = layout.box()
    box.label(text=f"Step {current + 1}: {label}", icon="PLAY")
    desc = box.column(align=True)
    desc.scale_y = 0.8
    wrapper.label(desc, description)

    row = box.row(align=True)
    row.scale_y = 1.3
    row.operator("asset_validator.validate", text="Check Step", icon="CHECKMARK")
    row.operator("asset_validator.fix_all", text="Fix Step", icon="MOD_DECIM")
    for tools in _STEP_TOOLS.get(current, []):
        tool_row = box.row(align=True)
        for idname, icon, *enum in tools:  # an enum property: a dropdown of its values
            if enum:
                tool_row.operator_menu_enum(idname, enum[0], icon=icon)
            else:
                tool_row.operator(idname, icon=icon)
    if current in (2, 3):  # topology and UV heatmaps
        _draw_heatmap_row(box)

    results = get_results()
    if results is None:
        box.label(text="Click Check Step to see this step's findings", icon="INFO")
        return
    errors = _draw_results(box, results, wrapper.inside_box())

    approve = box.row()
    approve.scale_y = 1.4
    approve.enabled = not errors
    last = current == len(STEPS) - 1
    approve.operator("asset_validator.approve_step", text="Approve" if last else "Approve & Next", icon="CHECKMARK")
    if errors:
        box.label(text="Fix this step's errors to approve it", icon="LOCKED")


def _draw_results(layout, results, wrapper) -> bool:
    """Summary line and the findings grouped by check; True if any is an error."""
    errors = [r for r in results if r.severity == Severity.ERROR]
    warnings = [r for r in results if r.severity == Severity.WARNING and r.waived is None]
    accepted = sum(1 for r in results if r.waived is not None)
    accepted_note = f", {accepted} accepted" if accepted else ""

    layout.separator()
    row = layout.row(align=True)
    row.alert = bool(errors)
    if errors:
        row.label(text=f"{len(errors)} error(s)  {len(warnings)} warning(s){accepted_note}", icon="ERROR")
    elif warnings:
        row.label(text=f"Passed  —  {len(warnings)} warning(s){accepted_note}", icon="QUESTION")
    else:
        row.label(text=f"All checks passed{accepted_note}", icon="CHECKMARK")

    if results:
        layout.separator()
        box = layout.box()
        col = box.column(align=True)

        current_check = None
        for idx, r in enumerate(results):
            if r.check_name != current_check:
                current_check = r.check_name
                sub = col.row()
                sub.label(text=r.check_name.upper(), icon="PREFERENCES")
                col.separator(factor=0.3)

            buttons = [b for b, shown in (("select", r.select is not None), ("fix", r.fix is not None),
                                          ("waive", r.severity == Severity.WARNING and bool(r.object_name))) if shown]
            units = sum(_BUTTON_UNITS[b] for b in buttons)
            for i, line in enumerate(wrapper.lines(r.message, True, units)):
                row = col.row()
                row.alert = r.severity == Severity.ERROR
                row.active = r.waived is None
                if i == 0 and buttons:  # a split, as a row shrinks fixed-width buttons next to a label
                    row = row.split(factor=wrapper.text_share(units))
                row.label(text=line, icon=_SEVERITY_ICON.get(r.severity, "DOT") if i == 0 else "BLANK1")
                if i == 0 and buttons:
                    _draw_buttons(row.row(), r, idx, buttons)

            hint = f"Accepted: {r.waived}" if r.waived is not None else r.fix_hint and f"→ {r.fix_hint}"
            if hint:
                hint_col = col.column(align=True)
                hint_col.scale_y = 0.7
                hint_col.active = r.waived is None
                wrapper.label(hint_col, hint, icon="BLANK1")

            col.separator(factor=0.5)

    return bool(errors)


def _draw_buttons(row, r, idx, buttons):
    look = {"select": ("asset_validator.select_result", "Show", "RESTRICT_SELECT_OFF"),
            "fix": ("asset_validator.fix_result", "Fix", "TOOL_SETTINGS"),
            "waive": ("asset_validator.waive_result", "", "CHECKBOX_HLT" if r.waived is not None else "CHECKBOX_DEHLT")}
    row.alignment = "RIGHT"  # keeps each button at its own width
    for b in buttons:
        sub = row.row(align=True)
        sub.ui_units_x = _BUTTON_UNITS[b]
        idname, text, icon = look[b]
        sub.operator(idname, text=text, icon=icon).result_index = idx

"""Per-face heatmaps, drawn over the 3D viewport without touching the mesh. Blue is fine,
red is bad, gray means the metric doesn't apply to that face."""
import math

import bpy
import numpy as np

from ..core.mesh_utils import read_array
from ..core.roles import lod_source
from .cleanup import quad_warps
from .lod import lod_face_strays
from .uvs import median_density, uv_stats

HEAT = "AV_heat"
_RAMP = np.array([[0.0, 0.2, 1.0], [0.0, 0.9, 0.3], [1.0, 0.9, 0.0], [1.0, 0.1, 0.0]])  # blue, green, yellow, red
_GRAY = (0.5, 0.5, 0.5)


def _warp(obj: bpy.types.Object, config: dict) -> np.ndarray:
    """Quads by how bent they are: past the middle of the ramp means over the check's limit, red is twice it."""
    mesh = obj.data
    limit = math.radians(config.get("topology", {}).get("max_quad_warp", 10.0))
    values = np.full(len(mesh.polygons), np.nan)
    quads, warp = quad_warps(mesh)
    values[quads] = warp / (2 * limit)
    return values


def _triangle_quality(obj: bpy.types.Object, config: dict) -> np.ndarray:
    """Triangles by how thin they are, with check_topology's quality (1 = equilateral): past the
    middle of the ramp means under its min_triangle_quality, red is half of it."""
    mesh = obj.data
    limit = config.get("topology", {}).get("min_triangle_quality", 0.1)
    values = np.full(len(mesh.polygons), np.nan)
    tris = np.flatnonzero(read_array(mesh.polygons, "loop_total", dtype=np.int64) == 3)
    starts = read_array(mesh.polygons, "loop_start", dtype=np.int64)[tris]
    corner_vert = read_array(mesh.loops, "vertex_index", dtype=np.int64)
    co = read_array(mesh.vertices, "co", 3, np.float64)
    a, b, c = (co[corner_vert[starts + k]] for k in range(3))
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1) / 2
    edges = ((b - a) ** 2).sum(axis=1) + ((c - b) ** 2).sum(axis=1) + ((a - c) ** 2).sum(axis=1)
    quality = np.divide(4 * math.sqrt(3) * area, edges, out=np.zeros(len(tris)), where=edges > 0)
    values[tris] = np.divide(limit, 2 * quality, out=np.ones(len(tris)), where=quality > 0)
    return values


def _texel_density(obj: bpy.types.Object, config: dict) -> np.ndarray:
    """Faces by how far their texel density is from the target (or, with none, from the object's
    median), too dense or too sparse alike: past the middle of the ramp means over texel_tolerance."""
    if not obj.data.uv_layers:
        return np.full(len(obj.data.polygons), np.nan)
    cfg = config.get("uv", {})
    size = cfg.get("texture_size", 2048)
    stats = uv_stats(obj, obj.data.uv_layers[0])
    target = cfg.get("texel_density", 0) or median_density(stats, size)
    if math.isnan(target):  # no target and every island under a pixel: nothing to compare against
        return np.full(len(obj.data.polygons), np.nan)
    with np.errstate(divide="ignore", invalid="ignore"):
        density = np.sqrt(stats["face_uv_area"] / stats["face_area"]) * size
        values = np.abs(np.log2(density / target)) / (2 * math.log2(1 + cfg.get("texel_tolerance", 0.2)))
    values[~np.isfinite(values) & (stats["face_area"] > 0)] = 1.0  # collapsed UVs
    values[~(stats["face_area"] > 0)] = np.nan
    return values


def _uv_stretch(obj: bpy.types.Object, config: dict) -> np.ndarray:
    """Faces by UV stretch, area or angle, whichever is worse: past the middle of the ramp means over the check's limit."""
    if not obj.data.uv_layers:
        return np.full(len(obj.data.polygons), np.nan)
    cfg = config.get("uv", {})
    stats = uv_stats(obj, obj.data.uv_layers[0])
    return np.maximum(stats["face_area_stretch"] / cfg.get("max_area_stretch", 0.3),
                      stats["face_angle_stretch"] / cfg.get("max_angle_stretch", 10.0)) / 2



def _lod_error(obj: bpy.types.Object, config: dict) -> np.ndarray:
    """A LOD's faces by how far they stray from its asset, spikes or what was lost: past the middle of the ramp
    means over lod.max_deviation. Gray on anything that isn't a LOD."""
    source = lod_source(obj)
    if source is None:
        return np.full(len(obj.data.polygons), np.nan)
    return lod_face_strays(obj, source) / (2 * config.get("lod", {}).get("max_deviation", 1.0))

# id: (label, description, per-face values in 0..1 or NaN)
METRICS = {
    "WARP": ("Quad Warp", "Quads bent across their diagonal: the engine and the baker may split them differently", _warp),
    "TRI_QUALITY": ("Triangle Quality", "Thin, sliver triangles: shading artifacts and wasted GPU work", _triangle_quality),
    "TEXEL_DENSITY": ("Texel Density", "Faces whose texture resolution is off the target, too dense or too blurry", _texel_density),
    "UV_STRETCH": ("UV Stretch", "Faces whose UVs distort the texture (area or angles)", _uv_stretch),
    "LOD_ERROR": ("LOD Error", "On a LOD: faces that stray from its asset, spikes or detail lost", _lod_error),
}


_ALPHA = 0.8  # over the viewport's own shading, which still shows the shape
_LIFT = 1e-4  # of the object's size, along the normals: drawn on the surface itself, the two fight
# Object session_uid (it survives renames and undo) -> {"name", "metric", "source": a LOD's asset's uid, "faces":
# per-face RGB, "pos", "color": per-triangle-corner arrays, "batch"}. Runtime only: never in the .blend or the export
_SHOWN = {}
_WORLD_METRICS = {"TEXEL_DENSITY", "LOD_ERROR"}  # they read the object's transform: moving it changes them
_handle = None


def show_heatmap(obj: bpy.types.Object, metric: str, config: dict) -> str:
    """Draws obj's faces colored by `metric` over the viewport, without touching its mesh. A note, '' if none."""
    mesh = obj.data
    values = METRICS[metric][2](obj, config)
    faces = np.tile(np.array(_GRAY), (len(values), 1))
    known = ~np.isnan(values)
    faces[known] = _ramp(np.clip(values[known], 0.0, 1.0))
    mesh.calc_loop_triangles()
    tri_verts = read_array(mesh.loop_triangles, "vertices", 3, np.int64)
    tri_faces = read_array(mesh.loop_triangles, "polygon_index", 1, np.int64)
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    shape = evaluated.to_mesh()
    try:  # deform-only modifiers (Armature, Displace) keep the vertices: drawn where they are seen
        same = len(shape.vertices) == len(mesh.vertices) and len(shape.polygons) == len(mesh.polygons)
        source = shape if same else mesh
        co = read_array(source.vertices, "co", 3, np.float64)
        normals = read_array(source.vertex_normals, "vector", 3, np.float64)
    finally:
        evaluated.to_mesh_clear()
    size = float(np.linalg.norm(np.ptp(co, axis=0))) if len(co) else 0.0
    corners = tri_verts.ravel()
    color = np.ones((len(corners), 4), np.float32)
    color[:, :3] = np.repeat(faces[tri_faces], 3, axis=0)
    color[:, 3] = _ALPHA
    source = lod_source(obj) if metric == "LOD_ERROR" else None
    _SHOWN[obj.session_uid] = {"name": obj.name, "metric": metric, "source": source and source.session_uid, "faces": faces, "pos": (co[corners] + normals[corners] * size * _LIFT).astype(np.float32),
                        "color": color, "batch": None}
    _tag_redraw()
    return "" if same else "drawn on the mesh before its modifiers, which change its faces"


def shown_colors(obj: bpy.types.Object):
    """obj's heatmap as per-face RGB, None if it has none."""
    entry = _SHOWN.get(obj.session_uid)
    return None if entry is None else entry["faces"]


def clear_heatmap(obj: bpy.types.Object) -> bool:
    shown = _SHOWN.pop(obj.session_uid, None) is not None
    _tag_redraw()
    return strip_old_heatmap(obj) or shown


def clear_all_heatmaps(objects) -> int:
    """Every heatmap, on any scene's objects, and the old AV_heat attributes of `objects`; how many."""
    count = len(_SHOWN)
    _SHOWN.clear()
    _tag_redraw()
    return count + sum(strip_old_heatmap(obj) for obj in objects if obj.type == "MESH")


def strip_old_heatmap(obj: bpy.types.Object) -> bool:
    """Removes the AV_heat color attribute older versions wrote into the mesh, so it isn't exported."""
    attr = obj.data.color_attributes.get(HEAT)
    if attr is not None:
        obj.data.color_attributes.remove(attr)
    return attr is not None


def _draw():
    if not _SHOWN:
        return
    import gpu
    from gpu_extras.batch import batch_for_shader
    shader = gpu.shader.from_builtin("SMOOTH_COLOR")
    gpu.state.blend_set("ALPHA")
    gpu.state.depth_test_set("LESS_EQUAL")
    gpu.state.depth_mask_set(False)
    for uid, entry in _SHOWN.items():
        obj = _object_of(uid, entry)
        if obj is None or not obj.visible_get():
            continue
        if entry["batch"] is None:  # here: headless, gpu can't build one
            entry["batch"] = batch_for_shader(shader, "TRIS", {"pos": entry["pos"], "color": entry["color"]})
        with gpu.matrix.push_pop():
            gpu.matrix.multiply_matrix(obj.matrix_world)
            entry["batch"].draw(shader)
    gpu.state.depth_mask_set(True)
    gpu.state.depth_test_set("NONE")
    gpu.state.blend_set("NONE")


def _object_of(uid, entry):
    """The object a heatmap is on, found again by uid after a rename; None once it's deleted."""
    obj = bpy.data.objects.get(entry["name"])
    if obj is None or obj.session_uid != uid:
        obj = next((o for o in bpy.data.objects if o.session_uid == uid), None)
        if obj is not None:
            entry["name"] = obj.name
    return obj


@bpy.app.handlers.persistent
def _forget_edited(scene, depsgraph):
    """Heatmaps whose colors no longer fit: the mesh edited (entering Edit Mode counts), moved for a metric that
    reads the transform, or a LOD's asset edited or moved."""
    for update in depsgraph.updates:
        if not isinstance(update.id, bpy.types.Object):
            continue
        uid, geometry, moved = update.id.original.session_uid, update.is_updated_geometry, update.is_updated_transform
        for key, entry in list(_SHOWN.items()):
            if key == uid and (geometry or moved and entry["metric"] in _WORLD_METRICS) or entry["source"] == uid and (geometry or moved):
                del _SHOWN[key]


@bpy.app.handlers.persistent
def _forget_all(*_):
    _SHOWN.clear()


def _tag_redraw():
    for window in getattr(bpy.context.window_manager, "windows", ()):
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                area.tag_redraw()


def register():
    global _handle
    _handle = bpy.types.SpaceView3D.draw_handler_add(_draw, (), "WINDOW", "POST_VIEW")
    bpy.app.handlers.depsgraph_update_post.append(_forget_edited)
    bpy.app.handlers.load_pre.append(_forget_all)


def unregister():
    global _handle
    if _handle is not None:
        bpy.types.SpaceView3D.draw_handler_remove(_handle, "WINDOW")
        _handle = None
    for handlers, fn in ((bpy.app.handlers.depsgraph_update_post, _forget_edited), (bpy.app.handlers.load_pre, _forget_all)):
        if fn in handlers:
            handlers.remove(fn)
    _SHOWN.clear()


def _ramp(t: np.ndarray) -> np.ndarray:
    return np.column_stack([np.interp(t, np.linspace(0.0, 1.0, len(_RAMP)), channel) for channel in _RAMP.T])

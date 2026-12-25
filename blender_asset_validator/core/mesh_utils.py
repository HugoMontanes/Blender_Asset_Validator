from contextlib import contextmanager

import bmesh
import bpy
import numpy as np


def read_array(seq, attr: str, width: int = 1, dtype=np.float32) -> np.ndarray:
    """`attr` of every item of a bpy collection (vertices, loops, polygons, UV data...)
    as a numpy array, `width` columns per item. foreach_get is ~50x faster than a loop."""
    arr = np.empty(len(seq) * width, dtype)
    seq.foreach_get(attr, arr)
    return arr.reshape(-1, width) if width > 1 else arr


def evaluated_triangle_count(obj: bpy.types.Object) -> int:
    """Triangle count of `obj`'s mesh with modifiers applied — what actually gets exported."""
    depsgraph = bpy.context.evaluated_depsgraph_get()
    eval_obj = obj.evaluated_get(depsgraph)
    mesh = eval_obj.to_mesh()
    try:
        mesh.calc_loop_triangles()
        return len(mesh.loop_triangles)
    finally:
        eval_obj.to_mesh_clear()


def to_world(co: np.ndarray, matrix) -> np.ndarray:
    """Local coordinates (n x 3) placed by `matrix`."""
    m = np.array(matrix)
    return co @ m[:3, :3].T + m[:3, 3]


def bake_mesh(obj: bpy.types.Object, depsgraph=None) -> bpy.types.Mesh:
    """New mesh datablock of `obj` with modifiers applied, without bpy.ops (works headless and in any mode).
    `depsgraph`: one already evaluated (scene_depsgraph, or one shared by many bakes) instead of the context's.
    Every new or removed ID makes the next evaluated_depsgraph_get() rebuild the whole scene graph, so a loop
    baking each object of a many-part asset with its own call is parts squared."""
    if depsgraph is None:
        depsgraph = bpy.context.evaluated_depsgraph_get()
    return bpy.data.meshes.new_from_object(
        obj.evaluated_get(depsgraph), preserve_all_data_layers=True, depsgraph=depsgraph
    )


def scene_depsgraph(scene: bpy.types.Scene):
    """`scene`'s evaluated depsgraph (a scratch scene holding just what's baked): it only exists once asked
    for through the context."""
    with bpy.context.temp_override(scene=scene, view_layer=scene.view_layers[0]):
        return bpy.context.evaluated_depsgraph_get()


def repair_mesh(mesh: bpy.types.Mesh) -> bool:
    """Blender's Mesh.validate, after giving the back face of a two-sided card its own vertices:
    validate takes a face reversed on the same vertices for a duplicate and deletes it."""
    if not invalid_mesh(mesh):  # the split walks every face in Python: only on the rare invalid mesh
        return False
    _split_back_faces(mesh)
    mesh.validate(clean_customdata=False)
    return True


def invalid_mesh(mesh: bpy.types.Mesh) -> bool:
    """Blender's own Mesh.validate finds something to repair, measured on a copy. A stale edit-mode
    selection index made bmesh.from_mesh crash Blender in every check that reads the mesh."""
    copy = mesh.copy()
    try:
        return copy.validate(clean_customdata=False)
    finally:
        bpy.data.meshes.remove(copy)


def _split_back_faces(mesh: bpy.types.Mesh) -> None:
    starts = read_array(mesh.polygons, "loop_start", dtype=np.int32)
    totals = read_array(mesh.polygons, "loop_total", dtype=np.int32)
    corners = read_array(mesh.loops, "vertex_index", dtype=np.int32)
    windings, back = {}, []
    for start, total in zip(starts.tolist(), totals.tolist()):
        face = corners[start:start + total].tolist()
        seen = windings.setdefault(tuple(sorted(face)), [])
        k = face.index(min(face))
        face = tuple(face[k:] + face[:k])  # the same face whatever corner it starts on
        reverse = (face[0],) + face[:0:-1]
        if reverse in seen and face not in seen:  # one back face per front: a second copy is a duplicate
            back.extend(range(start, start + total))
        seen.append(face)
    if not back:
        return
    back = np.array(back)
    old = np.unique(corners[back])
    co = read_array(mesh.vertices, "co", 3)
    first = len(mesh.vertices)
    # shortcut: the new vertices get their position only, no vertex groups or attributes; copy them if a rigged card needs it
    mesh.vertices.add(len(old))
    mesh.vertices.foreach_set("co", np.concatenate([co, co[old]]).ravel())
    corners[back] = first + np.searchsorted(old, corners[back])
    mesh.loops.foreach_set("vertex_index", corners)
    mesh.update(calc_edges=True)


def repair_invalid(objects, operator=None) -> list:
    """Blender's own Mesh.validate on each mesh, once per mesh; the names it had to repair, also reported
    through `operator`. Tools run it first: a real asset's stale edit-mode selection made every
    bmesh.from_mesh (and Edit Mode) crash Blender."""
    names = [obj.name for obj in {o.data: o for o in objects if o.type == "MESH"}.values() if repair_mesh(obj.data)]
    if names and operator is not None:
        operator.report({"WARNING"}, f"Repaired invalid mesh data first: {', '.join(names)}")
    return names


def select_in_edit_mode(obj: bpy.types.Object, mode: str, indices) -> None:
    """Open obj (made active) in Edit Mode with just these elements selected.
    mode: VERT, EDGE or FACE (what `indices` index). The object selection is
    kept, since it's the validation set; the other selected meshes enter Edit
    Mode too, with nothing selected in them."""
    context = bpy.context
    repair_invalid([obj, *context.selected_objects])  # obj may not be selected yet
    obj.hide_set(False)
    obj.select_set(True)
    context.view_layer.objects.active = obj

    for other in {o.data for o in context.selected_objects if o.type == "MESH"}:
        bm = bmesh.new()
        bm.from_mesh(other)
        for seq in (bm.verts, bm.edges, bm.faces):
            for elem in seq:
                elem.select = False
        if other is obj.data:
            seq = {"VERT": bm.verts, "EDGE": bm.edges, "FACE": bm.faces}[mode]
            seq.ensure_lookup_table()
            for i in indices:
                if i < len(seq):
                    seq[i].select_set(True)  # also selects its vertices/edges, as Edit Mode expects
        bm.to_mesh(other)
        bm.free()

    context.tool_settings.mesh_select_mode = (mode == "VERT", mode == "EDGE", mode == "FACE")
    bpy.ops.object.mode_set(mode="EDIT")


@contextmanager
def modifiers_off(obj, types: tuple):
    """obj's active modifiers of `types` switched off in the viewport while the block evaluates it."""
    off = [m for m in obj.modifiers if m.type in types and m.show_viewport]
    for m in off:
        m.show_viewport = False
    try:
        yield
    finally:
        for m in off:
            m.show_viewport = True

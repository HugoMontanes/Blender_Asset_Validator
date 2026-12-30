import math
from typing import List

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from ..core.mesh_utils import bake_mesh, read_array, scene_depsgraph, to_world
from ..core.roles import LOD_LEVEL as _LEVEL, LOD_MARKER as _MARKER, LOD_SLOT, LOD_SOURCE as _SOURCE, is_lod, lod_level, lod_source
from ..core.steps import APPROVED
from .cleanup import delete_loose, fix_degenerate_faces, fix_normals
from .topology import Surface, topology_settings, transfer_normals, clean_bmesh, feature_verts

_PROTECT_GROUP = "AssetValidator_LOD_Protect"
_PROTECT_FACTOR = 10.0  # collapse cost added to protected edges
# Not 0: the collapse decimator never collapses an edge whose two weights are both ~0,
# which would turn the soft protection into a hard block and miss the triangle target
_PROTECTED_WEIGHT = 0.001
# A joint: 2+ bone weights above this. Over 0 took 62 % of an arm with automatic weights, 18 % over 0.2
_JOINT_WEIGHT = 0.2


def lods_of(obj: bpy.types.Object) -> List[bpy.types.Object]:
    """`obj`'s LODs, generated or hand-made (<name>_LOD<n>), ordered LOD1, LOD2, ..."""
    hand_made = f"{obj.name}_LOD"  # the name test first: the regex on every object made this 4x slower
    return sorted((o for o in bpy.data.objects if (o.get(_SOURCE) == obj and is_lod(o))
                   or (o.name.startswith(hand_made) and lod_source(o) == obj)), key=lod_level)


def generate_lods(objects: List[bpy.types.Object], config: dict) -> List[str]:
    """
    Bake LOD meshes of each source object, replacing any it already has.

    Each level is built from the previous one (progressive, less popping):
    planar dissolve -> feature-weighted collapse to the target triangle count
    (ratio of the source's evaluated tris) -> triangulate, then rejoined into flat quads on a quad-modelled
    source (`lod.quads`), or Clean Topology if `lod.clean_topology` -> normals transferred from the source.
    Returns one log line per created copy.
    """
    # The decimation's scratch objects live in a scene of their own: in the artist's, every evaluation
    # re-read all its objects, so LODs of a 940-part robot went past 25 minutes (parts squared)
    work = bpy.data.scenes.new("_AssetValidator_LOD")
    work.frame_current = bpy.context.scene.frame_current  # the normals source evaluates there: the artist's pose
    try:
        return _generate_lods(objects, config, work)
    finally:
        bpy.data.scenes.remove(work)


def _generate_lods(objects: List[bpy.types.Object], config: dict, work: bpy.types.Scene) -> List[str]:
    created = []
    cfg = config.get("lod", {})
    levels = cfg.get("levels", [])
    if not levels:
        return created

    collection = _get_or_create_collection(cfg.get("collection", "LODs"))
    settings = topology_settings(config)
    clean = settings if cfg.get("clean_topology", False) else None
    max_deviation = cfg.get("max_deviation", 1.0)
    quads = cfg.get("quads", "auto")

    sources = [obj for obj in objects if not is_lod(obj)]  # don't generate LODs of LODs
    hand_made = {obj: [o.name for o in lods_of(obj) if not o.get(_MARKER)] for obj in sources}
    created += [f"Skipped '{obj.name}': it has hand-made LODs ({', '.join(names)}); delete or rename them to generate new ones"
                for obj, names in hand_made.items() if names]
    sources = [obj for obj in sources if not hand_made[obj]]
    # Old LODs go first and new ones join the scene last: each change to the scene's objects made the next
    # source's evaluation rebuild the whole scene graph, parts squared on a many-part asset.
    # shortcut: an error on one source leaves the later ones without LODs (they regenerate); keep the old ones if it bites
    for obj in sources:
        for old_lod in lods_of(obj):
            old_mesh = old_lod.data
            bpy.data.objects.remove(old_lod)  # frees the names so the new copies get them exactly
            if old_mesh is not None and old_mesh.users == 0:
                bpy.data.meshes.remove(old_mesh)
    # Skinned LODs are built in the rest pose, the base and the normals source alike: the Armatures they keep pose them
    posing = [m for obj in sources for m in obj.modifiers if m.type == "ARMATURE" and m.object and m.show_viewport]
    for m in posing:
        m.show_viewport = False
    made, done, bases = [], 0, []
    try:
        depsgraph = bpy.context.evaluated_depsgraph_get()  # once: see bake_mesh
        # shortcut: every source's evaluated mesh at once, in memory together; bake them in batches if that bites
        bases = [(obj, bake_mesh(obj, depsgraph)) for obj in sources]  # modifiers applied: as check_polycount and the export
        for obj, base in bases:
            created.extend(_lods_of_one(obj, base, levels, settings, clean, quads, max_deviation, work, made, config))
            done += 1
    finally:
        for m in posing:
            m.show_viewport = True
        for _, base in bases[done:]:  # after an error: the bases not used up, or they stay as orphan meshes
            bpy.data.meshes.remove(base)
        for obj, level_idx, lod_obj in made:  # linked even after an error, as each one was before
            for m in lod_obj.modifiers:  # copied while switched off
                m.show_viewport = obj.modifiers[m.name].show_viewport
            obj[LOD_SLOT.format(level_idx)] = lod_obj  # an ID pointer: setting it rebuilds the scene graph too
            collection.objects.link(lod_obj)
    return created


def _lods_of_one(obj, base, levels, settings, clean, quads, max_deviation, work, made, config) -> List[str]:
    """obj's LOD objects from `base` (its evaluated mesh, removed here), appended to `made` as (obj, level, LOD)
    for the caller to link; one log line each."""
    from ..checks.skinning import _bones, limit_influences  # here: checks.geometry imports this module
    # None on a static mesh; a set (maybe empty: envelopes, non-deform bones) when an Armature will pose the LOD
    rigged = any(m.type == "ARMATURE" and m.object for m in obj.modifiers)
    bones = (_bones(obj, config) or [set()])[0] if rigged else None
    created = []
    mesh = base
    source_tris = _tri_count(base)
    if not source_tris:
        bpy.data.meshes.remove(base)
        return [f"Skipped '{obj.name}': no faces to make LODs of"]
    if obj.type == "MESH" and obj.data.shape_keys:
        created.append(f"'{obj.name}' has shape keys: its LODs are baked in the current shape, without them")
    smooth = any(p.use_smooth for p in base.polygons)
    surface = Surface(base) if clean else None
    base_shape = _shape(base, obj.matrix_world)
    # "auto": only a quad-modelled source (90 %+ quads) gets quad LODs; a triangulated one stays triangles
    join = clean is None and (quads == "always" or quads == "auto" and _quad_share(base) >= 0.9)

    for level_idx, level in enumerate(levels, start=1):
        suffix = level.get("suffix", f"_LOD{level_idx}")
        target = max(4, round(source_tris * level.get("ratio", 0.5)))
        mesh = _reduce(mesh, target, obj if smooth else None, surface, clean, settings if join else None,
                       settings["flat"], work, bones)

        lod_obj = obj.copy()  # keeps transform, parent, custom props and modifiers
        for m in [m for m in lod_obj.modifiers if not (m.type == "ARMATURE" and m.object)]:
            lod_obj.modifiers.remove(m)  # baked into the mesh, the Armature's weights with it
        lod_obj.data = mesh
        lod_obj.name = mesh.name = f"{obj.name}{suffix}"
        lod_obj[_MARKER] = True
        lod_obj[_SOURCE] = obj  # ID pointer, survives renaming the source
        lod_obj[_LEVEL] = level_idx
        for key in [k for k in lod_obj.keys() if k == APPROVED or k.startswith(LOD_SLOT.format(""))]:
            del lod_obj[key]  # copied from the source: its step approvals and its pointers to its LODs
        group = lod_obj.vertex_groups.get(_PROTECT_GROUP)
        if group is not None:
            lod_obj.vertex_groups.remove(group)
        made.append((obj, level_idx, lod_obj))  # obj.copy() isn't in any collection yet

        line = f"Generated '{lod_obj.name}' from '{obj.name}' ({source_tris:,} -> {_tri_count(mesh):,} tris, target {target:,}"
        line += f", {_quad_share(mesh):.0%} quads)" if join else ")"
        stray = _stray(base_shape, _shape(mesh, obj.matrix_world)) if base_shape else 0.0
        if stray > max_deviation:
            lod_obj[STRAY] = round(stray, 2)
            line += f": strays {stray:.1f} % of its size from the source (limit {max_deviation:g} %), give it a higher ratio"
        created.append(line)
        cut = limit_influences(lod_obj, config)  # a collapsed vertex carries the weights of the ones it merged
        if cut:
            limit = config.get("skinning", {}).get("max_influences", 4)
            created.append(f"'{lod_obj.name}': kept the {limit} largest bone weights on {cut:,} vertices")
    bpy.data.meshes.remove(base)

    return created


def _quad_share(mesh: bpy.types.Mesh) -> float:
    sizes = read_array(mesh.polygons, "loop_total", 1, np.int32)
    return float(np.mean(sizes == 4)) if len(sizes) else 0.0


def _reduce(mesh: bpy.types.Mesh, target_tris: int, normals_source, surface, clean, join, flat_angle: float,
            work: bpy.types.Scene, bones) -> bpy.types.Mesh:
    """New mesh: `mesh` reduced to ~target_tris without breaking its borders, seams or UV/material borders.
    `bones`: None, or the groups of the Armature that will deform it, whose joints are kept."""
    tmp = bpy.data.objects.new("_AssetValidator_LOD_tmp", mesh.copy())
    work.collection.objects.link(tmp)
    try:
        # Hard edges (sharp, or split custom normals) stay out of the decimation: kept as borders and
        # protected, they folded a LOD's mesh into edges with 3+ faces (20 on a pistol magazine). On a
        # game mesh they mostly sit on UV seams, still protected; the normals come back from the source
        sharp = tmp.data.attributes.get("sharp_edge")
        if sharp is not None:
            tmp.data.attributes.remove(sharp)
        custom = tmp.data.attributes.get("custom_normal")  # recent Blender: an attribute
        if custom is not None:
            tmp.data.attributes.remove(custom)
        elif tmp.data.has_custom_normals:
            # shortcut: 4.2 keeps them out of the attributes, and an operator call costs per object in the
            # file (83 ms with 3,000): many-part LODs stay quadratic there; drop it when 4.2 support goes
            with bpy.context.temp_override(object=tmp):
                bpy.ops.mesh.customdata_custom_splitnormals_clear()
        _write_protect_group(tmp, bones or ())
        # Not on a skinned mesh: in the rest pose a straight limb's elbow loops are flat, and it can't bend without them
        if bones is None:
            planar = tmp.modifiers.new("planar", "DECIMATE")
            planar.decimate_type = "DISSOLVE"
            planar.angle_limit = flat_angle  # only truly flat regions — never changes the silhouette
            planar.delimit = {"NORMAL", "MATERIAL", "SEAM", "UV"}
            _bake_into(tmp, work)

        tris = _tri_count(tmp.data)
        if tris > target_tris:
            collapse = tmp.modifiers.new("collapse", "DECIMATE")
            collapse.decimate_type = "COLLAPSE"
            collapse.ratio = target_tris / tris
            collapse.vertex_group = _PROTECT_GROUP
            collapse.vertex_group_factor = _PROTECT_FACTOR

        if clean is None:
            tri = tmp.modifiers.new("triangulate", "TRIANGULATE")
            tri.quad_method = "BEAUTY"
            tri.ngon_method = "BEAUTY"
        _bake_into(tmp, work)

        if clean is not None:
            bm = bmesh.new()
            bm.from_mesh(tmp.data)
            clean_bmesh(bm, surface, clean)  # relaxes onto the full-res source, not the previous LOD
            bm.to_mesh(tmp.data)
            bm.free()
        elif join is not None:
            # Rejoined after the triangulate: no ngons left from the planar dissolve, and no vertex moves. The
            # stray rises only by the quads' other diagonal and the next level collapsing from quads (Suzanne
            # +25 %). Warp-limited, as check_quad_planarity: at 40° Suzanne's LOD1 got 315 bent quads.
            # No sharp test: sharp edges are gone by now, and a hard edge is past the warp limit anyway.
            # cmp_uvs for 4.2: 5.2 never joins across a UV split, with or without it. cmp_vcols: a quad has
            # one corner per vertex, so a join drops one side of a hard colour split (a material mask)
            bm = bmesh.new()
            bm.from_mesh(tmp.data)
            bmesh.ops.join_triangles(bm, faces=bm.faces, cmp_seam=True, cmp_uvs=True, cmp_vcols=True,
                                     cmp_materials=True,
                                     angle_face_threshold=join["warp"], angle_shape_threshold=join["quad"])
            bm.to_mesh(tmp.data)
            bm.free()

        # The evaluated source can bring zero-area faces (a Solidify of thickness 0), and the
        # collapse loose edges and odd flipped faces: all of them would block the export
        fix_degenerate_faces(tmp, {})
        delete_loose(tmp, {})
        tmp.data.validate(clean_customdata=False)  # and faces stacked on the same vertices (1,182 on a papercraft robot)
        fix_normals(tmp, {})
        if normals_source is not None:
            transfer_normals(tmp.data, normals_source, work)
        return tmp.data
    finally:
        bpy.data.objects.remove(tmp)


_MAX_SAMPLES = 20_000  # vertices compared per mesh: ~0.1 s, and a 191k-tri car body read the same as all of them
STRAY = "asset_validator_lod_stray"  # on a LOD past lod.max_deviation: how far it strays, in % of the source's size


def _shape(mesh: bpy.types.Mesh, matrix, every: bool = False):
    """(sampled world vertices, BVH of the world triangles, bbox diagonal) of `mesh` placed by `matrix`, so an
    object's scale counts as it's seen. None without faces: no surface to compare. `every`: all the vertices,
    for a per-face map (a thin lost strap can fall between samples)."""
    if not mesh.polygons:
        return None
    mesh.calc_loop_triangles()
    co = to_world(read_array(mesh.vertices, "co", 3, np.float64), matrix)
    tris = read_array(mesh.loop_triangles, "vertices", 3, np.int32)
    tree = BVHTree.FromPolygons(co.tolist(), tris.tolist())
    co = co[np.isfinite(co).all(axis=1)]  # a NaN vertex or transform has no distance to measure
    return co if every else co[::-(-len(co) // _MAX_SAMPLES) or 1], tree, world_diagonal(co)


def world_diagonal(co: np.ndarray) -> float:
    """The box diagonal of world vertices, NaN ones left out; 1 when there's none, so it can divide."""
    co = co[np.isfinite(co).all(axis=1)]
    return (float(np.linalg.norm(np.ptp(co, axis=0))) if len(co) else 0.0) or 1.0


def _stray(base, lod) -> float:
    """How far a LOD strays from its source, in % of the source's size: the 99th percentile of the distances
    both ways (source vertices to the LOD catch dents and lost features, LOD vertices to the source spikes),
    so one stray vertex doesn't count. `base`, `lod`: _shape()s; a LOD with no faces left strays 100 %."""
    if lod is None:
        return 100.0

    def far(points, tree):
        nearest = (tree.find_nearest(p)[0] for p in points.tolist())  # None, or NaN: NaN triangles in the tree
        d = [(Vector(p) - q).length for p, q in zip(points.tolist(), nearest) if q is not None]
        d = [x for x in d if math.isfinite(x)]
        return float(np.percentile(d, 99)) if d else 0.0

    return max(far(base[0], lod[1]), far(lod[0], base[1])) / base[2] * 100


def lod_strays(obj: bpy.types.Object, lods: list) -> tuple:
    """(how far each LOD strays from obj as _stray, obj's world diagonal that's a % of), each measured on what it
    exports. Strays of 0 when obj has no faces."""
    base = _exported_shape(obj)
    return [_stray(base, _exported_shape(lod)) if base else 0.0 for lod in lods], base[2] if base else 0.0


def screen_size(stray: float, height: int) -> float:
    """Unreal's screen size (the bounding sphere's diameter over the screen height) from which a LOD that strays
    `stray` % of its asset's diagonal is under a pixel off: 100 / (% x height). Past 1 (inf at 0): at any size."""
    return 100 / (stray * height) if stray else math.inf


def shown_down_to(strays: list, config: dict) -> list:
    """For the asset and each LOD, from the LODs' strays: (the smallest screen size it's shown at, the index in
    [asset, *lods] of the LOD taking over there, or None at lod.min_screen_size), or None if it's never shown.
    A LOD takes over where it's under a pixel off (between min_screen_size and 1; one past lod.max_deviation never
    does), and the first of the later ones to do so wins: a LOD2 straying less than LOD1 leaves LOD1 unseen."""
    cfg = config.get("lod", {})
    limit, height, floor = cfg.get("max_deviation", 1.0), cfg.get("screen_height", 1080), cfg.get("min_screen_size", 0.1)
    takes_over = [(max(floor, min(1.0, screen_size(s, height))), i) for i, s in enumerate(strays, 1) if s <= limit]
    shown, start = [], math.inf
    for k in range(len(strays) + 1):
        size, by = max([t for t in takes_over if t[1] > k], default=(floor, None))
        shown.append((size, by) if size < start else None)
        start = min(start, size)
    return shown


def lod_face_strays(lod: bpy.types.Object, source: bpy.types.Object) -> np.ndarray:
    """Per face of lod.data, how far it strays from `source` in % of its size: its triangles' corners and centres to
    the source's surface (spikes: a centre alone reads a third of a vertex pulled out), or the source vertices whose
    nearest point on the LOD lies in it (what was lost, every vertex)."""
    mesh, base = lod.data, _exported_shape(source, every=True)
    strays = np.zeros(len(mesh.polygons))
    if base is None or not len(mesh.polygons):
        return strays
    mesh.calc_loop_triangles()
    co = to_world(read_array(mesh.vertices, "co", 3, np.float64), lod.matrix_world)
    tris = read_array(mesh.loop_triangles, "vertices", 3, np.int64)
    tri_face = read_array(mesh.loop_triangles, "polygon_index", dtype=np.int64)
    tree = BVHTree.FromPolygons(co.tolist(), tris.tolist(), all_triangles=True)
    def off(points):  # distance of each point to the source's surface, 0 where there's none
        return np.nan_to_num(np.array([base[1].find_nearest(p)[3] for p in points.tolist()], np.float64))
    spikes = np.maximum(off(co)[tris].max(1), off(co[tris].mean(1)))
    np.maximum.at(strays, tri_face, spikes)
    lost = [tree.find_nearest(p)[2:] for p in base[0].tolist()]  # (the LOD triangle it lands in, how far)
    lost = np.array([(t, d) for t, d in lost if t is not None and d is not None and math.isfinite(d)], np.float64).reshape(-1, 2)
    np.maximum.at(strays, tri_face[lost[:, 0].astype(np.int64)], lost[:, 1])
    return strays / base[2] * 100


def _exported_shape(obj: bpy.types.Object, every: bool = False):
    """_shape of the mesh obj exports (modifiers applied), in the world."""
    evaluated = obj.evaluated_get(bpy.context.evaluated_depsgraph_get())
    try:
        return _shape(evaluated.to_mesh(), obj.matrix_world, every)
    finally:
        evaluated.to_mesh_clear()


def _write_protect_group(obj: bpy.types.Object, bones) -> None:
    """Low weight on the shape-defining vertices (topology.feature_verts) and the joints (weighted on 2+ of
    `bones`), 1 elsewhere. Collapse makes low-weight edges costlier to remove."""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    protected = {v.index for v in feature_verts(bm)}
    deform = {g.index for g in obj.vertex_groups if g.name in bones}
    if deform:
        protected |= {v.index for v in obj.data.vertices if sum(g.group in deform and g.weight > _JOINT_WEIGHT for g in v.groups) > 1}
    vert_count = len(bm.verts)
    bm.free()

    group = obj.vertex_groups.get(_PROTECT_GROUP) or obj.vertex_groups.new(name=_PROTECT_GROUP)
    group.add([i for i in range(vert_count) if i not in protected], 1.0, "REPLACE")
    group.add(list(protected), _PROTECTED_WEIGHT, "REPLACE")


def _bake_into(obj: bpy.types.Object, scene: bpy.types.Scene) -> None:
    old = obj.data
    obj.data = bake_mesh(obj, scene_depsgraph(scene))
    obj.modifiers.clear()
    bpy.data.meshes.remove(old)


def _tri_count(mesh: bpy.types.Mesh) -> int:
    return sum(len(p.vertices) - 2 for p in mesh.polygons)


def _get_or_create_collection(name: str) -> bpy.types.Collection:
    collection = bpy.data.collections.get(name)
    if collection is None:
        collection = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(collection)
    return collection

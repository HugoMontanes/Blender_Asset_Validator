import json
import math
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Optional

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform

from ..core.mesh_utils import bake_mesh, read_array, scene_depsgraph
from ..core.roles import lod_source
from .uvs import face_islands

_UV_EPSILON = 1e-5
_MAX_DISSOLVE_PASSES = 32
_MIN_PART_FACES = 200  # smaller loose parts are kept as they are: QuadriFlow erases them
# Measured on a 238k-tri skeleton: 200k quads in ~6 min, no crash. Fewer quads lose thin bones
_MAX_QUADS = 200_000
_WORKER = Path(__file__).with_name("remesh_worker.py")
_MIN_TARGET_SHARE = 0.5  # fewer quads than this share of the target: QuadriFlow folded a thin part away


def topology_settings(config: dict) -> dict:
    cfg = config.get("topology", {})
    return {
        "flat": math.radians(cfg.get("flat_angle", 1.0)),
        "feature": math.radians(cfg.get("feature_angle", 30.0)),
        "quad": math.radians(cfg.get("quad_angle", 40.0)),
        "warp": math.radians(cfg.get("max_quad_warp", 10.0)),
        "iterations": cfg.get("relax_iterations", 5),
        "factor": cfg.get("relax_factor", 0.5),
    }


def clean_topology(obj: bpy.types.Object, config: dict) -> Optional[str]:
    """In place on obj.data: tris -> quads, dissolve flat edge loops, relax the
    free vertices along the surface. Borders, seams, UV/material borders and
    hard edges stay where they are, so shape and UVs survive."""
    source = lod_source(obj)
    target = bake_mesh(source) if source is not None else obj.data  # LODs relax onto the full-res source
    surface = Surface(target)
    if target is not obj.data:
        bpy.data.meshes.remove(target)

    mesh = obj.data
    # Subdivision: relaxing would soften its support loops. Shape keys: only the basis would move
    relax = not mesh.shape_keys and not any(m.type in {"SUBSURF", "MULTIRES"} for m in obj.modifiers)
    before = len(mesh.polygons)
    # Custom normals are per corner and don't survive the new topology: re-transfer them afterwards
    normals_ref = None
    if source is None and mesh.has_custom_normals:
        normals_ref = bpy.data.objects.new("_AssetValidator_normals_ref", mesh.copy())
        bpy.context.scene.collection.objects.link(normals_ref)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    clean_bmesh(bm, surface, topology_settings(config), relax=relax)
    bm.to_mesh(mesh)
    mesh.update()
    quads = sum(1 for f in bm.faces if len(f.verts) == 4)
    after = len(bm.faces)
    bm.free()
    if source is not None and any(p.use_smooth for p in mesh.polygons):
        transfer_normals(mesh, source)
    elif normals_ref is not None:
        ref_mesh = normals_ref.data
        try:
            transfer_normals(mesh, normals_ref)
        finally:
            bpy.data.objects.remove(normals_ref)
            bpy.data.meshes.remove(ref_mesh)

    note = "" if relax else ", relax skipped (Subdivision/Multires modifier or shape keys)"
    return f"{before:,} -> {after:,} faces, {quads * 100 // max(after, 1)}% quads{note}"


def clean_bmesh(bm: bmesh.types.BMesh, surface: "Surface", cfg: dict, relax: bool = True) -> None:
    # No merge-by-distance here: split vertices are often deliberate hard edges (FBX imports)
    bmesh.ops.join_triangles(
        bm, faces=bm.faces, cmp_seam=True, cmp_sharp=True, cmp_uvs=True, cmp_materials=True,
        angle_face_threshold=cfg["quad"], angle_shape_threshold=cfg["quad"],
    )
    _dissolve_flat_loops(bm, cfg)
    if relax:
        _relax(bm, surface, cfg)


def retopologize(obj: bpy.types.Object, ratio: float, symmetry: bool, merge_distance: float, remesher=None):
    """(new object, note): quads built by QuadriFlow (or `remesher`, an InstantMeshes) from obj's
    evaluated mesh, one loose part at a time, with materials, UVs and normals resampled from the
    original. Parts too small, failed or out of time keep their faces. Raises RuntimeError if none remeshed."""
    steps = retopologize_steps(obj, ratio, symmetry, merge_distance, remesher)
    try:
        while True:
            next(steps)
            time.sleep(0.01)  # mostly waiting on the worker
    except StopIteration as end:
        return end.value


def retopologize_steps(obj: bpy.types.Object, ratio: float, symmetry: bool, merge_distance: float, remesher=None,
                       triangles: int = 0, budget: int = 0):
    """retopologize() a little at a time, so the UI stays live while the remesher runs in its own process: yields
    (parts done, parts to remesh), returns (new object, note); close() cancels, leaving nothing behind.
    `triangles`: the target instead of `ratio`; `budget`: what the ratio may not go past (0: no limit)."""
    remesher = remesher or _Remesher()
    name = remesher.name
    ignored_symmetry = symmetry and not remesher.symmetric
    symmetry = symmetry and remesher.symmetric
    mesh = bake_mesh(obj)
    if not mesh.polygons:
        bpy.data.meshes.remove(mesh)
        raise RuntimeError(f"'{obj.name}' has no faces to remesh")
    surface = Surface(mesh)
    smooth = any(p.use_smooth for p in mesh.polygons)
    source_tris = sum(len(p.vertices) - 2 for p in mesh.polygons)
    asked = triangles or source_tris * ratio
    over_budget = not triangles and 0 < budget < asked
    asked = budget * 0.95 if over_budget else asked  # QuadriFlow overshoots by up to 2 % (Suzanne: 5,092 for 5,000)
    target_faces = max(8, round(asked / 2))  # quad = 2 tris
    work = mesh.copy()
    local_distance = merge_distance / max(max(abs(c) for c in obj.matrix_world.to_scale()), 1e-12)
    problems = _repair_for_quadriflow(work, local_distance)  # only the copy; UVs come from `surface`
    bm = bmesh.new()
    bm.from_mesh(work)
    bpy.data.meshes.remove(work)

    total_tris = max(sum(len(f.verts) - 2 for f in bm.faces), 1)  # after the repair: splits the target between parts
    # Mirroring a part that sits on one side of X would erase it: symmetric runs stay whole
    parts = [list(bm.faces)] if symmetry else loose_parts(bm)
    # QuadriFlow's uniform quad size would erase small parts: they keep their faces
    big = [part for part in parts if len(part) >= _MIN_PART_FACES or len(parts) == 1]
    kept = [f for part in parts if len(part) < _MIN_PART_FACES and len(parts) > 1 for f in part]
    remeshed, failed, collapsed, capped, restored = [], 0, [], False, 0
    out = bmesh.new()
    try:
        for done, part in enumerate(big):
            faces =max(8, round(target_faces * sum(len(f.verts) - 2 for f in part) / total_tris))
            capped |= faces > _MAX_QUADS
            faces = min(faces, _MAX_QUADS)
            result = yield from remesher.run(part, faces, symmetry, (done, len(big)))
            if result is not None and len(result.polygons) < faces * _MIN_TARGET_SHARE:
                collapsed.append(f"{len(result.polygons)} of {faces}")  # thin piece folded onto itself
                bpy.data.meshes.remove(result)
                kept.extend(part)
            elif result is None:
                failed += 1
                kept.extend(part)
            else:
                lost = _patch_lost_surface(result, part)
                restored += len(lost)
                kept.extend(lost)
                remeshed.append(result)
        yield len(big), len(big)  # all parts done: assembling and resampling still take seconds
        if not remeshed:
            raise RuntimeError(
                f"All {len(parts)} loose parts have fewer than {_MIN_PART_FACES} faces: {name} would erase them, "
                "so there's nothing to remesh"
                if not big else
                f"{name} collapsed the mesh ({collapsed[0]} quads) — raise the Triangle Ratio"
                if collapsed else
                f"{name} didn't finish in time on {remesher.timed_out} part(s) — try another Triangle Ratio"
                if remesher.timed_out else
                f"{name} failed: " + ", ".join(problems)
                + " (Edit Mode > Select > All by Trait > Non Manifold)"
                if problems else
                f"{name} failed on a clean manifold mesh — try another Triangle Ratio"
            )
        for result in remeshed:
            out.from_mesh(result)  # from_mesh appends to what's already in `out`
        if kept:
            part = _part_mesh(bm, kept)
            out.from_mesh(part)
            bpy.data.meshes.remove(part)

        new_mesh = bpy.data.meshes.new(f"{obj.name}_Retopo")
        out.to_mesh(new_mesh)
    finally:
        remesher.close()
        for result in remeshed:
            bpy.data.meshes.remove(result)
        bm.free()
        out.free()
        bpy.data.meshes.remove(mesh)

    for mat in obj.data.materials:
        new_mesh.materials.append(mat)
    new = bpy.data.objects.new(new_mesh.name, new_mesh)
    new.matrix_world = obj.matrix_world.copy()
    for coll in obj.users_collection:
        coll.objects.link(new)

    bm = bmesh.new()
    bm.from_mesh(new.data)
    surface.resample_faces(bm)
    for face in bm.faces:
        face.smooth = smooth
    bm.to_mesh(new.data)
    bm.free()
    from .cleanup import fix_degenerate_faces  # cleanup imports this module
    # QuadriFlow and the resample leave a few zero-area faces (8 on a 7.7k-face stiffener): they'd block the export
    degenerate = fix_degenerate_faces(new, {"optimization": {"merge_distance": local_distance,
                                                             "degenerate_merge_distance": local_distance}})
    bm = bmesh.new()
    bm.from_mesh(new.data)
    uv_layers = list(bm.loops.layers.uv.values())
    for edge in bm.edges:
        edge.seam = _is_uv_border(edge, uv_layers)  # ready for a later re-unwrap; after the repair, which merges edges
    bm.to_mesh(new.data)
    bm.free()
    if smooth:
        transfer_normals(new.data, obj)

    notes = [f"{len(new_mesh.polygons):,} faces from {len(remeshed)} part(s)"]
    reached = sum(len(p.vertices) - 2 for p in new_mesh.polygons) / source_tris
    if kept and reached > asked / source_tris * 1.5:  # a papercraft robot's 923 small parts kept it at 98 % with 25 % asked
        notes.append(f"only down to {reached:.0%} of the triangles, not the {asked / source_tris:.0%} asked: the parts kept as they were keep theirs")
    small = len(parts) - len(remeshed) - failed - len(collapsed)
    if small:
        notes.append(f"{small} small part(s) kept as they were")
    if failed - remesher.timed_out:
        notes.append(f"{failed - remesher.timed_out} part(s) {name} failed on kept as they were")
    if remesher.timed_out:
        notes.append(f"{remesher.timed_out} part(s) {name} didn't finish in time kept as they were")
    if collapsed:
        notes.append(f"{len(collapsed)} thin part(s) {name} collapsed kept as they were ({', '.join(collapsed)} quads)")
    if restored:
        notes.append(f"{restored:,} original face(s) kept where {name} lost thin detail")
    if ignored_symmetry:
        notes.append(f"Symmetry ignored: {name} has none")
    if over_budget:
        notes.append(f"Triangle Ratio capped under the polycount budget ({budget:,} triangles)")
    if not triangles and 0 < budget < reached * source_tris:
        notes.append(f"still over the polycount budget ({budget:,}): lower the Triangle Ratio or set Target Triangles")
    if capped:
        notes.append(f"capped at {_MAX_QUADS:,} quads per part")
    if degenerate:
        notes.append(degenerate)
    if obj.data.shape_keys:
        notes.append("no shape keys: it's built from the current shape")
    return new, ", ".join(notes)


def loose_parts(bm) -> list:
    """Faces of bm grouped by connected piece, largest first."""
    seen, parts = set(), []
    for face in bm.faces:
        if face in seen:
            continue
        seen.add(face)
        part, stack = [], [face]
        while stack:
            f = stack.pop()
            part.append(f)
            for edge in f.edges:
                for g in edge.link_faces:
                    if g not in seen:
                        seen.add(g)
                        stack.append(g)
        parts.append(part)
    return sorted(parts, key=len, reverse=True)


def _patch_lost_surface(result: bpy.types.Mesh, part) -> list:
    """Faces of `part` the result no longer covers, to be kept as they are:
    QuadriFlow uses one quad size for the whole part, so bones or fins thinner
    than a couple of quads vanish. Tolerance: one average quad edge, well above
    how far a faithful quad strays from the surface. Nothing is deleted from the
    result: cutting off faces that drift on thin bones tore holes in it."""
    verts = [v.co.copy() for v in result.vertices]
    if not result.edges:
        return []
    edge = sum((verts[e.vertices[0]] - verts[e.vertices[1]]).length for e in result.edges) / len(result.edges)
    remeshed = BVHTree.FromPolygons(verts, [tuple(p.vertices) for p in result.polygons])
    return [f for f in part if remeshed.find_nearest(f.calc_center_median(), edge)[0] is None]


def _time_limit(target_faces: int, tris: int) -> float:
    # ponytail: a budget by size. Healthy parts took up to 6 s for 300 quads and a 238k-tri
    # skeleton ~6 min for 200k; a part past it keeps its faces. A setting if assets need longer
    return 15 + target_faces / 300 + tris / 20_000  # tris: the worker decimates huge inputs first


class _Remesher:
    """QuadriFlow in a background Blender (remesh_worker.py), one part at a time. On some
    inputs it never returns (a car after Merge by Distance at 0.1 mm): a process can be
    killed at a time limit, an in-process call froze Blender for good. Esc stops it anytime."""
    name, symmetric = "QuadriFlow", True

    def __init__(self):
        self._proc, self._dir, self._jobs, self._crashes, self.timed_out = None, None, 0, 0, 0

    def run(self, faces, target_faces: int, symmetry: bool, progress):
        """Generator: yields `progress` while QuadriFlow works; returns the new mesh,
        or None if it failed or ran out of time."""
        budget =_time_limit(target_faces, sum(len(f.verts) - 2 for f in faces))
        if self._proc is None or self._proc.poll() is not None:
            self._dir = self._dir or tempfile.mkdtemp(prefix="asset_validator_")
            try:
                self._proc = subprocess.Popen(
                    [bpy.app.binary_path, "-b", "--factory-startup", "--python", str(_WORKER)],
                    stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, text=True,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except OSError as e:
                raise RuntimeError(f"Couldn't start a background Blender for QuadriFlow: {e}") from e
            budget += 10  # its own startup: ~4 s here
        self._jobs += 1
        src, dst = (os.path.join(self._dir, f"{self._jobs}_{kind}.npz") for kind in ("in", "out"))
        # In the mesh's own order: fed the same part in another order, QuadriFlow never returned
        faces = sorted(faces, key=lambda f: f.index)
        verts = sorted({v for f in faces for v in f.verts}, key=lambda v: v.index)
        index = {v: i for i, v in enumerate(verts)}
        np.savez(src, co=np.array([v.co[:] for v in verts], np.float32), sizes=np.array([len(f.verts) for f in faces]),
                 corners=np.array([index[v] for f in faces for v in f.verts]))
        try:
            self._proc.stdin.write(json.dumps({"in": src, "out": dst, "faces": target_faces, "symmetry": symmetry}) + "\n")
            self._proc.stdin.flush()
        except OSError:  # the worker died since the last part
            return self._crashed()
        deadline = time.monotonic() + budget
        while True:
            try:
                with np.load(dst) as data:
                    co, quads = data["co"], data["quads"]
                break
            except (FileNotFoundError, PermissionError):  # not there yet; on Windows an antivirus may hold it a moment
                pass
            if self._proc.poll() is not None:  # crashed on this part
                return self._crashed()
            if time.monotonic() > deadline:
                self._kill()
                self.timed_out += 1
                return None
            yield progress
        self._crashes = 0
        if not len(quads):
            return None
        mesh = bpy.data.meshes.new("_AssetValidator_part")
        mesh.from_pydata(co.tolist(), [], quads.tolist())
        return mesh

    def close(self):
        self._kill()
        if self._dir:
            shutil.rmtree(self._dir, ignore_errors=True)

    def _crashed(self):
        """The part fails; a worker that keeps exiting is broken itself, not QuadriFlow on the input."""
        self._kill()
        self._crashes += 1
        if self._crashes >= 3:
            raise RuntimeError("QuadriFlow's background Blender exited 3 times in a row — run Blender from a console to see why")
        return None

    def _kill(self):
        # ponytail: a worker stuck in QuadriFlow outlives a parent that is killed (not closed)
        # mid-part; tie it with a Windows job object / PR_SET_PDEATHSIG if that shows up
        if self._proc is not None:
            self._proc.kill()
            self._proc.wait()
            self._proc = None


class InstantMeshes(_Remesher):
    """Instant Meshes (BSD-3), the executable the user downloaded, one process per part.
    `crease` in degrees aligns the quads with hard edges: a cube's corners 6 mm off instead of 41."""
    name, symmetric = "Instant Meshes", False

    def __init__(self, path: str, crease: float):
        super().__init__()
        self.path, self.crease, self._worked = path, crease, False

    def run(self, faces, target_faces: int, symmetry: bool, progress):
        deadline = time.monotonic() + _time_limit(target_faces, sum(len(f.verts) - 2 for f in faces))
        self._dir = self._dir or tempfile.mkdtemp(prefix="asset_validator_")
        self._jobs += 1
        src, dst = (os.path.join(self._dir, f"{self._jobs}_{kind}.obj") for kind in ("in", "out"))
        verts = sorted({v for f in faces for v in f.verts}, key=lambda v: v.index)
        index = {v: i for i, v in enumerate(verts, 1)}
        with open(src, "w") as obj:
            obj.writelines(f"v {v.co.x!r} {v.co.y!r} {v.co.z!r}\n" for v in verts)
            obj.writelines("f " + " ".join(str(index[v]) for v in f.verts) + "\n" for f in faces)
        # Pure-quad mode subdivides its quad-dominant mesh once: -f N gives about 4N quads
        args = [self.path, src, "-o", dst, "-f", str(max(2, target_faces // 4)), "-d", "-c", f"{self.crease:g}"]
        if any(e.is_boundary for f in faces for e in f.edges):
            args.append("-b")
        try:
            self._proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError as e:
            raise RuntimeError(f"Couldn't start Instant Meshes ({self.path}): {e}") from e
        while self._proc.poll() is None:
            if time.monotonic() > deadline:
                self._kill()
                self.timed_out += 1
                return None
            yield progress
        exit_code, self._proc = self._proc.returncode, None
        if exit_code or not os.path.exists(dst):
            if not self._worked and self._jobs >= 3:  # a broken executable never succeeds; a hard part can fail alone
                raise RuntimeError(f"Instant Meshes failed on the first 3 parts (exit code {exit_code}) — check the executable in Preferences")
            return None
        while True:
            try:
                with open(dst) as obj:
                    lines = obj.read().splitlines()
                break
            except PermissionError:  # on Windows an antivirus may hold it a moment
                if time.monotonic() > deadline:
                    return None
                yield progress
        self._worked = True
        co, polys = [], []
        for line in lines:
            p = line.split()
            if p and p[0] == "v":
                co.append(tuple(map(float, p[1:4])))
            elif p and p[0] == "f":
                polys.append([int(c.split("/")[0]) - 1 for c in p[1:]])
        mesh = bpy.data.meshes.new("_AssetValidator_part")
        mesh.from_pydata(co, [], polys)
        mesh.validate()  # a third-party OBJ: from_pydata keeps out-of-range indices and repeated vertices
        if not mesh.polygons:
            bpy.data.meshes.remove(mesh)
            return None
        return mesh


def _part_mesh(bm, faces) -> bpy.types.Mesh:
    """New mesh with only `faces` of bm, all their data included."""
    keep = set(faces)
    part = bm.copy()
    part.faces.ensure_lookup_table()
    doomed = [f for f, original in zip(part.faces, bm.faces) if original not in keep]
    bmesh.ops.delete(part, geom=doomed, context="FACES")
    mesh = bpy.data.meshes.new("_AssetValidator_part")
    part.to_mesh(mesh)
    part.free()
    return mesh


def _repair_for_quadriflow(mesh: bpy.types.Mesh, merge_distance: float) -> list:
    """Fix what game/FBX meshes usually trip QuadriFlow on (loose or degenerate
    geometry, flipped faces, vertices split at seams and hard edges) and describe
    what's left. Welding is kept only if it helps: on thin shells (glass with
    thickness) it fuses the inner and outer layers instead."""
    def cleaned(weld):
        bm = bmesh.new()
        bm.from_mesh(mesh)
        if weld:
            bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=merge_distance)  # also drops duplicate faces
        bmesh.ops.dissolve_degenerate(bm, dist=merge_distance, edges=bm.edges)
        bmesh.ops.delete(bm, geom=[e for e in bm.edges if not e.link_faces], context="EDGES")
        bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        return bm, _manifold_problems(bm)

    welded, welded_problems = cleaned(weld=True)
    raw, raw_problems = cleaned(weld=False)
    weld_hurts = sum(welded_problems.values()) > sum(raw_problems.values())
    bm, counts = (raw, raw_problems) if weld_hurts else (welded, welded_problems)
    if any(counts.values()):
        _split_non_manifold(bm)
        counts = _manifold_problems(bm)
    bm.to_mesh(mesh)
    welded.free()
    raw.free()

    problems = [f"{n} {label}" for label, n in counts.items() if n]
    if problems and weld_hurts:
        problems.append(
            f"welding at {merge_distance:g} (local units) made it worse "
            f"({sum(welded_problems.values())} issues) — likely layers closer than that"
        )
    return problems


def _split_non_manifold(bm) -> None:
    """Cut the mesh open where QuadriFlow refuses it: edges shared by 3+ faces
    become borders (kept by use_preserve_boundary) and surfaces touching at one
    vertex get a vertex each. Only the remesh input changes, never the asset."""
    bmesh.ops.split_edges(bm, edges=[e for e in bm.edges if len(e.link_faces) > 2])
    for v in [v for v in bm.verts if not v.is_manifold and v.link_faces]:
        bmesh.utils.vert_separate(v, [])  # no edges: just separates the disjoint face fans


def _manifold_problems(bm) -> dict:
    return {
        "edge(s) shared by 3+ faces (overlapping or intersecting parts)":
            sum(1 for e in bm.edges if len(e.link_faces) > 2),
        "vertex(es) where separate surfaces touch at one point": sum(
            1 for v in bm.verts
            if not v.is_manifold and not v.is_boundary and all(len(e.link_faces) <= 2 for e in v.link_edges)
        ),
        "edge(s) between faces that can't be oriented consistently": sum(
            1 for e in bm.edges if len(e.link_loops) == 2 and e.link_loops[0].vert is e.link_loops[1].vert
        ),
    }


def feature_verts(bm: bmesh.types.BMesh, feature_angle: float = math.pi) -> set:
    """Vertices on open borders, seams, sharp edges, material or UV borders, or
    edges bent more than feature_angle — the ones that define the asset's shape."""
    uv_layers = list(bm.loops.layers.uv.values())
    verts = set()
    for edge in bm.edges:
        if _is_feature_edge(edge, uv_layers, feature_angle):
            verts.update(edge.verts)
    return verts


def _is_feature_edge(edge, uv_layers, feature_angle) -> bool:
    faces = edge.link_faces
    return (
        len(faces) != 2
        or edge.seam
        or not edge.smooth
        or faces[0].material_index != faces[1].material_index
        or edge.calc_face_angle(0.0) > feature_angle
        or _is_uv_border(edge, uv_layers)
    )


def _is_uv_border(edge, uv_layers) -> bool:
    """True if the two faces sharing `edge` disagree on the UVs of its vertices."""
    if len(edge.link_loops) != 2:
        return False
    loop_a, loop_b = edge.link_loops
    for layer in uv_layers:
        uvs_a = {loop_a.vert: loop_a[layer].uv, loop_a.link_loop_next.vert: loop_a.link_loop_next[layer].uv}
        uvs_b = {loop_b.vert: loop_b[layer].uv, loop_b.link_loop_next.vert: loop_b.link_loop_next[layer].uv}
        if any((uvs_a[v] - uvs_b[v]).length > _UV_EPSILON for v in edge.verts):
            return True
    return False


def _dissolve_flat_loops(bm, cfg) -> None:
    """Remove whole edge loops that run across flat, straight quad strips: the
    quads on each side merge into one quad, the shape and UVs don't move."""
    uv_layers = list(bm.loops.layers.uv.values())
    for _ in range(_MAX_DISSOLVE_PASSES):
        def candidate(edge):
            return (
                len(edge.link_faces) == 2
                and all(len(f.verts) == 4 for f in edge.link_faces)
                and edge.calc_face_angle(math.pi) < cfg["flat"]
                and not _is_feature_edge(edge, uv_layers, cfg["flat"])
            )

        seen, used_verts, batch = set(), set(), []
        for edge in bm.edges:
            if edge in seen or not candidate(edge):
                continue
            loop = _edge_loop(edge, candidate)
            seen.update(loop or (edge,))
            if not loop:
                continue
            verts = {v for e in loop for v in e.verts}
            if verts & used_verts:
                continue  # crossing a loop already picked this pass would leave a hole
            loop_set = set(loop)
            if all(_straight_through(v, loop_set, uv_layers, cfg["flat"]) for v in verts):
                batch.extend(loop)
                used_verts |= verts
        if not batch:
            return
        bmesh.ops.dissolve_edges(bm, edges=batch, use_verts=True, use_face_split=False)


def _edge_loop(start, candidate):
    """Edges of the loop through `start`, or None unless every edge is a candidate
    and the loop closes or ends on open borders (never on a pole)."""
    edges = [start]
    for v in start.verts:
        edge = start
        while True:
            if v.is_boundary:
                if len(v.link_edges) != 3:
                    return None
                break
            if len(v.link_edges) != 4:
                return None
            faces = set(edge.link_faces)
            opposite = [e for e in v.link_edges if e is not edge and not faces & set(e.link_faces)]
            if len(opposite) != 1:
                return None
            edge = opposite[0]
            if edge is start:
                return edges  # closed loop
            if not candidate(edge):
                return None
            edges.append(edge)
            v = edge.other_vert(v)
    return edges


def _straight_through(v, loop_set, uv_layers, limit) -> bool:
    """After the loop goes, v sits between its two remaining edges: they must be
    collinear in 3D, and in UV on each side of the loop, or dissolving v would
    bend the shape/UVs. The rails may be seams — each side is checked on its own."""
    rails = [e for e in v.link_edges if e not in loop_set]
    if len(rails) != 2:
        return False
    a, b = (e.other_vert(v) for e in rails)
    if _bend(a.co - v.co, b.co - v.co) > limit:
        return False
    for edge in v.link_edges:
        if edge not in loop_set:
            continue
        face_a, face_b = edge.link_faces  # merge into one face; each holds one rail at v
        for layer in uv_layers:
            uv = _loop_uv(face_a, v, layer)
            ends = [_loop_uv(f, _rail_end(f, v, edge), layer) for f in (face_a, face_b)]
            if _bend((ends[0] - uv).to_3d(), (ends[1] - uv).to_3d()) > limit:
                return False
    return True


def _rail_end(face, v, loop_edge):
    rail = next(e for e in face.edges if v in e.verts and e is not loop_edge)
    return rail.other_vert(v)


def _loop_uv(face, vert, layer):
    return next(loop[layer].uv for loop in face.loops if loop.vert is vert)


def _bend(d1: Vector, d2: Vector) -> float:
    if d1.length == 0 or d2.length == 0:
        return math.pi
    return math.pi - d1.angle(d2)


def _relax(bm, surface: "Surface", cfg) -> None:
    """Laplacian smoothing projected back onto the original surface: evens out
    the edge flow tangentially without changing the shape."""
    pinned = feature_verts(bm, cfg["feature"])
    bm.normal_update()
    min_dot = math.cos(cfg["feature"])
    free = []  # each free vertex with its normal and the UV island it starts on, which it must stay on
    for v in bm.verts:
        start = None if v in pinned or not v.link_edges else surface.nearest_on(v.co, v.normal, None, min_dot, 0.0)
        if start is not None:
            free.append((v, v.normal.copy(), surface.islands[start[2]]))
    tris = [None] * len(free)  # the source triangle each vertex last landed on
    for _ in range(cfg["iterations"]):
        targets = [sum((e.other_vert(v).co for e in v.link_edges), Vector()) / len(v.link_edges) for v, _, _ in free]
        for i, ((v, normal, island), target) in enumerate(zip(free, targets)):
            co = v.co.lerp(target, cfg["factor"])
            hit = surface.nearest_on(co, normal, island, min_dot, (co - v.co).length)
            if hit is not None:
                v.co, tris[i] = hit[0], hit[2]
    uv_layers = list(bm.loops.layers.uv.values())
    for (v, _, _), tri in zip(free, tris):
        if tri is None:
            continue  # never moved: its UVs are still right
        for layer_idx, layer in enumerate(uv_layers):
            uv = surface.uv_at(v.co, tri, layer_idx)
            for loop in v.link_loops:
                loop[layer].uv = uv


class Surface:
    """Triangulated snapshot of a mesh to project onto and sample UVs/materials from."""

    def __init__(self, mesh: bpy.types.Mesh):
        # ponytail: face_islands costs ~6 s per million faces (a 2.5M-face LOD source: 23 -> 40 s of Clean Topology);
        # loose parts instead (no UV sort) if that matters, at the price of islands within one part
        islands = face_islands(mesh, mesh.uv_layers[0]) if mesh.uv_layers else np.zeros(len(mesh.polygons), dtype=np.int64)
        bm = bmesh.new()
        bm.from_mesh(mesh)
        poly = bm.faces.layers.int.new("_AssetValidator_poly")
        for i, face in enumerate(bm.faces):
            face[poly] = i
        bmesh.ops.triangulate(bm, faces=bm.faces)
        self.islands = [int(islands[face[poly]]) for face in bm.faces]  # UV0 island per triangle
        layers = list(bm.loops.layers.uv.values())
        self.tris = [
            (
                [loop.vert.co.copy() for loop in face.loops],
                [[loop[layer].uv.to_3d() for loop in face.loops] for layer in layers],
                face.material_index,
            )
            for face in bm.faces
        ]
        self.bvh = BVHTree.FromBMesh(bm)
        bm.free()

    def nearest(self, co):
        hit = self.bvh.find_nearest(co)
        return None if hit[0] is None else hit

    def nearest_on(self, co, normal, island, min_dot, reach):
        """Nearest point on a triangle of `island` (None: any) facing like `normal`, and above or below `co`, within
        `reach` unless the nearest of all is one: inside a thin wall, or a part inside another, the nearest is another
        surface. One beside `co` is the island's border: moving there flattened the face between onto a seam."""
        def own(hit):
            return (hit[0] is not None and hit[1].dot(normal) >= min_dot and island in (None, self.islands[hit[2]])
                    and abs((hit[0] - co).dot(normal)) >= min_dot * hit[3])

        hit = self.bvh.find_nearest(co)
        if own(hit):
            return hit
        return min(filter(own, self.bvh.find_nearest_range(co, reach)), key=lambda h: h[3], default=None)

    def uv_at(self, co, tri_index, layer_idx):
        corners, uvs, _ = self.tris[tri_index]
        if layer_idx >= len(uvs):
            return Vector((0.0, 0.0))
        uv = barycentric_transform(co, *corners, *uvs[layer_idx])
        if any(math.isnan(c) or math.isinf(c) for c in uv):  # zero-area source triangle
            return min(zip(corners, uvs[layer_idx]), key=lambda cu: (cu[0] - co).length)[1].to_2d()
        return uv.to_2d()

    def resample_faces(self, bm: bmesh.types.BMesh) -> None:
        """Project verts onto the surface, then give every face the material and UVs of
        the triangle under its center — one source island per face, so none straddles a seam."""
        for v in bm.verts:
            hit = self.nearest(v.co)
            if hit is not None:
                v.co = hit[0]
        layer_count = len(self.tris[0][1]) if self.tris else 0
        while len(bm.loops.layers.uv) < layer_count:
            bm.loops.layers.uv.new()
        layers = list(bm.loops.layers.uv.values())
        for face in bm.faces:
            hit = self.nearest(face.calc_center_median())
            if hit is None:
                continue
            face.material_index = self.tris[hit[2]][2]
            for layer_idx, layer in enumerate(layers):
                for loop in face.loops:
                    loop[layer].uv = self.uv_at(loop.vert.co, hit[2], layer_idx)


def transfer_normals(mesh: bpy.types.Mesh, source: bpy.types.Object, scene: bpy.types.Scene = None) -> None:
    """Custom normals of `source` (evaluated, same local space) written into `mesh` in place, so linked
    duplicates keep sharing it. Read on a copy with each face split off and shrunk 1%: a corner on a hard edge
    touches both faces and the transfer took either (a cube came out 90° off); NEAREST_POLYNOR steps LODs."""
    starts = read_array(mesh.polygons, "loop_start", dtype=np.int64)
    sizes = read_array(mesh.polygons, "loop_total", dtype=np.int64)
    corners = read_array(mesh.vertices, "co", 3, np.float64)[read_array(mesh.loops, "vertex_index", dtype=np.int64)]
    corners += (np.repeat(np.add.reduceat(corners, starts) / sizes[:, None], sizes, axis=0) - corners) * 0.01
    probe = bpy.data.meshes.new("_AssetValidator_normals_probe")  # one vertex per corner, same corner order
    probe.vertices.add(len(corners))
    probe.vertices.foreach_set("co", corners.astype(np.float32).ravel())
    probe.loops.add(len(corners))
    probe.loops.foreach_set("vertex_index", np.arange(len(corners), dtype=np.int32))
    probe.polygons.add(len(starts))
    probe.polygons.foreach_set("loop_start", starts.astype(np.int32))
    probe.update(calc_edges=True)
    holder = bpy.data.objects.new("_AssetValidator_normals", probe)
    (scene or bpy.context.scene).collection.objects.link(holder)
    try:
        transfer = holder.modifiers.new("normals", "DATA_TRANSFER")
        transfer.object = source
        transfer.use_object_transform = False
        transfer.use_loop_data = True
        transfer.data_types_loops = {"CUSTOM_NORMAL"}
        transfer.loop_mapping = "POLYINTERP_NEAREST"
        baked = bake_mesh(holder, scene_depsgraph(scene) if scene else None)
    finally:
        bpy.data.objects.remove(holder)
        bpy.data.meshes.remove(probe)
    try:
        normals = read_array(baked.corner_normals, "vector", 3)
    finally:
        bpy.data.meshes.remove(baked)
    mesh.normals_split_custom_set(normals.tolist())  # a list: 6x faster than the numpy array at 1M tris


def set_flow(bm: bmesh.types.BMesh, tension: float = 1.0, iterations: int = 1) -> dict:
    """In place: each vertex of the selected edges moves onto the curve its neighbours across the loop follow.
    The curve is a cubic Bezier from a to b (v's ring neighbours) whose end tangents come from the circles
    through (a', a, b) and (a, b, b'), with circular-arc handles: a hunk of a circle comes back exactly (the
    4-point rule fell 1.2 % short on a 32-segment sphere). v keeps its spot along the chord a-b.
    Returns {"moved": n, <skip reason>: n, ...}."""
    counts = {"moved": 0}
    plan = []
    for v in {v for e in bm.edges if e.select for v in e.verts}:
        reason, ring = _flow_ring(v)
        if reason:
            counts[reason] = counts.get(reason, 0) + 1
        else:
            plan.append((v, ring))
    for _ in range(iterations):  # all from the old positions, then moved together
        moved = [(v, co) for v, ring in plan if (co := _flow_point(*(p.co for p in ring), v.co, tension)) is not None]
        for v, co in moved:
            v.co = co
        counts["moved"] = len(moved)
    return counts


def _opposite(v, edge):
    """The edge across v from `edge` (sharing no face with it), or None at a pole or a border."""
    if v.is_boundary or len(v.link_edges) != 4:
        return None
    faces = set(edge.link_faces)
    across = [e for e in v.link_edges if e is not edge and not faces & set(e.link_faces)]
    return across[0] if len(across) == 1 else None


def _flow_ring(v):
    """(skip reason, None) or (None, (a', a, b, b')): v's neighbours across its selected loop."""
    if v.is_boundary or len(v.link_edges) != 4:
        return "at a pole or border", None
    # Marked sharp only (Hard Surface Prep marks them by angle): a sunk loop is a fold too, past 30° on a sphere
    if any(e.select and not e.smooth for e in v.link_edges):
        return "on a hard edge", None
    pairs = {frozenset((e, _opposite(v, e))) for e in v.link_edges}
    cross = [pair for pair in pairs if None not in pair and not any(e.select for e in pair)]
    if not cross:  # v has a selected edge, so at most one pair is free of them
        return "where loops cross", None
    ring = []
    for e in cross[0]:
        a = e.other_vert(v)
        beyond = _opposite(a, e)
        if beyond is None:
            return "where the ring across is too short", None
        ring.append((beyond.other_vert(a), a))
    (a2, a), (b2, b) = ring
    if a2 is b:  # a 3-vertex ring (a triangular prism): no curve, v went onto the chord and its faces flattened
        return "where the ring across is too short", None
    return None, (a2, a, b, b2)


def _circle_tangent(p: Vector, q: Vector, r: Vector) -> Vector:
    """Unit tangent at q, toward r, of the circle through p, q, r; the chord p-r when they're in a line."""
    u, w = p - q, r - q
    n = u.cross(w)
    if n.length <= 1e-9 * u.length * w.length:
        t = r - p
    else:
        centre = q + (n.cross(u) * w.length_squared + w.cross(n) * u.length_squared) / (2 * n.length_squared)
        t = n.cross(q - centre)
        if t.dot(r - p) < 0:
            t = -t
    return t.normalized()


def _flow_point(a2: Vector, a: Vector, b: Vector, b2: Vector, v: Vector, tension: float):
    """v's place on the Bezier from a to b, or None when the points are degenerate (stacked)."""
    chord = (b - a).length
    if min(chord, (a - a2).length, (b2 - b).length) < 1e-9:
        return None
    ta, tb = _circle_tangent(a2, a, b), _circle_tangent(a, b, b2)
    phi = ta.angle(tb, 0.0)
    # the handle length a circular arc of angle phi needs; a straight span (phi 0) has chord / 3
    h = chord / 3 if phi < 1e-6 else 4 / 3 * math.tan(phi / 4) * chord / (2 * math.sin(phi / 2))
    # along the chord, so the sag v sits off the curve by doesn't pull it toward the middle (3 % of the step)
    t = min(1.0, max(0.0, (v - a).dot(b - a) / chord ** 2))
    p1, p2 = a + ta * h, b - tb * h
    curve = a * (1 - t) ** 3 + p1 * (3 * (1 - t) ** 2 * t) + p2 * (3 * (1 - t) * t ** 2) + b * t ** 3
    # Tension scales the bulge off the chord, not the handles: shorter handles moved the curve's t along the
    # chord too, and a vertex at 0.3 slid to 0.216 at tension 0
    straight = a + (b - a) * t
    return straight + (curve - straight) * tension

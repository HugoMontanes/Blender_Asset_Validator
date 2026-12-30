"""Builds demo/Showroom.blend from code alone (no third-party assets), one row per collection: every check on
an object made to trip it, then each tool next to its result. Fails if a station doesn't show its label:
    blender -b --factory-startup --python-exit-code 1 --python demo/build_showroom.py [-- out.blend]"""
import json
import math
import os
import sys

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import blender_asset_validator as bav  # noqa: E402
from blender_asset_validator.checks.transforms import check_pivot  # noqa: E402
from blender_asset_validator.operations.heatmap import shown_colors  # noqa: E402
from blender_asset_validator.operations.uvs import median_density, uv_stats  # noqa: E402

OUT = sys.argv[sys.argv.index("--") + 1] if "--" in sys.argv else os.path.join(REPO, "demo", "Showroom.blend")
SPACING, PER_LINE, LINE_GAP, ROW_GAP = 3.0, 9, 4.5, 6.0


def material(name, color):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (*color, 1)
    mat.diffuse_color = (*color, 1)
    return mat


def mesh(name, fill, mat=None, uvs=True, smooth=False):
    bm = bmesh.new()
    if uvs:
        bm.loops.layers.uv.new("UVMap")
    fill(bm)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if mat is not None:
        me.materials.append(mat)
    for p in me.polygons:
        p.use_smooth = smooth
    return bpy.data.objects.new(name, me)


def label(text, location, size, collection):
    curve = bpy.data.curves.new(f"Label_{len(bpy.data.curves)}", "FONT")
    curve.body, curve.size, curve.align_x = text, size, "CENTER" if size < 0.4 else "RIGHT"  # a title ends before the first slot
    curve.materials.append(bpy.data.materials.get("Label") or material("Label", (0.92, 0.92, 0.92)))
    obj = bpy.data.objects.new(curve.name, curve)
    obj.location, obj.rotation_euler = location, (math.radians(70), 0, 0)  # stood up towards the camera
    collection.objects.link(obj)
    return obj


class Row:
    def __init__(self, title, color, top):
        self.collection = bpy.data.collections.new(title)
        bpy.context.scene.collection.children.link(self.collection)
        self.top, self.count, self.mat = top, 0, material(title + "_Mat", color)
        label(title, (-1.8, top, 0), 0.6, self.collection)

    def slot(self, caption):
        """The next free spot, PER_LINE to a line, with its caption under it (self.caption, to add to it later)."""
        x, y = self.count % PER_LINE * SPACING, self.top - self.count // PER_LINE * LINE_GAP
        self.count += 1
        self.caption = label(caption, (x, y - 1.3, 0), 0.18, self.collection)
        return x, y, 0.0

    def add(self, obj, caption):
        self.collection.objects.link(obj)
        obj.location = self.slot(caption)
        return obj

    def below(self):
        return self.top - (max(self.count, 1) - 1) // PER_LINE * LINE_GAP - ROW_GAP


def cube(size=1.0):
    return lambda bm: bmesh.ops.create_cube(bm, size=size, calc_uvs=True)


def cylinder(segments=16, depth=1.4, radius=0.5, caps=True, tris=True):
    return lambda bm: bmesh.ops.create_cone(bm, cap_ends=caps, cap_tris=tris, segments=segments, radius1=radius,
                                            radius2=radius, depth=depth, calc_uvs=True)


def grid(n=8, size=0.8):
    return lambda bm: bmesh.ops.create_grid(bm, x_segments=n, y_segments=n, size=size, calc_uvs=True)


def then(fill, edit):
    def run(bm):
        fill(bm)
        bm.verts.ensure_lookup_table(); bm.edges.ensure_lookup_table(); bm.faces.ensure_lookup_table()
        edit(bm)
    return run


def shifted_uvs(bm):
    """Every face on a square shifted a little from the last: they overlap without lying exactly on each
    other (exact stacks, like foliage cards, are allowed)."""
    layer = bm.loops.layers.uv.active
    for i, f in enumerate(bm.faces):
        for loop, (u, v) in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
            loop[layer].uv = (0.1 + 0.05 * i + 0.4 * u, 0.1 + 0.05 * i + 0.4 * v)


def uneven_texels(bm):  # each face its own UV cell, the top one 5x smaller: one asset, two texel densities
    layer = bm.loops.layers.uv.active
    for i, f in enumerate(bm.faces):
        size = 0.04 if f.normal.z > 0.5 else 0.2
        ox, oy = (i % 3) * 0.3 + 0.05, (i // 3) * 0.3 + 0.05
        for loop, (u, v) in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
            loop[layer].uv = (ox + u * size, oy + v * size)


def collapse_some(bm):
    for f in list(bm.faces)[::9]:
        center = f.calc_center_median()
        for v in f.verts:
            v.co = center


def blob(name, mat, subdivisions=4):
    def fill(bm):
        bmesh.ops.create_icosphere(bm, subdivisions=subdivisions, radius=0.7, calc_uvs=True)
        for v in bm.verts:
            v.co *= 1 + 0.15 * math.sin(5 * v.co.x) * math.cos(4 * v.co.z)
    return mesh(name, fill, mat, smooth=True)


def build_checks(row):
    m = row.mat
    stations = [
        (mesh("CrateNgons", cylinder(8, tris=False), m), "ngons", "N-gon caps"),
        (mesh("BarrelFlipped", then(cylinder(16), lambda bm: bmesh.ops.reverse_faces(bm, faces=bm.faces[3:6])), m),
         "normals", "3 faces facing inward"),
        (mesh("PipeNonManifold", then(cylinder(12, caps=False), lambda bm: bm.faces.new(
            (*next(e for e in bm.edges if len(e.link_faces) == 2).verts, bm.verts.new((1.0, 0, 0))))), m),
         "manifold", "Edge with 3 faces"),
        (mesh("PanelDegenerate", then(grid(), collapse_some), m), "geometry_cleanup", "Degenerate faces"),
        (mesh("PropTransforms", cube(), m), "transforms", "Unapplied scale, rotation"),
        (mesh("RockOverBudget", lambda bm: bmesh.ops.create_icosphere(bm, subdivisions=7, radius=0.6, calc_uvs=True), m, smooth=True),
         "polycount", "82k tris, budget 50k"),
        (mesh("SignNoMaterial", grid(2)), "materials", "No material"),
        (mesh("BoxOverlappingUVs", then(cube(), shifted_uvs), m), "uvs", "Overlapping UVs"),
        (mesh("TileWarpedQuads", then(grid(6), lambda bm: [setattr(v.co, "z", 0.12 * (i % 2 * 2 - 1)) for i, v in enumerate(bm.verts)]), m),
         "topology", "Warped quads"),
        (mesh("LampHardEdges", then(cylinder(24), lambda bm: [setattr(e, "smooth", False) for e in list(bm.edges)[::5]]), m, smooth=True),
         "shading", "Hard edges off seams"),
        (mesh("ColumnPoles", lambda bm: bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=0.6, calc_uvs=True), m, smooth=True),
         "topology", "24-edge poles"),
        (mesh("WallDuplicateFaces", grid(3), m), "mesh_data", "Duplicate faces"),
        (mesh("crate legacy.001", cube(), m), "naming", "Not PascalCase"),
        (mesh("CrateUnevenTexels", then(cube(), uneven_texels), m), "uv_layout", "Uneven texel density"),
        (mesh("UCX_Missing_01", cube(1.1)), "collisions", "UCX of a missing mesh"),
        (mesh("Antenna_high", cylinder(32, depth=1.2, radius=0.08), m, smooth=True), "bake_pairs", "High-poly with no low"),
        (mesh("PlanksZFighting", lambda bm: [bmesh.ops.translate(bm, vec=(x, 0, 0), verts=bmesh.ops.create_cube(
            bm, size=0.8, calc_uvs=True)["verts"]) for x in (-0.2, 0.2)], m), "surface", "Faces on each other"),
        (mirror_open(m), "modifiers", "Mirror without Merge"),
        (mesh("Screw", cylinder(12, depth=0.003, radius=0.001), m), "size", "3 mm across: units?\n(zoom in)"),
        (off_pivot("LampOffPivot", m), "pivot", "Origin 2 m below it"),
        (mesh("CrateLightmap", then(cube(), stacked_lightmap), m), "lightmap_uv", "Lightmap UV overlaps"),
        (many_materials(m), "materials", "5 materials, budget 4"),
        (mesh("PosterMissingTex", grid(2), texture_material("M_Poster", "//textures/T_Poster_D.png")),
         "materials", "Texture file missing"),
        (mesh("PebbleDense", lambda bm: bmesh.ops.create_icosphere(bm, subdivisions=6, radius=0.5, calc_uvs=True), m, smooth=True),
         "micro_triangles", "20k tris, no LODs:\nmicro-triangles far away"),
        (socket_orphan(), "sockets", "SOCKET_ with no parent"),
        (mesh("CrateClean", cube(), m), None, "Reference: no errors"),
    ]
    by_name = {obj.name: obj for obj, _, _ in stations}
    wall = by_name["WallDuplicateFaces"].data  # half its faces again: what Blender's validate calls duplicates
    verts, faces = [v.co[:] for v in wall.vertices], [list(p.vertices) for p in wall.polygons]
    wall.clear_geometry()
    wall.from_pydata(verts, [], faces + faces[::2])
    for obj, _, caption in stations:
        row.add(obj, caption)
    by_name["LampOffPivot"].location.z -= 2.0  # the geometry stays in its slot, the origin goes 2 m under it
    by_name["PropTransforms"].scale, by_name["PropTransforms"].rotation_euler = (1.6, 1.0, 0.6), (0, 0, math.radians(30))
    return [(obj, check) for obj, check, _ in stations]


def off_pivot(name, mat):
    return mesh(name, then(cube(0.6), lambda bm: bmesh.ops.translate(bm, vec=(0, 0, 2.0), verts=bm.verts)), mat)


def mirror_open(mat):
    half = mesh("PipeMirrorOpen", then(cylinder(24, depth=1.2), lambda bm: bmesh.ops.delete(
        bm, geom=[v for v in bm.verts if v.co.x < -1e-4], context="VERTS")), mat)
    m = half.modifiers.new("Mirror", "MIRROR")
    m.use_clip, m.use_mirror_merge = False, False
    return half


def stacked_lightmap(bm):  # UV1 with every face on the same square: what copying a stacked UV0 leaves
    layer = bm.loops.layers.uv.new("Lightmap")
    for f in bm.faces:
        for loop, uv in zip(f.loops, ((0, 0), (1, 0), (1, 1), (0, 1))):
            loop[layer].uv = uv


def many_materials(mat):
    # All named M_: the row's material lacks Unreal's prefix, which is a materials warning of its own
    obj = mesh("CrateFiveMaterials", cube(), material("M_Crate1", mat.diffuse_color[:3]))
    for i, color in enumerate(((0.3, 0.5, 0.8), (0.8, 0.8, 0.3), (0.4, 0.8, 0.4), (0.8, 0.3, 0.7))):
        obj.data.materials.append(material(f"M_Crate{i + 2}", color))
    for p in obj.data.polygons:
        p.material_index = p.index % 5
    return obj


def texture_material(name, path):
    mat = material(name, (0.6, 0.6, 0.6))
    node = mat.node_tree.nodes.new("ShaderNodeTexImage")
    node.image = bpy.data.images.new(name.replace("M_", "T_"), 4, 4)
    node.image.source, node.image.filepath = "FILE", path
    return mat


def socket_orphan():
    socket = bpy.data.objects.new("SOCKET_Orphan", None)
    socket.empty_display_type, socket.empty_display_size = "ARROWS", 0.5
    return socket


def build_hard_surface(row, config):
    from blender_asset_validator.operations import hard_surface, uvs

    def crate(name):
        def fill(bm):
            bmesh.ops.create_cube(bm, size=1.0)
            bmesh.ops.inset_individual(bm, faces=bm.faces[:], thickness=0.08, depth=-0.04)  # recessed panels
        return mesh(name, fill, row.mat, uvs=False)

    row.add(crate("SciFiCrate"), "Before: no UVs")
    prepped = row.add(crate("SciFiCrate_Prepped"), "Prep + Bevel")
    hard_surface.prep_mesh(prepped, config, math.radians(30), bevel=True)
    hard_surface.add_modifiers(prepped, 2)
    row.add(mesh("Canister", cylinder(32, tris=False), row.mat, uvs=False, smooth=True), "Before: no UVs")
    unwrapped = row.add(mesh("Canister_Unwrapped", cylinder(32, tris=False), row.mat, uvs=False, smooth=True), "Auto Unwrap")
    uvs.auto_unwrap(unwrapped, config)
    from blender_asset_validator.operations import bake
    gear = row.add(mesh("Gear", gear_shape, row.mat, uvs=False), "Low: a gear")
    bake.make_high(gear, config, 0.9, 2)
    high = bpy.data.objects["Gear_high"]
    high.hide_set(False)
    high.location = row.slot("Make SubD High")
    return prepped, unwrapped, high


def gear_shape(bm):
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=24, radius1=0.55, radius2=0.55, depth=0.3)
    bm.faces.ensure_lookup_table()
    sides = [f for f in bm.faces if abs(f.normal.z) < 0.1][::2]
    bmesh.ops.inset_individual(bm, faces=sides, thickness=0.0, depth=0.15)  # every other side out: the teeth


def build_uvs(row, config):
    from blender_asset_validator.operations import uvs
    checker = material("M_Checker", (0.8, 0.8, 0.8))
    tex = checker.node_tree.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.new("T_Checker_D", 1024, 1024)
    tex.image.generated_type = "UV_GRID"  # generated: saved as its settings, no file
    checker.node_tree.links.new(tex.outputs["Color"], checker.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    small = lambda bm: (cube()(bm), [setattr(l[bm.loops.layers.uv.active], "uv", l[bm.loops.layers.uv.active].uv * 0.25)
                                     for f in bm.faces for l in f.loops])
    seen = "\n(Solid > Texture shows it)"
    row.add(mesh("CrateBlurry", small, checker), "Before: 128 px/m" + seen)
    dense = row.add(mesh("CrateTexel", small, checker), "Set Texel Density: 512" + seen)
    uvs.set_texel_density(dense, 512, config)

    trim = material("M_Trim_Metal", (0.6, 0.6, 0.6))
    tex = trim.node_tree.nodes.new("ShaderNodeTexImage")
    tex.image = trim_image()
    trim.node_tree.links.new(tex.outputs["Color"], trim.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
    ledge = lambda bm: (bmesh.ops.create_cube(bm, size=1.0, calc_uvs=True), bmesh.ops.scale(bm, vec=(2.4, 0.3, 0.3), verts=bm.verts))
    row.add(mesh("Ledge", ledge, trim), "Before: box UVs" + seen)
    mapped = row.add(mesh("LedgeTrim", ledge, trim), "Map to Trim: strip 2" + seen)
    bpy.context.view_layer.objects.active = mapped
    for p in mapped.data.polygons:
        p.select = True
    bpy.ops.object.mode_set(mode="EDIT")
    uvs.map_to_trim(mapped, 2, config)
    bpy.ops.object.mode_set(mode="OBJECT")
    return dense, mapped


TRIM_STRIPS = [[0.75, 1.0], [0.5, 0.75], [0.25, 0.5], [0.0, 0.25]]


def trim_image():
    """A trim sheet: TRIM_STRIPS as four coloured bands with a groove pattern, packed into the .blend."""
    import numpy as np
    size = 256
    v, u = np.mgrid[0:size, 0:size] / size
    colors = np.array([(0.7, 0.3, 0.2), (0.3, 0.6, 0.8), (0.8, 0.7, 0.3), (0.4, 0.7, 0.4)])
    band = np.minimum(((1 - v) * 4).astype(int), 3)  # row 0 is the bottom: strip 1 at the top
    shade = 0.75 + 0.25 * (np.sin(u * 40) > 0)
    rgba = np.concatenate([colors[band] * shade[..., None], np.ones((size, size, 1))], axis=2)
    image = bpy.data.images.new("T_TrimSheet_D", size, size)
    image.pixels.foreach_set(rgba.astype(np.float32).ravel())
    image.pack()
    return image


def trim_fits(obj, strip=2):
    v0, v1 = TRIM_STRIPS[strip - 1]
    return all(v0 - 1e-3 <= d.uv.y <= v1 + 1e-3 for d in obj.data.uv_layers[0].data)


def build_collisions(row, config):
    from blender_asset_validator.operations import collision
    hydrant = lambda bm: (cylinder(16, depth=1.0, radius=0.3)(bm), bmesh.ops.translate(
        bm, vec=(0, 0, 0.6), verts=bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.3)["verts"]))
    made = []
    for shape in ("HULL", "BOX", "CAPSULE", "SPHERE"):
        name = f"Hydrant{shape.title()}"
        made.append(collision.generate_collision(row.add(mesh(name, hydrant, row.mat), f"Generate Collision: {shape.title()}"), shape, config))
    arch = row.add(mesh("Arch", arch_shape, row.mat), "Decompose (CoACD)")
    hulls = decompose(arch, config, collision)
    row.caption.data.body += f": {len(hulls)} hulls"
    return made, hulls


def arch_shape(bm):  # a U: concave, so one hull would fill the opening
    for x, sx, sz, z in ((-0.7, 0.3, 1.4, 0.7), (0.7, 0.3, 1.4, 0.7), (0, 1.7, 0.3, 1.55)):
        verts = bmesh.ops.create_cube(bm, size=1.0, calc_uvs=True)["verts"]
        bmesh.ops.scale(bm, vec=(sx, 0.4, sz), verts=verts)
        bmesh.ops.translate(bm, vec=(x, 0, z - 0.7), verts=verts)


def decompose(obj, config, collision):
    """CoACD from this platform's wheel, unpacked fresh into a temp folder (a half-unpacked one can't be reused)."""
    import glob
    import tempfile
    import zipfile
    from blender_asset_validator.operations.uvs import finish
    tag = {"win32": "win_amd64", "linux": "manylinux", "darwin": "macosx"}.get(sys.platform, sys.platform)
    wheels = glob.glob(os.path.join(REPO, "blender_asset_validator", "wheels", f"coacd-*{tag}*.whl"))
    if not wheels:
        raise SystemExit(f"SHOWROOM FAIL no CoACD wheel for {sys.platform} in blender_asset_validator/wheels (row 09)")
    site = tempfile.mkdtemp(prefix="asset_validator_showroom_coacd_")
    zipfile.ZipFile(wheels[0]).extractall(site)
    return finish(collision.decompose_steps(obj, config, site))


def build_fix_all(row, config):
    from blender_asset_validator.core import engine, waivers
    def mess(bm):
        cylinder(16)(bm)
        bm.faces.ensure_lookup_table()
        bmesh.ops.reverse_faces(bm, faces=bm.faces[2:8])
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
    seen = "\n(Overlays > Face Orientation)"
    broken = row.add(mesh("BarrelBroken", mess, row.mat), "Before: flipped faces, unused slot" + seen)
    fixed = row.add(mesh("BarrelFixed", mess, row.mat), "After Fix All" + seen)
    for obj in (broken, fixed):
        obj.data.materials.append(material(f"M_Unused_{obj.name}", (1, 0, 1)))
    for _ in range(2):  # Fix All's second pass: a repaired mesh's own checks run only then
        for r in engine.run_validation(config, [fixed]):
            if r.fix is not None:
                r.fix()
    accepted = row.add(mesh("LampStylised", then(cylinder(24), lambda bm: [setattr(e, "smooth", False) for e in list(bm.edges)[::5]]),
                            row.mat, smooth=True), "Warning accepted,\nwith its reason")
    for r in engine.run_validation(config, [accepted]):
        if r.check_name == "shading":
            waivers.set_waiver(r, "Faceted on purpose: stylised prop")
    return broken, fixed, accepted


def build_modular(row):
    def slab(sx, sy, sz):
        return lambda bm: (bmesh.ops.create_cube(bm, size=1.0, calc_uvs=True), bmesh.ops.scale(bm, vec=(sx, sy, sz), verts=bm.verts),
                           bmesh.ops.translate(bm, vec=(0, 0, sz / 2), verts=bm.verts))
    good = row.add(mesh("KitWall_2x2", slab(2.0, 0.2, 2.0), row.mat), "Kit wall 2 x 2 m: fits")
    off = row.add(mesh("KitWall_Offgrid", slab(2.05, 0.2, 2.0), row.mat), "2.05 m wide: off the 1 m grid")
    floor = row.add(mesh("KitFloor_Hole", then(grid(4, 1.0), lambda bm: bmesh.ops.delete(
        bm, geom=[f for f in bm.faces if f.calc_center_median().length < 0.5], context="FACES")), row.mat), "Hole inside the piece")
    return [(good, None), (off, "modular"), (floor, "modular")]


def build_topology(row, config):
    from blender_asset_validator.operations import topology
    from blender_asset_validator.operations.topology import set_flow
    row.add(blob("Blob", row.mat), "Before: all triangles")
    cleaned = row.add(blob("Blob_Cleaned", row.mat), "Clean Topology")
    topology.clean_topology(cleaned, config)
    source = row.add(blob("Blob_ForRetopo", row.mat), "Retopologize: quads")
    retopo, _ = topology.retopologize(source, 0.5, False, 1e-4)
    for c in retopo.users_collection:
        c.objects.unlink(retopo)
    row.collection.objects.link(retopo)
    retopo.location = source.location  # in its source's place: the source is hidden
    source.hide_set(True)

    def sunken(bm):  # a sphere with one parallel pushed in, left selected for Set Flow (as a flattening bevel leaves it)
        bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=12, radius=0.6, calc_uvs=True)
        ring = [v for v in bm.verts if abs(v.co.z - 0.6 * math.cos(math.radians(75))) < 1e-4]
        for v in ring:
            v.co.xy *= 0.8
        for e in bm.edges:
            e.select = all(v in ring for v in e.verts)
        for v in ring:
            v.select = True
    row.add(mesh("FlowSphere", sunken, row.mat, smooth=True), "Before: sunken loop")
    flowed = row.add(mesh("FlowSphere_Fixed", sunken, row.mat, smooth=True), "Set Flow")
    bm = bmesh.new()
    bm.from_mesh(flowed.data)
    set_flow(bm)
    bm.to_mesh(flowed.data)
    bm.free()
    return cleaned, retopo, flowed


def build_lods(row, config):
    from blender_asset_validator.operations import lod
    bpy.ops.mesh.primitive_monkey_add(size=1.2)
    statue = bpy.context.active_object
    bpy.context.scene.collection.objects.unlink(statue)
    statue.name = statue.data.name = "Statue"
    statue.modifiers.new("Subdivision", "SUBSURF").levels = 2
    statue.data.materials.append(row.mat)
    row.add(statue, "LOD0 (Subdivision)")
    lod.generate_lods([statue], config)
    created = lod.lods_of(statue)
    for obj in created:
        row.collection.objects.link(obj)  # also in the add-on's LODs collection
        obj.hide_set(False)
        hint = "\nHeatmap > LOD Error" if obj is created[-1] else ""
        obj.location = row.slot(f"{obj.name.replace('Statue_', '')}: {len(obj.data.polygons):,} faces{hint}")
    rock = row.add(blob("RockManual", row.mat), "Hand-made LOD next to it:")
    manual = blob("RockManual_LOD1", row.mat, subdivisions=3)  # close to its asset: only its place is wrong
    row.add(manual, "RockManual_LOD1 jumps\n3 m when it switches")
    return created, [(rock, "lod_error"), (manual, "lod_error:WARNING")]


def build_character(row, config):
    """A 19k-tri tentacle on a 6-bone chain with a shape key: Generate LODs keeps the Armature, bakes the key.
    And an arm whose weights miss vertices and keep a group no bone has."""
    from blender_asset_validator.operations import lod
    tentacle = rigged(row, "Tentacle", 6, 2.4, tentacle_shape, curl=-15, caption="Tentacle: 19k tris, 6 bones\n+ shape key")
    tentacle.shape_key_add(name="Basis")
    for p in tentacle.shape_key_add(name="Flare").data:
        p.co.xy *= 1 + 0.6 * max(0.0, 1 - p.co.z / 0.9)
    tentacle.data.shape_keys.key_blocks["Flare"].value = 0.5
    lod.generate_lods([tentacle], config)
    lods = lod.lods_of(tentacle)
    for obj in lods:
        # The Armature deforms in its rig's space: each LOD shown apart gets its own copy of the posed rig
        rig = tentacle.parent.copy()
        row.collection.objects.link(rig)
        row.collection.objects.link(obj)
        obj.hide_set(False)
        obj.parent, obj.matrix_parent_inverse, obj.location = rig, Matrix(), (0, 0, 0)
        next(m for m in obj.modifiers if m.type == "ARMATURE").object = rig
        rig.location = row.slot(f"Skinned {obj.name.replace('Tentacle_', '')}: {len(obj.data.polygons):,} faces")
    arm = rigged(row, "ArmBadWeights", 2, 2.0, lambda bm: cylinder(12, depth=2.0, radius=0.2, tris=False)(bm), curl=-50,
                 caption="Vertices with no weight,\na group no bone has")
    for v in arm.data.vertices[:24]:
        for g in arm.vertex_groups:
            g.remove([v.index])
    arm.vertex_groups.new(name="Helper_old").add([v.index for v in arm.data.vertices], 0.2, "REPLACE")
    return [(tentacle, "lod_deform"), (arm, "skin_weights")], lods


def tentacle_shape(bm):
    cylinder(48, depth=4.0, radius=0.35, tris=False)(bm)
    bmesh.ops.subdivide_edges(bm, edges=[e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) > 1], cuts=199)
    for v in bm.verts:
        v.co.z += 2.0
        v.co.xy *= (1.08 - v.co.z / 4.4) * (1 + 0.08 * math.sin(v.co.z * 9))  # tapered, with rings
        v.co *= 0.6  # 2.4 m: taller reaches into the row above


def rigged(row, name, bones, length, fill, curl, caption):
    """`fill`'s mesh standing on z = 0 up to `length`, skinned to a chain of `bones` bending `curl` degrees each,
    its rig in the next slot."""
    data = bpy.data.armatures.new(name + "Rig")
    rig = bpy.data.objects.new(name + "Rig", data)
    row.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode="EDIT")
    step, parent = length / bones, None
    for i in range(bones):
        bone = data.edit_bones.new(f"Bone{i}")
        bone.head, bone.tail, bone.parent = (0, 0, i * step), (0, 0, (i + 1) * step), parent
        parent = bone
    bpy.ops.object.mode_set(mode="OBJECT")
    for pose in rig.pose.bones:
        pose.rotation_mode, pose.rotation_euler = "XYZ", (math.radians(curl), 0, 0)
    obj = mesh(name, fill, row.mat, smooth=True)
    if min(v.co.z for v in obj.data.vertices) < -1e-4:
        obj.data.transform(Matrix.Translation((0, 0, length / 2)))
    groups = [obj.vertex_groups.new(name=f"Bone{i}") for i in range(bones)]
    for v in obj.data.vertices:  # linear blend between the two nearest bone centres: 2 influences
        t = min(max(v.co.z / step - 0.5, 0.0), bones - 1.0)
        i = min(int(t), bones - 2)
        groups[i].add([v.index], 1 - (t - i), "REPLACE")
        groups[i + 1].add([v.index], t - i, "REPLACE")
    obj.modifiers.new("Armature", "ARMATURE").object = rig
    obj.parent = rig
    row.collection.objects.link(obj)
    rig.location = row.slot(caption)
    return obj


def build_sculpt(row, config):
    """A 500k-tri sculpt named as a high: Retopologize makes its low, Auto Unwrap and Bake Normals finish it."""
    from mathutils import noise
    from blender_asset_validator.operations import bake, uvs

    def boulder(bm):
        bmesh.ops.create_cube(bm, size=1.0)
        bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=203, use_grid_fill=True)  # 6 x 204² quads: 499k tris
        for v in bm.verts:
            n = v.co.normalized()
            v.co = n * 0.7 * (1 + 0.12 * noise.noise(n * 2.5) + 0.04 * noise.noise(n * 9) + 0.012 * noise.noise(n * 30))
            v.co.z *= 1.25
    sculpt = row.add(mesh("Boulder_high", boulder, row.mat, uvs=False, smooth=True), "Sculpt: Boulder_high, 499k tris")
    for obj in bpy.context.view_layer.objects:
        obj.select_set(obj == sculpt)
    bpy.context.view_layer.objects.active = sculpt
    bpy.ops.wm.save_as_mainfile(filepath=OUT)  # the operator reads the project's config next to the .blend
    bpy.ops.asset_validator.retopologize(triangles=12000)
    low = bpy.data.objects["Boulder"]
    sculpt.hide_set(False)
    if low.name not in row.collection.objects:
        for c in low.users_collection:
            c.objects.unlink(low)
        row.collection.objects.link(low)
    uvs.auto_unwrap(low, config)
    note = bake.bake_normals(low, [sculpt], config)
    use_normal_map(low)
    low.location = row.slot(f"Retopologize: {sum(len(p.vertices) - 2 for p in low.data.polygons):,} tris\n+ Auto Unwrap + Bake")
    return low, note


def build_bake(row, config):
    from blender_asset_validator.operations import bake, hard_surface

    def turret(bm):
        bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=16, radius1=0.6, radius2=0.5, depth=0.8)
        bmesh.ops.translate(bm, vec=(0, 0, 0.6), verts=bmesh.ops.create_cube(bm, size=0.5)["verts"])

    def highpoly(obj):
        bevel = obj.modifiers.new("Bevel", "BEVEL")
        bevel.width, bevel.segments, bevel.limit_method = 0.05, 4, "ANGLE"
        obj.modifiers.new("Subdivision", "SUBSURF").levels = 2
        for p in obj.data.polygons:
            p.use_smooth = True
        return obj

    low = row.add(mesh("Turret", turret, row.mat, uvs=False), "Low-poly + baked normals")
    row.add(highpoly(mesh("TurretPreview", turret, row.mat, uvs=False)), "High-poly (hidden on low)")
    high = highpoly(mesh("Turret_high", turret, uvs=False))
    row.collection.objects.link(high)
    high.location = low.location
    hard_surface.prep_mesh(low, config, math.radians(30), bevel=False)
    hard_surface.add_modifiers(low, 0)
    bpy.ops.wm.save_as_mainfile(filepath=OUT)  # bake.path is relative to the .blend
    note = bake.bake_normals(low, [high], config)
    high.hide_set(True)
    use_normal_map(low)
    return note


def use_normal_map(low):
    """The baked <low>_N wired into the low's own copy of its material (the row's is shared)."""
    image = bpy.data.images[f"{low.name}_N"]
    image.colorspace_settings.name = "Non-Color"
    low.data.materials[0] = mat = low.data.materials[0].copy()
    tree = mat.node_tree
    tex, nmap = tree.nodes.new("ShaderNodeTexImage"), tree.nodes.new("ShaderNodeNormalMap")
    tex.image, nmap.uv_map = image, low.data.uv_layers[0].name
    tree.links.new(tex.outputs["Color"], nmap.inputs["Color"])
    tree.links.new(nmap.outputs["Normal"], tree.nodes["Principled BSDF"].inputs["Normal"])


def build_export(row, config):
    from blender_asset_validator.operations import lod
    def barrel_shape(bm):  # enough geometry that LOD3, at 10 %, is still a barrel
        cylinder(48, depth=1.2, tris=False)(bm)
        bmesh.ops.subdivide_edges(bm, edges=[e for e in bm.edges if abs(e.verts[0].co.z - e.verts[1].co.z) > 1], cuts=7)
        for v in bm.verts:
            v.co.xy *= 1 + 0.12 * math.cos(v.co.z * 2.4)
    barrel = row.add(mesh("Barrel", barrel_shape, row.mat), "LODs, UCX, socket")
    for p in barrel.data.polygons:
        p.use_smooth = abs(p.normal.z) < 0.5
    collision = mesh("UCX_Barrel_01", cylinder(8, depth=1.25, radius=0.55))
    row.collection.objects.link(collision)
    collision.location, collision.display_type = barrel.location, "WIRE"
    socket = bpy.data.objects.new("SOCKET_Barrel_Top", None)
    row.collection.objects.link(socket)
    socket.parent, socket.location, socket.empty_display_type = barrel, (0, 0, 0.7), "ARROWS"
    lod.generate_lods([barrel], config)
    for obj in lod.lods_of(barrel):
        row.collection.objects.link(obj)
        obj.hide_set(False)
        obj.location = row.slot(obj.name.replace("Barrel_", ""))
    from blender_asset_validator.operations import pivot
    lamp = row.add(off_pivot("LampPivoted", row.mat), "Set Pivot: Base Center\n(was 2 m below it)")
    spot = lamp.location.copy()
    lamp.location.z -= 2.0  # as in row 01: the origin 2 m under the geometry
    pivot.set_pivot(lamp, "BASE", config)
    lamp.location = spot  # Set Pivot also moves the asset to the world origin
    return lamp


def build_heatmaps(row, config):
    """The heatmaps are a GPU overlay, not saved in the .blend: each is drawn here to prove it runs, and its
    caption says how to show it again."""
    from blender_asset_validator.operations import heatmap
    how = "\n(select it > Heatmap > {})"
    wavy = then(grid(10, 0.9), lambda bm: [setattr(v.co, "z", 0.15 * math.sin(7 * v.co.x) * math.sin(5 * v.co.y + 3 * v.co.x)) for v in bm.verts])
    sphere = lambda bm: bmesh.ops.create_uvsphere(bm, u_segments=32, v_segments=16, radius=0.6, calc_uvs=True)
    stations = [
        (mesh("HeatWarp", wavy, row.mat), "WARP", "Bent quads", "Quad Warp"),
        (mesh("HeatSlivers", cylinder(160, depth=0.6, radius=0.6), row.mat), "TRI_QUALITY", "Fan caps", "Triangle Quality"),
        (mesh("HeatStretch", sphere, row.mat, smooth=True), "UV_STRETCH", "Pinched poles", "UV Stretch"),
        (mesh("HeatTexels", then(cube(), uneven_texels), row.mat), "TEXEL_DENSITY", "Top 5x denser", "Texel Density"),
    ]
    verdicts = []
    for obj, metric, caption, menu in stations:
        heatmap.show_heatmap(row.add(obj, caption + how.format(menu)), metric, config)
        # Checked now: a new object's first depsgraph update counts as an edit and clears its heatmap
        drawn = shown_colors(obj) is not None and (shown_colors(obj) != 0.5).any()
        verdicts.append(None if drawn else f"Heatmap {obj.name}: nothing drawn")
    return verdicts


def aim(cam, objects, tilt=50.0, fill=0.95):
    """Camera looking down the rows at `tilt`, as close as it gets with every object in frame."""
    corners = [o.matrix_world @ Vector(c) for o in objects for c in o.bound_box]
    center = Vector([(min(c[i] for c in corners) + max(c[i] for c in corners)) / 2 for i in range(3)])
    rot = Euler((math.radians(tilt), 0, 0)).to_quaternion()
    scene = bpy.context.scene
    tx = cam.data.sensor_width / 2 / cam.data.lens
    ty = tx * scene.render.resolution_y / scene.render.resolution_x
    inv = rot.inverted()
    d = max(max(p.z + abs(p.x) / (tx * fill), p.z + abs(p.y) / (ty * fill)) for p in (inv @ (c - center) for c in corners))
    cam.rotation_euler = rot.to_euler()
    cam.location = center + rot @ Vector((0, 0, d))


def self_check(expected, results, tools):
    found = {}
    for r in results:
        found.setdefault(r.object_name, set()).add((r.check_name, r.severity.value))
    failures = [f for f in tools if f]
    for obj, check in expected:
        got = found.get(obj.name, set())  # a check as "name" or "name:SEVERITY"
        if check is None and any(s == "ERROR" for _, s in got) or check is not None and check not in {
                n for c, s in got for n in (c, f"{c}:{s}")}:
            failures.append(f"{obj.name}: expected {check or 'no error'}, got {sorted(got)}")
    lines = [f"SHOWROOM FAIL {f}" for f in failures] or [f"SHOWROOM OK: {len(expected)} check stations, {len(tools)} tool stations"]
    with open(os.path.splitext(OUT)[0] + "_check.txt", "w", encoding="utf-8") as log:  # the Store's Blender drops stdout
        log.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    if failures:
        raise SystemExit(1)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0  # it saves twice (the bake needs a path): no .blend1
    bav.register()
    from blender_asset_validator.core import engine
    scene = bpy.context.scene
    scene.asset_validator_engine = "unreal"
    # The project's own rules, read from next to the .blend: a showroom lays its assets out across the scene
    with open(os.path.join(os.path.dirname(OUT), engine.PROJECT_CONFIG), "w", encoding="utf-8") as f:
        json.dump({"transforms": {"check_location": False},  # a showroom lays its assets out across the scene
                   "modular": {"pattern": "^Kit"},  # row 11's kit pieces
                   "uv": {"trim_sheets": {"(?i)trim": TRIM_STRIPS}}}, f, indent=2)
    bpy.ops.wm.save_as_mainfile(filepath=OUT)
    config = engine.load_config()
    scene.world = bpy.data.worlds.new("Showroom")
    scene.world.color = (0.18, 0.19, 0.21)

    # 01-07 keep their names: record_demo.py flies to them
    row = Row("01 Checks", (0.8, 0.45, 0.35), 0.0)
    expected = build_checks(row)
    row = Row("02 Hard Surface", (0.55, 0.6, 0.7), row.below())
    prepped, unwrapped, subd_high = build_hard_surface(row, config)
    row = Row("03 Topology", (0.5, 0.7, 0.5), row.below())
    cleaned, retopo, flowed = build_topology(row, config)
    row = Row("04 LODs", (0.75, 0.7, 0.45), row.below())
    lods, more = build_lods(row, config)
    expected += more
    row = Row("05 Bake", (0.6, 0.6, 0.62), row.below())
    bake_note = build_bake(row, config)
    row = Row("06 Export", (0.7, 0.5, 0.35), row.below())
    pivoted = build_export(row, config)
    row = Row("07 Heatmaps", (0.7, 0.7, 0.7), row.below())
    heated = build_heatmaps(row, config)
    row = Row("08 UVs", (0.75, 0.75, 0.75), row.below())
    texel, trimmed = build_uvs(row, config)
    row = Row("09 Collisions", (0.65, 0.55, 0.45), row.below())
    shapes, hulls = build_collisions(row, config)
    row = Row("10 Fix and Accept", (0.55, 0.65, 0.75), row.below())
    broken, fixed, accepted = build_fix_all(row, config)
    expected.append((broken, "normals"))
    row = Row("11 Modular Kit", (0.6, 0.6, 0.5), row.below())
    expected += build_modular(row)
    row = Row("12 Rigged Character", (0.75, 0.55, 0.6), row.below())
    more, skinned = build_character(row, config)
    expected += more
    row = Row("13 Sculpt to Game Asset", (0.7, 0.65, 0.6), row.below())
    bust, bust_note = build_sculpt(row, config)

    cam = bpy.data.objects.new("ShowroomCam", bpy.data.cameras.new("ShowroomCam"))
    scene.collection.objects.link(cam)
    bpy.context.view_layer.update()  # matrix_world follows the new locations only after an update
    aim(cam, [o for o in scene.objects if o.type in ("MESH", "FONT") and o.visible_get()])
    scene.camera = cam
    for obj in scene.objects:
        obj.select_set(False)
    sun = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN"))
    scene.collection.objects.link(sun)
    sun.rotation_euler = (math.radians(50), 0, math.radians(30))

    tools = [
        None if {m.type for m in prepped.modifiers} >= {"BEVEL", "WEIGHTED_NORMAL"} and prepped.data.uv_layers else "Prep: no Bevel, WN or UVs",
        None if unwrapped.data.uv_layers else "Auto Unwrap: no UVs",
        None if len(cleaned.data.polygons) < 1280 else "Clean Topology: nothing merged",
        None if sum(len(p.vertices) == 4 for p in retopo.data.polygons) > len(retopo.data.polygons) / 2 else "Retopologize: not quads",
        None if max(abs(v.co.length - 0.6) for v in flowed.data.vertices) < 0.006 else "Set Flow: the loop is still sunken",
        None if len(lods) == 3 else f"LODs: {len(lods)}",
        None if "_N.png" in bake_note else f"Bake: {bake_note}",
        None if subd_high.name == "Gear_high" and subd_high.modifiers[-1].type == "SUBSURF" else "Make SubD High: no Gear_high",
        None if not check_pivot([pivoted], config) and pivoted.location.x > 0 else "Set Pivot: origin still off, or not in its slot",
        *heated,
        None if abs(median_density(uv_stats(texel, texel.data.uv_layers[0]), config["uv"]["texture_size"]) - 512) < 26
        else "Set Texel Density: not 512 px/m",
        None if trim_fits(trimmed) else "Map to Trim: UVs outside strip 2",
        None if len(shapes) == 4 and all(s.display_type == "WIRE" for s in shapes) else "Generate Collision: not 4 shapes",
        None if len(hulls) >= 2 else f"Decompose: {len(hulls)} hull(s)",
        *(f"Fix All: {r.message}" for r in engine.run_validation(config, [fixed]) if r.severity.value == "ERROR"),
        None if accepted.get("asset_validator_waivers") else "Accept: no waiver stored",
        None if len(skinned) == 3 and all(any(m.type == "ARMATURE" for m in o.modifiers) for o in skinned) else "Skinned LODs: no Armature",
        None if bust.name == "Boulder" and sum(len(p.vertices) - 2 for p in bust.data.polygons) < 15000 else "Sculpt retopo: no Boulder low",
        None if "_N.png" in bust_note else f"Sculpt bake: {bust_note}",
    ]
    self_check(expected, engine.run_validation(config, [obj for obj, _ in expected]), tools)
    bpy.ops.wm.save_as_mainfile(filepath=OUT)
    print(f"Saved {OUT}")


main()

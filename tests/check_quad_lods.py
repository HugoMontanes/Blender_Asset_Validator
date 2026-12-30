"""Phase 4: quad LODs, Generate LODs rejoins the collapse's triangles into flat quads on a quad-modelled source
(`lod.quads`)."""
import sys, os, re, time, traceback
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
OUT_DIR = os.path.join(HERE, "_out")
os.makedirs(OUT_DIR, exist_ok=True)
OUT = os.path.join(OUT_DIR, os.path.splitext(os.path.basename(__file__))[0] + ".txt")
sys.path.insert(0, REPO)
out = open(OUT, "w", encoding="utf-8")
def say(m): out.write(m + "\n"); out.flush()
def check(name, cond, extra=""): say(f"{'PASS' if cond else 'FAIL'}  {name}  {extra}")
import bpy, bmesh
import numpy as np
try:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    import blender_asset_validator as bav
    from blender_asset_validator.core import engine
    from blender_asset_validator.checks.geometry import check_ngons
    from blender_asset_validator.checks.topology import check_quad_planarity, check_topology
    from blender_asset_validator.operations import lod as lod_ops
    bav.register()
    scene = bpy.context.scene
    cfg = engine.load_config()

    def with_quads(mode):
        return dict(cfg, lod=dict(cfg["lod"], quads=mode))

    def link(name, bm):
        me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
        o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
        return o

    def box(name):
        """A 2 m box, bevelled 4 segments and cut 3 times: all quads, flat sides and round edges."""
        bm = bmesh.new(); bmesh.ops.create_cube(bm, size=2)
        bmesh.ops.bevel(bm, geom=bm.edges[:] + bm.verts[:], offset=0.2, segments=4, profile=0.5, affect="EDGES")
        bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=3, use_grid_fill=True)
        return link(name, bm)

    def monkey(name):
        bm = bmesh.new(); bmesh.ops.create_monkey(bm)
        o = link(name, bm)
        o.modifiers.new("subd", "SUBSURF").levels = 2
        return o

    def lods(o, mode):
        lines = lod_ops.generate_lods([o], with_quads(mode))
        return lod_ops.lods_of(o), lines

    def quad_share(o):
        return np.mean([len(p.vertices) == 4 for p in o.data.polygons])

    # 1: a bevelled quad box: quads at the same stray
    tri_box, quad_box = box("TriBox"), box("QuadBox")
    check("the fixture box is all quads", quad_share(quad_box) == 1.0)
    tri_lods, _ = lods(tri_box, "never")
    quad_lods, lines = lods(quad_box, "auto")
    shares = [quad_share(l) for l in quad_lods]
    tri_strays, _ = lod_ops.lod_strays(tri_box, tri_lods)
    quad_strays, _ = lod_ops.lod_strays(quad_box, quad_lods)
    check("'auto' on a quad box: LOD1 is 70 %+ quads", shares[0] >= 0.7, f"{shares}")
    check("... with the same stray as triangulated (joining moves no vertex)",
          np.allclose(tri_strays, quad_strays, atol=0.005), f"{tri_strays} {quad_strays}")
    check("... every level within lod.max_deviation", max(quad_strays) <= cfg["lod"]["max_deviation"], f"{quad_strays}")

    # 2: no warped quads, no ngons
    head = monkey("Head")
    head_lods, _ = lods(head, "auto")
    planarity = check_quad_planarity(head_lods, cfg)
    check("a subdivided Suzanne's LODs: quads made, none warped (check_quad_planarity)",
          min(quad_share(l) for l in head_lods) > 0 and not planarity, f"{[quad_share(l) for l in head_lods]} {[r.message for r in planarity]}")
    check("... and no ngons, nor on the box's", not check_ngons(head_lods + quad_lods, cfg))
    poles = [r.message for r in check_topology(quad_lods, cfg) if "pole" in r.message]
    check("... nor pole advice on the box's quad LODs (their poles come from the collapse)",
          not poles and check_topology([quad_box], cfg), f"{poles}")
    tri_head = monkey("TriHead")
    head_strays = lod_ops.lod_strays(head, head_lods)[0], lod_ops.lod_strays(tri_head, lods(tri_head, "never")[0])[0]
    # each quad splits on its own diagonal, and the next level collapses from quads: 0.037 / 0.089 / 0.205 %
    # against 0.029 / 0.072 / 0.176 % triangulated
    check("... straying at most 30 % more than triangulated", np.all(np.array(head_strays[0]) <= 1.3 * np.array(head_strays[1]) + 0.005), f"{head_strays}")

    # 3: never across a seam, a material, a UV or a colour border. A 2 x 2 m grid of 20 x 20 quads, curved ~6° a face (flat,
    # it dissolves to one ngon per region). The seam and the material border run along quad diagonals, each quad
    # split in two there: along quad edges the join only rebuilds the original quads, which never cross anyway.
    # Seam on x = y, material 1 past x + y = 0.1, the UVs split on x - y = 1, a corner colour on y - x = 1
    n = 20
    bm = bmesh.new()
    uv_side, col_side = bm.faces.layers.int.new("uv"), bm.faces.layers.int.new("col")
    vs = [[bm.verts.new((i / 10 - 1, j / 10 - 1, 0.5 * ((i / 10 - 1) ** 2 + (j / 10 - 1) ** 2))) for j in range(n + 1)]
          for i in range(n + 1)]
    for i in range(n):
        for j in range(n):
            a, b, c, d = vs[i][j], vs[i + 1][j], vs[i + 1][j + 1], vs[i][j + 1]
            m, side, col = int(i + j > n - 1), int(i - j > n // 2), int(j - i > n // 2)
            if i == j or abs(i - j) == n // 2:  # split on a-c: a-b-c is the larger x - y side
                faces = [(bm.faces.new((a, b, c)), m, int(i - j == n // 2), 0), (bm.faces.new((a, c, d)), m, 0, int(j - i == n // 2))]
                bm.edges.get((a, c)).seam = i == j
            elif i + j == n - 1:
                faces = [(bm.faces.new((a, b, d)), 0, side, col), (bm.faces.new((b, c, d)), 1, side, col)]
            else:
                faces = [(bm.faces.new((a, b, c, d)), m, side, col)]
            for f, m, side, col in faces:
                f.material_index = m
                f[uv_side], f[col_side] = side, col
    uv, colour = bm.loops.layers.uv.new(), bm.loops.layers.color.new("Mask")
    for f in bm.faces:
        for loop in f.loops:
            loop[uv].uv = (loop.vert.co.x, loop.vert.co.y + 5 * f[uv_side])
            loop[colour] = (f[col_side], 0, 0, 1)
    grid = link("Grid", bm)
    for name in ("A", "B"):
        grid.data.materials.append(bpy.data.materials.new(name))
    one = dict(cfg, lod=dict(cfg["lod"], levels=[{"suffix": "_LOD1", "ratio": 0.5}]))

    def lod1(mode):
        lod_ops.generate_lods([grid], dict(one, lod=dict(one["lod"], quads=mode)))
        me = lod_ops.lods_of(grid)[0].data
        key = lambda a, b: frozenset((tuple(me.vertices[a].co.to_tuple(5)), tuple(me.vertices[b].co.to_tuple(5))))
        uvs, cols, sides = me.uv_layers.active.data, me.color_attributes["Mask"].data, {}
        for p in me.polygons:
            vs, ls = list(p.vertices), list(p.loop_indices)
            for k in range(len(vs)):
                a, b = vs[k], vs[(k + 1) % len(vs)]
                at = {a: ls[k], b: ls[(k + 1) % len(vs)]}
                corner = lambda v: (uvs[at[v]].uv.to_tuple(4), round(cols[at[v]].color[0], 2))
                sides.setdefault(key(a, b), []).append((p.material_index, corner(min(a, b)), corner(max(a, b))))

        def differ(f, part):  # the two faces of an edge disagree on `part` alone: 0 material, 1 UV, 2 colour
            values = [(m, (u1[0], u2[0]), (u1[1], u2[1])) for m, u1, u2 in f]
            return all(len({v[q] for v in values}) == (2 if q == part else 1) for q in range(3))
        borders = {"seam": {key(*e.vertices) for e in me.edges if e.use_seam},
                   "material": {k for k, f in sides.items() if len({m for m, _, _ in f}) > 1},
                   "uv": {k for k, f in sides.items() if differ(f, 1)},
                   "colour": {k for k, f in sides.items() if differ(f, 2)}}
        return me, set(sides), borders
    tri_me, _, tri_borders = lod1("never")
    quad_me, quad_edges, _ = lod1("always")
    share = np.mean([len(p.vertices) == 4 for p in quad_me.polygons])
    check("the grid's LOD1 is rejoined", share > 0.3, f"{share:.0%}")
    for what, edges in tri_borders.items():
        check(f"... every {what} border edge kept", edges and edges <= quad_edges, f"{len(edges)} edges, {len(edges - quad_edges)} joined over")

    # 4: when
    bm = bmesh.new(); bmesh.ops.create_uvsphere(bm, u_segments=64, v_segments=32, radius=1)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    ball = link("Ball", bm)
    check("'auto' on a triangulated source: triangle LODs, as before", all(quad_share(l) == 0 for l in lods(ball, "auto")[0]))
    check("'always' joins it anyway", all(quad_share(l) > 0 for l in lods(ball, "always")[0]))
    check("'never' on the quad box: triangles", all(quad_share(l) == 0 for l in lods(quad_box, "never")[0]))
    clean = dict(cfg, lod=dict(cfg["lod"], clean_topology=True))
    clean_lines = lod_ops.generate_lods([quad_box], clean)
    check("lod.clean_topology: unchanged, its own join and no quad share in the line",
          not any("% quads" in l for l in clean_lines), str(clean_lines))

    # 5: the log line
    quad_lods, lines = lods(quad_box, "auto")
    check("Generate LODs' line gives each level's quad share",
          [int(re.search(r"(\d+)% quads", l).group(1)) for l in lines] == [round(quad_share(l) * 100) for l in quad_lods], str(lines))
    check("... and not on a triangle source", not any("quads" in l for l in lods(ball, "auto")[1]))

    # 6: cheap
    def took(mode):
        best = float("inf")
        for _ in range(2):
            t = time.perf_counter(); lods(head, mode); best = min(best, time.perf_counter() - t)
        return best
    never, auto = took("never"), took("auto")
    check("joining costs under 10 % of Generate LODs (subdivided Suzanne)", auto - never < 0.1 * auto, f"{never:.2f} s -> {auto:.2f} s")
except Exception:
    say("EXCEPTION\n" + traceback.format_exc())
say("DONE")
out.close()

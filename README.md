# Blender Asset Validator

A Blender addon that validates 3D assets against configurable pipeline standards and exports them the way the target engine (Unreal, Unity, Godot) expects. Built as a Tech Artist pipeline tool for enforcing quality gates inside Blender.

New to it? The [user guide](docs/USER_GUIDE.md) walks an artist through the panel step by step, with what to do about each warning. This README is the full reference.

![Blender](https://img.shields.io/badge/Blender-4.2%2B-orange?logo=blender) ![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python) ![License](https://img.shields.io/badge/license-GPL--3.0--or--later-blue)

---

## What it does

Runs a set of checks on mesh objects and reports errors and warnings in an N-panel. Export is blocked until all errors are resolved.

By default, each selected asset is exported to its own file, together with its LODs, collision meshes and sockets when the Engine uses them.

| Check | What it catches |
|---|---|
| **Naming** | Objects or mesh data that do not match the configured regex (default: PascalCase). With the Unreal profile, an asset without `SM_` (or `SK_` when an Armature deforms it): Fix adds it, swapping a wrong one, and renames its collisions, LODs and high-poly meshes with it |
| **Pivot** | Assets whose origin is further from their geometry than their own largest side (a pivot at the base or a corner is fine): the engine places and rotates them around that point |
| **Transforms** | Unapplied location, rotation, or scale (a NaN one too); a warning on parented parts whose link the export drops (each asset in its own file, the parent not exported, or an Unreal LOD group in its place). Fix on a root that isn't animated or driven, isn't linked from a library and doesn't share its mesh: applies its rotation and scale, and its LODs' (custom normals kept, even under a negative scale). Its children stay in place and their scale is applied; a child with no rotation of its own gets its inherited rotation applied too, while a rotated child keeps its rotation (a moving part's pivot) and has no Fix |
| **Size** | Assets whose largest side is under `geometry.min_size` (1 cm) or over `geometry.max_size` (1 km): wrong units or scale |
| **Modular** | Assets named by `modular.pattern` (empty = off): every side a multiple of `modular.grid` (1 m; sides under half a step are thickness, not judged), and no open edge inside the piece, off the faces of its box |
| **Polycount** | Triangle count over the configured budget (default: 50 000) |
| **LOD deform** | An asset that deforms with an Armature or has shape keys, with LODs that don't (hand-made or older ones; Generate LODs keeps the Armature but bakes the shape keys): in the engine they stay in the shape they were baked in |
| **LOD error** | How far each LOD (generated or a hand-made `<asset>_LOD1`) strays from its asset, both ways, on what exports (99 % of the surface within, in % of its size and in mm), and the screen size from which it's under a pixel off: Unreal's, `100 / (% x lod.screen_height)`. A warning past `lod.max_deviation`, and when a LOD strays more than the next one |
| **Micro-triangles** | Triangles under `geometry.min_triangle_px` (4 px², one 2x2 block: the GPU shades whole blocks) at the smallest screen size each mesh is shown at: where the next LOD takes over (as LOD error suggests), else `lod.min_screen_size` for the last LOD or an asset without LODs. A warning past `geometry.max_micro_triangles` (10 %) of a mesh's triangles, when they are at least `geometry.min_micro_triangles` (1,000: a bevelled cube's 48 corner triangles cost nothing); Select marks them |
| **Ngons** | Faces with more than 4 vertices |
| **UVs** | Missing UV maps, a UV0 with every UV on one point (never unwrapped), overlapping UV0 islands. A face stacked exactly on another face of a different loose piece (foliage cards) or of its own UV island (a mirror welded at the centre) shares its texels on purpose and doesn't count; faces of one piece stacked across islands (UV > Reset) still do. The UV layout INFO line counts the stacked faces |
| **UV layout** | UV0 islands off the object's own texel density (±`texel_tolerance`: textures that don't match inside one asset; an object evenly off the profile's target, px/m at `uv.texture_size`, is said in the INFO line), islands that stretch (area or angles), islands closer than `min_island_gap_px` to another (colours bleed in the mipmaps; measured on the texture's pixel grid), islands outside 0–1 (tiling materials and UDIM tiles allowed; tiling islands are not judged on density or stretch), islands on a trim sheet (`uv.trim_sheets`) that cross a strip edge or sit in no strip. Also reports each object's median texel density |
| **Lightmap UV** | UV1 (the lightmap channel in Unreal and Unity) with overlapping faces or outside 0–1; a missing UV1 only when `uv.require_lightmap` is set. **Fix** rebuilds UV1 with Lightmap Pack and leaves UV0 alone |
| **Geometry cleanup** | Degenerate / zero-area faces that should be fixed before export. Invalid mesh data (duplicate faces, a stale selection, NaN coordinates) is reported first, and its **Fix** runs Blender's own mesh validation |
| **Topology** | Edge-flow rules: poles with 6+ edges, 3/5-edge poles on smoothly curved areas (hard corners are fine), sliver triangles, warped quads |
| **Normals / manifold** | Faces facing against most of their part, closed parts facing inward (by signed volume), loose geometry, edges shared by 3+ faces |
| **Surface** | On the mesh that exports, in world metres: faces lying on another facing the same way (they z-fight; a two-sided copy facing away doesn't count), faces passing through their own piece (loose pieces through each other are kitbash), pieces under `geometry.min_piece_size` (1 mm) across, whose **Fix** deletes them, and T-junctions, as INFO: a vertex resting on an open edge that isn't its own, where its surface carries on from that edge's face. Distances within `geometry.weld_distance` (0.1 mm). Select and Fix only without modifiers |
| **Skin weights** | On a mesh an Armature deforms (by vertex groups), counting the bones that export (all of them, or only deforming ones with `export.use_armature_deform_only`): vertices with more bone weights than `skinning.max_influences` (4; 8 with Unreal, 4 again with `mobile`), which the engine cuts down, and whose **Fix** keeps each one's largest, normalized; vertices no bone weighs (they stay still), with **Show** and no Fix; and vertex groups that deform nothing, a group with weights named after no bone (misspelt?) or a bone's empty group, which **Fix** removes. Groups a modifier (Cloth and Soft Body included), shape key or particle system reads, and `uv_importance`, are left alone. With a Data Transfer, Mirror, Vertex Weight or Geometry Nodes modifier above the Armature, the weights are read as those leave them, without Fix or Show for the influences. Weights that don't add up to 1 aren't reported: Blender, the engines and the glTF exporter normalize them |
| **Shading** | Hard edges off UV seams, GPU vertex cost; an error past `geometry.max_gpu_vertices` (65,535 in the `mobile` preset: 16-bit index buffers) |
| **Mid-poly** | Assets without a Weighted Normal modifier, only when `hard_surface.require_weighted_normal` is set. **Fix** adds one |
| **Collisions** | Collision meshes named after a mesh that doesn't exist (they'd be left out), and closed ones more than 1 % concave against their convex hull (Unreal collides with the hull) |
| **Sockets** | Socket empties in the validation set with no asset parent (no export includes them). With `export.use_selection`, an orphan socket that isn't selected is outside the set and isn't reported |
| **Bake pairs** | High-poly meshes (`_high`) with no low-poly to bake onto: a typo, or an asset whose name happens to end in the suffix (it would be left out of the checks and the export) |
| **Materials** | Empty material slots, slots no face uses, more distinct materials than `materials.max_materials` (each is a draw call), Image Texture nodes with no image or missing file. With the Unreal profile, a material without `M_`/`MI_` (Fix adds `M_`), and a texture file without `T_` or without the suffix for what it feeds (`_N` normal map; `_D`/`_BC`/`_E` colour; `_ORM`/`_R`/`_M`/`_AO`/`_H`/`_O` data), with no Fix since the name is the file's. Textures: a side that isn't a power of 2 or is over `materials.max_texture_size`, and the wrong colour space for what the image feeds (sRGB into a data input such as a Normal Map, roughness or a mask; Non-Color into Base Color or Emission). Fix sets the colour space. An image feeding both kinds, or a node group, isn't judged |
| **Modifiers** | The mesh checks (degenerate faces, normals, manifold, materials, topology, UVs, lightmap UV) run again on what an object with unapplied modifiers exports, and report only what its own mesh doesn't show: a Solidify of 0 that makes degenerate faces, a Boolean's empty slot and collapsed UVs, a Displace's warped quads. Bevel, Triangulate and Weighted Normal (Prep's and bake's own) and the Armature (its rest mesh exports with the skin) stay off. No **Fix**: adjust the modifier, or apply it and use the check's Fix. Also a Mirror with Merge off and vertices on its mirror plane (doubled: the mesh exports open down the middle), whose **Fix** turns Merge on |

Each failed check shows the offending object, a description of the problem, and a fix hint; many have **Fix** and **Show** (opens Edit Mode with the culprits selected). A warning that is fine for this asset can be **accepted** with the checkbox next to it: the reason is stored on the object and the report lists it as accepted. Errors can't be accepted.

---

## Installation

The addon is a Blender 4.2+ extension (`blender_manifest.toml`).

1. Download or clone this repository
2. Fetch the wheels the manifest lists (CoACD, for Decompose; they aren't committed): `python tools/fetch_wheels.py`
3. Build it: `blender --command extension build --source-dir blender_asset_validator` (zipping the folder by hand works too, but Blender installs the wheels only from a built extension)
4. In Blender: **Edit > Preferences > Get Extensions > ⌄ (top right) > Install from Disk** > select the zip

The panel appears in the **N-panel > Asset Validator** tab of any 3D Viewport.

---

## Usage

1. Open a `.blend` file with mesh objects
2. Press **N** in the 3D Viewport and click the **Asset Validator** tab
3. Pick the **Engine** (and a **Preset** if the platform needs one)
4. Click **Validate Asset** to run the checks, or tick **Step by Step** to review them in order
5. Fix any errors shown in the panel
6. Select the mesh assets you want to export
7. Click **Export**

The addon re-validates the export set before writing files.

With the default export settings, selecting `Chair`, `Table`, and `Lamp` will create:

- `//exports/Chair.fbx`
- `//exports/Table.fbx`
- `//exports/Lamp.fbx`

If `export.individual_files` is set to `false`, the addon exports one combined file instead.

### Engines

The **Engine** dropdown loads `config/engines/<engine>.json` on top of the default rules. It decides the file format, how LODs are laid out and which names are collision meshes or sockets. Collision meshes skip the render checks (materials, UVs, topology...) and are written in their asset's file; selected LODs and collisions are never exported on their own.

| Engine | File | LODs | Collision / sockets |
|---|---|---|---|
| Custom | FBX | not exported | none |
| Unreal | FBX, one per asset | Empty with `fbx_type = LodGroup` (an FBX LOD Group) over `Name_LOD0..n` | `UCX_`/`UBX_`/`USP_`/`UCP_Name[_NN]` (renamed after `Name_LOD0` on export), `SOCKET_` empties parented to the asset |
| Unity | FBX, one per asset | `Name_LOD0..n` side by side (Unity builds the LOD Group) | `UCX_Name[_NN]`, for an import script: Unity has no convention of its own |
| Godot | glTF binary (.glb) | not exported: Godot builds its own on import | `Name-colonly` / `Name-convcolonly` (`-col` meshes are regular assets) |

### Generate Collision

**Generate Collision** (a dropdown in step 1, Object setup) builds a collision mesh around each selected asset in Object Mode, from the mesh that exports (modifiers included). In Edit Mode it builds one around the selected faces, so a concave asset can be wrapped piece by piece. The collision takes its asset's transform, shows as wire, and is named the way the Engine reads collisions (`collision.names` in its profile): another click gives the next index (`UCX_Crate_02`), and on Godot, whose names have no index, it replaces the one there is.

- **Convex Hull**: the smallest convex shape around the vertices. Past `collision.max_hull_verts` (32) it keeps the vertices farthest apart and pushes them out until the hull holds every vertex again: about 1.2 times the full hull's volume on smooth shapes, and looser on noisy ones.
- **Box**, **Capsule**, **Sphere**: on the asset's local axes, the capsule along the longest one. Unreal reads a capsule and a sphere from the bounds of their vertices, so a turned capsule would read wrong; use a hull for a piece at an angle. Unity and Godot only take Hull and Box (a box is a convex mesh there), and refuse the other two.

**Decompose** (next to Generate Collision) splits each selected asset into convex parts with [CoACD](https://github.com/SarahWeiii/CoACD) (MIT) and makes a hull of each, numbered after the collisions already there (`UCX_Crate_02`, `_03`...), so a concave asset (an L-shaped counter, an arch) collides along its shape instead of filling its gaps. `collision.max_hulls` (8) caps the parts, `collision.decompose_threshold` (0.05) is how concave a part may stay, and each hull keeps to `collision.max_hull_verts`. CoACD runs in its own process with progress in the status bar; Esc stops it. It ships as wheels inside the extension (Windows x64, Linux x64, macOS Apple Silicon); without them, or on Godot, whose collision names hold one hull per asset, Decompose says why and makes nothing.

### Set Pivot

**Set Pivot** (a dropdown next to Generate Collision) moves each selected asset's origin to the centre of the bottom of its bounding box (**Base Center**) or to its −X −Y −Z corner (**Corner**, for modular pieces snapped edge to edge), then places the asset at the world origin. A part parented to another object stays where it is and only gets its origin moved. Its collisions (and its LODs' collisions), LODs, shape keys and high-poly meshes move with it, and the ones that shared its transform keep sharing it; its sockets and parts stay where they were on the geometry. A mesh shared with other objects, linked from another file or animated is refused. Modifiers that read the origin (Mirror) move with it, as with Blender's Set Origin.

### Mesh Analysis

**Mesh Analysis** (a dropdown in step 2, Mesh integrity, and under Heatmap) turns on Blender's own Mesh Analysis overlay instead of reimplementing it: **Thickness**, **Intersect**, **Distortion**, **Sharp** or **Overhang**, red where it's worst. The overlay only draws in Edit Mode, so the selected meshes enter it (invalid mesh data is repaired first); **Off** hides it and goes back to Object Mode. The limits are Blender's, under Overlays > Mesh Analysis.

### Heatmaps

**Heatmap** colors the selected meshes by a metric (blue fine, red bad, gray not applicable): *Quad Warp*, *Triangle Quality*, *Texel Density* (too dense or too sparse against the target), *UV Stretch* and *LOD Error* (on a LOD: the faces that stray from its asset, spikes or detail lost). It's drawn over the 3D viewport, on top of any shading, without touching the mesh: nothing is saved in the .blend or exported, and the viewport's color mode stays as it was. It follows the object when it moves, and it's drawn where modifiers that keep the faces put them (a posed Armature; changing the pose removes it); with ones that change them (Subdivision, Mirror) it's drawn on the mesh before them, and the report says so. Editing the mesh (entering Edit Mode counts, even without an edit), the ✕ button or opening another file removes it, as do moving or scaling it for *Texel Density* and *LOD Error*, and editing or moving a LOD's asset for *LOD Error*: their colors no longer fit. An `AV_heat` color attribute left by older versions is removed by the ✕ button and by Export.

### Hard surface and UV tools

All three rewrite UV0 of the selected meshes, so they belong before baking or texturing. That is also why the UV layout warnings have no **Fix**: Fix All would repack the UVs of an asset that is already textured and break its textures. Selected LODs and collision meshes are skipped: a LOD shares its asset's texture.

Hard Surface Prep and Auto Unwrap show their progress in the status bar, and **Esc** stops them: the meshes already done keep the result, and the one in progress is put back exactly as it was. Esc is read between steps, and a single unwrap step of a huge mesh (a 500k-face scan) can take a couple of minutes on its own. The redo panel runs them again in one go, without Esc.

- **Hard Surface Prep** runs the whole low-poly setup in one click: smooth shading with every edge bent more than *Sharp Angle* (`topology.feature_angle`) marked sharp, keeping the ones already marked; Auto Unwrap, which puts the seams on those sharp edges; the profile's texel density, when it has one; and a Weighted Normal modifier (Keep Sharp, pinned last in the stack) so big flat faces shade flat. The angle is measured between the faces, so custom normals (an imported or baked mesh) don't change which edges are marked. *Bevel Sharp Edges* (redo panel) is the mid-poly option: the sharp edges become bevel weight and a Bevel modifier with *Segments* rounds them. The weight is 1, or less on an edge with a short edge at either end (at most a quarter of that edge's length), and the Bevel's own *Clamp Overlap* is off: it clamps the whole mesh to its shortest edge, and on a real prop it shrank most chamfers to nothing. Widen the Bevel later and the short edges' chamfers widen in proportion. They stop being sharp, because the Bevel would copy the sharp flag onto the borders of the chamfer and shade it faceted. For the same reason Prep removes a *Smooth by Angle* modifier (Shade Auto Smooth): the marked sharp edges do its job. Both modifiers stay live to tweak; an object that already has a Weighted Normal, or a Bevel limited by weight, doesn't get a second one, and a Weighted Normal added by hand is pinned last too. The chamfer faces take their UVs from the faces beside them, squeezed (30–37% less area on a cube): fine for tiling and trim textures, the usual mid-poly case.
- **Auto Unwrap** (hard surface): seams on edges marked sharp (or, if none are marked, edges bent more than `topology.feature_angle`), on material borders and open borders; unwrap with Minimum Stretch where Blender has it (4.3+, otherwise Conformal; islands Minimum Stretch collapses to zero area get Conformal) and the `uv_importance` vertex group as weights if the object has one; every island that still stretches past the limits is cut along its most bent path of edges (concave ones first, where the seam hides) and only those islands are unwrapped again; then every island is scaled up to the densest island's texel density (the unwrap can leave islands at scales 10⁸ apart, and packing those together pushed the small ones under float32) and packed to fill 0–1 with the profile's margin (dense layouts end up with less margin; the gap check says so). Made for hard surface: on organic or scanned meshes the angle seams give thousands of small islands. *Straighten Quad Islands* (redo panel) runs Follow Active Quads on islands made only of quads.
- **Map to Trim** (Edit Mode): unwraps the selected faces onto one strip of their material's trim sheet (`uv.trim_sheets`, the strip numbered in the order listed): straight rails, the long side along U, scaled uniformly so the island fills the strip's height, from U = 0 (it repeats along U). It refuses, changing nothing, when no faces are selected, they use several materials or one without strips, or the strip doesn't exist.
- **Set Texel Density** scales every island to one density (the profile's, or the one typed in the redo panel) and packs them without rescaling; when they don't fit in one texture it lowers them all alike until they do, and says to what. Islands on a tiling or trim-sheet material stay where they are. *Copy from Active* gives the other selected meshes the active object's density.

### Baking

High-poly meshes pair with their low-poly asset by name, the way Substance Painter's *match by mesh name* does it (case-sensitive): `Chair` or `Chair_low` bakes from `Chair_high`, `Chair_high_bolts`, `Chair_high.001`... (`bake.low_suffix` / `bake.high_suffix`). High meshes skip every check (one with no low gets a *Bake pairs* warning), are never exported to the engine, and Prep, the UV tools and Generate LODs leave them alone. Retopologize still works on them: that's how a low is made from a sculpt, and the new object is named as the high's low (`Chair` from `Chair_high`), ready for Auto Unwrap and Bake Normals. If `Chair` or `Chair_low` exists already it's named `Chair_Retopo` instead, and its line says why.

A Boolean's cutter (the object of a Boolean modifier, or one in its collection) is a tool, not part of the asset: it skips every check, isn't exported, and Prep, the UV tools, Bake and Generate LODs leave it alone (Clean Topology, Retopologize and the heatmaps work on any selected mesh, as with highs). Only objects shown as Wire or Bounds, or hidden from render (as Bool Tool leaves them), are recognised; a solid, rendered cutter counts as an asset.

- **Make SubD High** makes `<name>_high` from each selected asset, hidden, for a bake when there is no sculpt: a copy with its own mesh and the low's modifiers (minus Triangulate and Weighted Normal), a Subdivision modifier last (*Levels*, 2) and a crease (*Crease*, 0.9) on the low's sharp edges, or on its bevel-weighted ones after Prep with Bevel, or on the edges bent past `topology.feature_angle` if it has neither. Crease 1 keeps those edges hard (and sharp); below 1 they round, and the rounding is as wide as the faces next to the edge, whatever the value: a one-face-per-side box curves all over. Its line says how far the high strays from the low, and how many faces aren't quads (SubD pinches around triangles and ngons). A `_high` that exists already is left as it is.
- **Bake Normals** bakes a tangent-space normal map from each selected asset's high meshes into its UV0 with Cycles, and saves it as `<name>_N.png` (Non-Color, `uv.texture_size`) in `bake.path` (`//bakes/`). The cage and the ray distance are measured, not guessed: the high's vertices are measured against the low's surface, the cage extrusion covers the farthest point outside it and the rays reach the deepest point inside (plus a 10% margin). The green channel follows the Engine (`bake.normal_g`: DirectX `NEG_Y` for Unreal, OpenGL `POS_Y` otherwise), and the padding is half of `uv.min_island_gap_px`, so the paddings of two islands meet in the middle of the gap. One image per low, shared by all its materials; baking again overwrites it (`Chair` and `Chair_low` would share `Chair_N`: the *Bake pairs* check warns, and only one of them is baked). The scene's own Bake panel settings (a cage object, the channel signs, the margin type) aren't used, and neither are the highs' materials: like Painter and Marmoset, it bakes their geometry, so a Normal Map node in a high's material doesn't end up in the map. A low Blender refuses to bake (disabled for rendering, say) gets its reason on its line and the others go on. A high that isn't on top of its low (half its vertices farther than 10% of the low's size, e.g. a low laid beside it) is refused instead of baked through a cage metres thick. Bake onto a clean UV0: islands that overlap (the *UVs* check) share their texels.
- **Export Bake Pairs** writes the selected assets to `<name>_low.fbx`, renamed `X_low`, and their high meshes to `<name>_high.fbx`, for baking in Substance Painter or Marmoset Toolbag with matching by name. A dot after the suffix becomes `_` (Painter pairs `Chair_high_001` but not `Chair_high.001`), and the scene names are put back afterwards.

Both add a Triangulate modifier to the low first (keeping custom normals, before a pinned Weighted Normal), so the baker and the engine see the same triangles: each one triangulates a non-planar quad its own way, and the tangent basis changes with the diagonal.

### Batch validation (CI)

```powershell
blender -b --factory-startup --python blender_asset_validator/cli.py -- --engine unreal --report report.html [--jobs 4] a.blend b.blend
```

Validates every mesh in each file with the engine and preset saved in it (or the ones given), prints the report, writes a `.json` or `.html` report, and exits with 1 if any file has errors. `--factory-startup` keeps an installed copy of the addon from loading next to this one.

With several files, `--jobs N` deals them out among N background Blenders (default: half the logical cores, about one per physical core; each Blender holds its whole scene in memory, so lower it for heavy scenes). The checks are single-threaded Python and Blender's data isn't thread-safe, which is why it's processes, not threads. Each Blender takes about 3 s to start, so the gain grows with the size of the files: a folder of small props takes about as long as `--jobs 1`. The reports and the console output keep the order of the files, and a file whose Blender dies (a corrupt .blend) fails on its own: the files that shared that Blender are run again one by one. `--jobs 1` validates them one after another in the same Blender.

### Mesh optimization

All three work on the selected meshes and can be undone.

- **Generate LODs** bakes `_LOD1..n` meshes of the selected assets (not of LODs, collision or high-poly meshes) into the `LODs` collection, each one from the previous level: planar dissolve of flat areas, then a collapse to `ratio x` the source triangles that removes open borders, seams and UV/material borders last, then loose geometry and stray flipped faces are cleaned (they would block the export) and the source's normals are transferred, hard edges included. Hard edges aren't protected on their own: on a game mesh they sit on UV seams, and protecting them as well folded the mesh into edges with 3+ faces. On a quad-modelled asset (90 %+ quads) each level's triangles are then rejoined into flat quads, where no seam, UV or material border runs and the two triangles bend under `topology.max_quad_warp`; the log line gives each level's quad share (`lod.quads`: `auto`, `always` or `never`). Set `lod.clean_topology` to run Clean Topology on every level instead (more quads, but its relax moves vertices: up to 35x the stray on a bevelled box). An asset an Armature deforms gets LODs that keep its Armature: they're built in the rest pose, with the other modifiers baked in, the weights carried over and cut to `skinning.max_influences` (the log says on how many vertices), no planar dissolve, and the joints (vertices with 2+ bone weights above 0.2) protected like borders, so a straight limb keeps the loops it bends with. Shape keys are still baked in the current shape. A mesh named `<asset>_LOD<n>` next to its asset is a hand-made LOD: it's validated and exported as that asset's LOD `n`, and Generate LODs skips an asset that has one rather than replace it.
- **Clean Topology** edits the mesh in place without changing its shape or UVs: triangles to quads, flat edge loops dissolved (only whole loops on straight, flat strips, so quads stay quads), and the free vertices relaxed along the original surface for even edge flow. Borders, seams, sharp/hard edges and material borders are pinned. Relax is skipped on objects with a Subdivision/Multires modifier or shape keys. On a LOD it relaxes onto the full-resolution source.
- **Retopologize** creates `<name>_Retopo`, an all-quad mesh whose edge flow follows the curvature (Blender's QuadriFlow), and hides the original; the mesh must be manifold with consistent normals, otherwise it reports the failure and creates nothing. Materials, UVs and normals are resampled from the original and seams are marked at UV island borders; re-unwrap if the islands need to be cleaner. Triangle ratio, *Target Triangles* and symmetry are in the redo panel (F9). The ratio never goes past the polycount budget (`geometry.max_triangles`: it aims at 95 % of it, as QuadriFlow overshoots a little; the line says when it was capped, and when the small parts kept as they were still leave it over), and *Target Triangles*, when not 0, is used instead of it, budget or not (QuadriFlow lands near it, not on it: 1,192 to 2,050 for 2,000 on a test sphere): a 2M-triangle sculpt can't get under 20,000 with the ratio's minimum. *Remesher* there switches to [Instant Meshes](https://github.com/wjakob/instant-meshes) (BSD), which isn't bundled: download its executable and set its path in **Preferences > Add-ons > Asset Validator**. It aligns the quads with the edges bent past `topology.feature_angle` and with open borders, and has no symmetry option.
- **Set Flow** (Edit Mode) moves the selected edge loops onto the curve the surface across them follows: a loop left flat or sunk by a bevel, a cut or a collapse comes back to the round. Each vertex goes onto a curve through its two neighbours across the loop, bent like the circle through them and the next ones out, so a sunk parallel of a sphere goes back exactly onto the radius. Vertices only move onto the curve, never along the ring. *Tension* 0 makes it straight, and *Iterations* help when neighbouring loops are selected together. It skips poles, borders, crossing loops, rings too short to curve (ending within two steps, or only 3 vertices round), and edges marked sharp (a hard edge it would round off); the report counts each. Works on every object in Edit Mode.

---

## Configuration

Rules are driven by `config/default.json`, with the Engine's `config/engines/<engine>.json`, the Preset's `config/presets/<preset>.json` and an optional `asset_validator.json` next to the .blend (the project's own rules) merged on top, in that order. Validate, Fix and Export all check the same objects, the ones Export would export (`export.use_selection` / `use_active_collection`). The buttons are disabled in Edit Mode.

```json
{
  "naming": {
    "pattern": "^[A-Z][a-zA-Z0-9_]+$",
    "description": "PascalCase - starts with uppercase, letters/numbers/underscores only"
  },
  "geometry": {
    "max_triangles": 50000,
    "allow_ngons": false,
    "check_uvs": true,
    "check_degenerate_faces": true,
    "check_surface": true,
    "weld_distance": 0.0001,
    "min_triangle_px": 4.0,
    "max_micro_triangles": 0.1,
    "min_micro_triangles": 1000,
    "max_gpu_vertices": 0,
    "min_piece_size": 0.001,
    "degenerate_face_area_epsilon": 1e-10,
    "min_size": 0.01,
    "max_size": 1000.0
  },
  "transforms": {
    "check_location": true,
    "check_rotation": true,
    "check_scale": true
  },
  "collision": {
    "max_hull_verts": 32
  },
  "materials": {
    "require_material": true,
    "check_textures": true,
    "max_texture_size": 4096,
    "max_materials": 4
  },
  "topology": {
    "check_topology": true,
    "max_pole_valence": 5,
    "pole_curvature_angle": 10.0,
    "min_triangle_quality": 0.1,
    "flat_angle": 1.0,
    "feature_angle": 30.0,
    "quad_angle": 40.0,
    "relax_iterations": 5,
    "relax_factor": 0.5
  },
  "uv": {
    "texture_size": 2048,
    "texel_density": 512,
    "texel_tolerance": 0.2,
    "max_area_stretch": 0.3,
    "max_angle_stretch": 10.0,
    "min_island_gap_px": 8,
    "tiling_materials": "(?i)(tiling|tileable|trim)",
    "require_lightmap": false,
    "trim_sheets": {}
  },
  "lod": {
    "clean_topology": false,
    "quads": "auto",
    "max_deviation": 1.0,
    "screen_height": 1080,
    "min_screen_size": 0.1,
    "levels": [{"suffix": "_LOD1", "ratio": 0.5}, {"suffix": "_LOD2", "ratio": 0.25}, {"suffix": "_LOD3", "ratio": 0.1}]
  },
  "export": {
    "path": "//exports/",
    "axis_forward": "X",
    "axis_up": "Y",
    "use_selection": true,
    "use_active_collection": false,
    "individual_files": true
  }
}
```

Key export options:

- `format`: `fbx` or `gltf` (.glb)
- `path`: output folder
- `use_selection`: validate and export only selected mesh objects
- `use_active_collection`: use the active collection instead of selection
- `individual_files`: export one FBX per asset instead of one combined FBX

Topology angles are in degrees: `flat_angle` is the bend still treated as flat (dissolve), `feature_angle` the bend from which an edge counts as a hard edge (pinned, poles allowed), `quad_angle` the tolerance when joining triangles into quads. `min_triangle_quality` is 1 for an equilateral triangle.

UV checks measure UV0 (the first UV map, the one the engine's materials sample) against a `texture_size` px texture: `texel_density` is the target in px per metre (0 = no target; 512 is common for indie/PC, 1024 for AAA), `max_area_stretch` the fraction a face's UV scale may differ from its island's, `max_angle_stretch` the mean corner angle error in degrees. Islands of a material whose name matches `tiling_materials` repeat on purpose: they may leave 0–1 and are left out of the gap, texel density and stretch checks (an island counts as tiling if any of its faces uses such a material; the name is matched as a substring, so `Trimmed_Armor` matches `trim`). On a material with a UDIM image, an island only has to stay inside one tile. `trim_sheets` maps a material-name regex to its trim sheet's horizontal strips, `[[v0, v1], ...]` in 0–1 (for example `{"(?i)wall_trim": [[0.75, 1], [0.5, 0.75], [0, 0.5]]}`); such a material counts as tiling, and an island on it has to fit in V inside one strip (half a pixel of tolerance, whole tiles in V allowed).

`hard_surface.require_weighted_normal` makes a missing Weighted Normal modifier an error, for mid-poly projects (bevelled edges shaded by face-weighted normals instead of a baked normal map). Generated LODs are exempt: their normals are baked in.

`skinning.max_influences` is how many bone weights a vertex may have: Unreal keeps 8 (4 on some platforms), Unity 4 by default, and the .glb for Godot is exported with 4.

`roles.collision` and `roles.socket` are regexes on object names; the collision one names the mesh it belongs to with a `(?P<owner>...)` group.

`bake.normal_g` is the normal map's green channel (`POS_Y` OpenGL, `NEG_Y` DirectX; the Unreal profile sets it), `bake.path` the folder for the baked maps and the bake pair files.

Two presets are included:

| Preset | Budget | Ngons | Texel density | Max texture | Materials |
|---|---|---|---|---|---|
| `mobile.json` | 5 000 triangles | not allowed | 256 px/m at 1024 px, 4 px gaps | 2048 px | 2 |
| `cinematic.json` | 500 000 triangles | allowed | 1024 px/m at 4096 px, 16 px gaps | 8192 px | 8 |

---

## Adding a new check

Create a file in `checks/`, decorate the function with `@register_check`, and import it in `checks/__init__.py`. The engine will pick it up automatically. Checks run on assets and LODs; use `@register_check(roles=("asset", "lod", "collision"))` for one that also applies to collision meshes. Add it to a step in `core/steps.py` for the guided mode.

```python
# checks/my_check.py
from ..core.registry import register_check
from ..core.result import CheckResult, Severity

@register_check
def check_something(objects, config):
    results = []
    for obj in objects:
        if some_condition(obj):
            results.append(CheckResult(
                severity=Severity.WARNING,
                message=f"'{obj.name}' has a problem",
                object_name=obj.name,
                fix_hint="Here is how to fix it",
                check_name="my_check",
            ))
    return results
```

```python
# checks/__init__.py
from . import naming, transforms, geometry, materials, my_check
```

---

## Project structure

```text
blender_asset_validator/
|-- __init__.py              # register/unregister
|-- blender_manifest.toml    # extension metadata (Blender 4.2+)
|-- cli.py                   # batch validation without the UI
|-- config/
|   |-- default.json         # Default rules and export settings
|   |-- engines/             # Unreal, Unity, Godot conventions
|   `-- presets/             # Platform / budget overrides
|-- core/
|   |-- registry.py          # @register_check decorator
|   |-- engine.py            # Loads config and runs checks
|   |-- roles.py             # asset / LOD / collision / socket / high / cutter
|   |-- steps.py             # Guided steps and per-object approvals
|   |-- waivers.py           # Accepted warnings
|   |-- result.py            # CheckResult dataclass + Severity enum
|   `-- state.py             # Shared validation results for UI/operators
|-- checks/
|   |-- naming.py            # Naming, collision owners
|   |-- transforms.py
|   |-- geometry.py          # Polycount, ngons, degenerate faces
|   |-- integrity.py         # Normals, manifold, surface (z-fighting, self-intersection, T-junctions, tiny pieces)
|   |-- topology.py          # Edge-flow rules (poles, slivers, warped quads)
|   |-- shading.py           # Hard edges off seams, GPU vertex cost, mid-poly Weighted Normal
|   |-- skinning.py          # Bone influences, unweighted vertices, vertex groups that deform nothing
|   |-- uvs.py               # UV overlap, texel density, stretch, gaps, 0-1, lightmap UV
|   |-- materials.py
|   `-- modifiers.py         # the mesh checks again on what unapplied modifiers export
|-- operations/
|   |-- bake.py              # Measured cage and ray distances, normal map bake, Triangulate
|   |-- cleanup.py           # Fixers
|   |-- hard_surface.py      # Hard Surface Prep, Bevel and Weighted Normal modifiers
|   |-- heatmap.py           # Per-face heatmaps
|   |-- lod.py               # LOD baking
|   |-- topology.py          # Clean Topology, Retopologize, shared feature detection
|   `-- uvs.py               # UV islands and their metrics, Set Texel Density, lightmap UV, Auto Unwrap
|-- operators/
|   |-- validate.py, fix.py  # Validate, guided steps, Fix, Show, Accept
|   |-- heatmap.py
|   |-- lod.py, topology.py  # Generate LODs, Clean Topology, Retopologize
|   |-- uvs.py               # Auto Unwrap, Set Texel Density
|   |-- hard_surface.py      # Hard Surface Prep
|   |-- bake.py              # Bake Normals
|   `-- export.py            # Per-engine export, Export Bake Pairs
|-- ui/
|   `-- panel.py             # N-panel UI
`-- report/
    `-- generator.py         # Console, JSON and HTML reports
```

---

## Development setup

The repo includes a `.vscode/settings.json` configured for the [Blender Development](https://marketplace.visualstudio.com/items?itemName=JacquesLucke.blender-development) extension. Install it, then use **Blender: Start** from the command palette to launch Blender with the addon loaded and auto-reloaded on save.

For IntelliSense on `bpy` and `bmesh`:

```bash
pip install fake-bpy-module-4.3
```

### Tests

`tests/check_*.py` build their own scenes and run headless in Blender (validation and export, LODs, topology, UVs, hard surface, baking, review regressions). `check_scene.py` also opens a real scene that is not committed: `Addon_Test.blend` at the repo root, or the one in `$env:AV_SCENE` (skipped if it's missing, never saved). `check_instant_meshes.py` needs the Instant Meshes executable in `$env:INSTANT_MESHES` and is skipped without it. From the repo root:

```powershell
.\tests\run.ps1                      # all checks
.\tests\run.ps1 check_topology       # just one
.\tests\run.ps1 -Blender "C:\path\to\blender.exe"
```

Blender is found via `-Blender`, `$env:BLENDER`, `blender` on PATH, the Microsoft Store install, or `Program Files\Blender Foundation`. Results go to `tests/_out/`; the script exits 1 if any check fails or doesn't finish.

`tests/bench.py` times every check on 16k, 260k and 1M-triangle meshes (not run by `run.ps1`; see its header). The plan and its status are in [`docs/ROADMAP.md`](docs/ROADMAP.md).

### Showroom (demo scene)

`demo/build_showroom.py` builds `demo/Showroom.blend` from code alone, so it has no third-party assets and can be shown anywhere:

```powershell
blender -b --factory-startup --python-exit-code 1 --python demo/build_showroom.py
```

It takes about 1.5 minutes (the sculpt row's retopo and bake are most of it). One collection per row:

| Row | What it shows |
|---|---|
| 01 Checks | An object made to trip each check (n-gons, flipped faces, a fin on a shared edge, degenerate faces, unapplied transforms, over the triangle budget, no material, overlapping UVs, warped quads, hard edges off seams, poles, duplicate faces, a bad name, uneven texel density, an orphan `UCX_`, a `_high` with no low, faces lying on each other, a Mirror left open, a 3 mm screw, an origin off the asset, an overlapping lightmap UV, too many materials, a missing texture file, micro-triangles, an orphan `SOCKET_`) and a clean reference |
| 02 Hard Surface | Hard Surface Prep with Bevel, Auto Unwrap, Make SubD High |
| 03 Topology | Clean Topology, Retopologize, Set Flow |
| 04 LODs | Generate LODs, and a hand-made LOD that sits away from its asset |
| 05 Bake | A baked normal map and its high-poly |
| 06 Export | An Unreal export with LODs, `UCX_` and `SOCKET_`; Set Pivot |
| 07 Heatmaps | Quad Warp, Triangle Quality, UV Stretch, Texel Density |
| 08 UVs | Set Texel Density, Map to Trim (with a trim sheet packed in the .blend) |
| 09 Collisions | Generate Collision (hull, box, capsule, sphere) and Decompose with CoACD on a concave arch |
| 10 Fix and Accept | Before and after Fix All; a warning accepted with its reason |
| 11 Modular Kit | A kit piece that fits the grid, one off it, one with a hole |
| 12 Rigged Character | A 19k-triangle tentacle on a 6-bone rig with a shape key and its skinned LODs; an arm with broken weights |
| 13 Sculpt to Game Asset | A 499k-triangle sculpt named `_high`, and the low Retopologize makes from it, unwrapped and baked |

It writes an `asset_validator.json` next to the .blend: the pivot-at-origin rule off (a showroom spreads its assets out), `modular.pattern` for row 11 and `uv.trim_sheets` for row 08. It checks itself at the end: the build fails, listing the station, if an object doesn't raise the check its label promises or a tool didn't leave its result (`Showroom_check.txt`). Heatmaps are drawn over the viewport and aren't saved in the file: select an object in row 07 and pick its heatmap in the panel (each label says which). The UV rows need Solid > Texture to show their textures. To demo, select a row's objects and press **Validate**.

---

## License

GPL-3.0-or-later (see [LICENSE](LICENSE)), as extensions.blender.org requires of add-ons. The bundled CoACD wheels are MIT, and Instant Meshes (BSD-3, not bundled) runs as a separate program: see [THIRD_PARTY_NOTICES.md](blender_asset_validator/THIRD_PARTY_NOTICES.md).

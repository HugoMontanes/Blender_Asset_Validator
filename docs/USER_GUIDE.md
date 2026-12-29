# Asset Validator: user guide

This guide is for artists: how to take a mesh from Blender to a game engine with the add-on, step by step, and what to do with each warning. Every check and setting is listed in the [README](../README.md).

## Install

1. Get the extension `.zip` (or build it: see the README's *Installation*).
2. In Blender, go to **Edit > Preferences > Get Extensions**, open the **⌄** menu at the top right and choose **Install from Disk**. Then pick the zip.
3. In a 3D Viewport, press **N** and open the **Asset Validator** tab.

Optional: to use Instant Meshes in Retopologize, download its executable from https://github.com/wjakob/instant-meshes and set its path in **Preferences > Add-ons > Asset Validator**.

## Before you start

- **Engine**: Unreal, Unity, Godot or Custom. It decides the file format, the naming rules (`SM_`, `UCX_`...) and how LODs and collisions are written. Pick it first: the checks follow it.
- **Preset**: `mobile` or `cinematic` change the budgets (triangles, texture size, texel density, materials). Leave it empty for the defaults.
- **What gets checked**: the selected meshes. Select the assets you're going to export.
- **Names**: the add-on reads roles from names.

| Name | What it is |
|---|---|
| `Chair` | the asset that's exported |
| `Chair_LOD1`, `Chair_LOD2` | its LODs (generated or made by hand) |
| `UCX_Chair`, `UCX_Chair_02` | its collision (the prefix depends on the Engine) |
| `SOCKET_Handle` | an Empty parented to the asset, for attachment points |
| `Chair_high` | the high-poly to bake from; it is never exported |

- A project can have its own rules in an `asset_validator.json` file next to the `.blend`. Ask whoever set up the project.

## Two ways to work

- **Validate Asset** runs every check at once. Use it on an asset that's nearly done.
- **Step by Step** (the checkbox at the top) splits the checks into six steps, in an order where fixing one step doesn't undo an earlier one. Click **Check Step**, sort out what it finds, then **Approve & Next**. A step with errors can't be approved, and a tick marks each approved step. Click any step to jump to it.

Under each finding you'll see a hint (→), and some of these buttons:

- **Fix** repairs this finding. **Fix All** / **Fix Step** run every Fix at once.
- **Show** opens Edit Mode with the faulty vertices, edges or faces selected.
- **The checkbox** on a warning accepts it: you're saying it's fine for this asset. You type the reason, it's saved on the object, and the report lists the warning as accepted. Errors can't be accepted: they block the export.

Every tool that changes the scene can be undone with **Ctrl+Z** (the files Export and Bake write stay on disk). Most have options in the redo panel (**F9**, or the box at the bottom left) right after you run them.

## Step 1: Object setup

The object as a whole: transforms, pivot, size, names, collisions, materials.

| Finding | What to do |
|---|---|
| Unapplied rotation or scale | **Fix** applies it, and its children's too. A rotated child (a door on its hinge) keeps its rotation on purpose. |
| Pivot far from the geometry | **Set Pivot > Base Center** (props, characters) or **Corner** (modular pieces). |
| Too small or too big | The scene units or the scale are wrong: 1 Blender unit = 1 m. |
| Not on the modular grid | Resize the piece to whole grid steps (1 m by default), and close any hole inside it. |
| Name doesn't match | **Fix** renames it, and its LODs and collisions with it (with Unreal: adds `SM_`). |
| Collision with no asset | The name after `UCX_` has a typo: rename it to match the asset. |
| Collision too concave | Engines collide with the convex hull: use **Decompose** to split it into convex parts. |
| `_high` with no low | Make sure the low is called `Chair` or `Chair_low`. |
| Empty slot, unused slot, too many materials | Delete the slot, or merge materials (each one is a draw call). |
| Texture missing, not a power of 2, too big | Point it at the file, or resize the image (512, 1024, 2048...). |
| Wrong colour space | **Fix**: normal, roughness and mask maps are Non-Color, base colour is sRGB. |
| Texture name without `T_` / suffix (Unreal) | Rename the file: `T_Chair_N`, `T_Chair_BC`, `T_Chair_ORM`... |

Tools for this step:
- **Generate Collision**: **Convex Hull**, **Box**, **Capsule** or **Sphere** around each selected asset, named for the Engine. In Edit Mode it wraps only the selected faces, so you can wrap a concave asset piece by piece.
- **Decompose**: splits a concave asset (an arch, an L-shaped counter) into several convex hulls. **Esc** stops it.
- **Set Pivot**: moves the origin and places the asset at the world origin. Its collisions, LODs and highs come with it.

## Step 2: Mesh integrity

Broken geometry that engines and bakers choke on.

| Finding | What to do |
|---|---|
| Invalid mesh data | **Fix** first: the other checks read the mesh after it. |
| Flipped faces | **Fix** turns them to face the same way as their part. |
| Inside-out part | **Show**, then **Mesh > Normals > Flip** (or **Recalculate Outside**). |
| Loose vertices or edges | **Fix** deletes them. |
| Edges with 3+ faces | **Show**, then delete the extra face (often a fin left after an extrude). |
| Zero-area faces | **Fix**. |
| Overlapping faces (z-fighting) | **Show**, then delete one of the copies. |
| Self-intersecting faces | **Show**, then move the vertices apart. Separate pieces that cross each other (kitbash) are fine. |
| Tiny pieces | **Fix** deletes them: they're smaller than 1 mm. |
| T-junction (INFO) | A vertex sitting on another piece's edge. Merge it in, or leave it if the piece is meant to be separate. |
| A modifier creates a problem | Adjust the modifier, or apply it and use the check's **Fix**. A Mirror with Merge off: **Fix** turns Merge on. |
| Too many bone weights | **Fix** keeps the largest ones (4, or 8 for Unreal). |
| Unweighted vertices | **Show**, then weight-paint them: otherwise they stay still while the rest moves. |
| Vertex group that deforms nothing | **Fix** removes it. If the name is misspelled, rename it to the bone instead. |

**Mesh Analysis** turns on Blender's own overlay (Thickness, Intersect, Distortion, Sharp, Overhang): red is worst. It only shows in Edit Mode; **Off** turns it off again.

## Step 3: Topology

Edge flow. This matters most on meshes that deform or that you'll subdivide or decimate.

| Finding | What to do |
|---|---|
| Ngons | Split them into quads or triangles: select two vertices and press **J**. The `cinematic` preset allows them. |
| Warped quads | **Fix** triangulates them; or flatten them by hand. **Show** selects them. |
| Poles on curved areas | Move the pole to a flat area or a hard corner. Poles on hard corners are fine. |
| Sliver triangles | Collapse or dissolve the thin edge. |

Tools for this step:
- **Clean Topology**: joins triangles into quads, dissolves flat edge loops and relaxes the rest, keeping the shape, the UVs and the hard edges.
- **Retopologize**: builds a new all-quad mesh, `Chair_Retopo` (or `Chair`, from a `Chair_high` sculpt), and hides the original. In the F9 panel, set *Target Triangles*, or the *Triangle Ratio*, which is capped at the budget. The mesh must be closed, with consistent normals.
- **Set Flow** (Edit Mode): select edge loops that went flat or dented (after a bevel or a cut), and it puts them back on the curve.
- **Heatmap > Quad Warp / Triangle Quality**: colours each face, blue fine and red bad. **✕** clears it. It's drawn over the viewport and never saved. Editing the mesh clears it: run it again.

## Step 4: Shading & UVs

| Finding | What to do |
|---|---|
| Hard edge not on a UV seam | Mark a seam there, or **Auto Unwrap**. Off a seam, the normal map shows a line. |
| Too many GPU vertices | Fewer hard edges and seams, or fewer triangles. The mobile limit is 65,535. |
| No UV map / collapsed UVs | **Auto Unwrap**. |
| Overlapping islands | **Auto Unwrap**, or pack them apart. Mirrored halves that are stacked on purpose aren't flagged. |
| Texel density off | **Set Texel Density**: *Copy from Active* matches the active asset. |
| Stretching islands | Add a seam where it stretches, then unwrap again. |
| Islands too close | Pack with a bigger margin: colours bleed in the mipmaps. |
| Island outside 0–1 | Move it in. Tiling materials (with `tiling` or `trim` in the name) and UDIMs may go outside. |
| Off the trim sheet strips | **Map to Trim** (Edit Mode, the faces selected). |
| Lightmap UV (UV1) overlaps | **Fix** rebuilds UV1 and leaves UV0 alone. |
| No Weighted Normal (mid-poly projects) | **Fix** adds one. |

The UV warnings have no **Fix** on purpose: repacking the UVs of a textured asset would break its textures. These tools rewrite UV0, so run them before you texture:

- **Hard Surface Prep**: one click for a hard-surface low-poly. It marks sharp edges, places seams on them, unwraps and packs, sets the texel density and adds a Weighted Normal. In F9, *Bevel Sharp Edges* gives mid-poly chamfers instead.
- **Auto Unwrap**: seams on the sharp edges, unwrap, cut what stretches, pack. Made for hard surface: on a sculpt or a scan it gives thousands of islands.
- **Set Texel Density**: one density for every island, from the profile or typed in.
- **Map to Trim** (Edit Mode): unwraps the selected faces onto one strip of the material's trim sheet.
- **Heatmap > Texel Density / UV Stretch** shows where.

Baking (for assets with a `_high`):
- **Make SubD High**: when there's no sculpt, it makes a hidden `Chair_high` by subdividing the low, with creases on the hard edges.
- **Bake Normals**: bakes `Chair_N.png` from the high into UV0 with Cycles. The cage and ray distance are measured for you, and the green channel follows the Engine.
- **Export Bake Pairs**: writes `Chair_low.fbx` and `Chair_high.fbx` for Substance Painter or Marmoset (match by mesh name).

## Step 5: Budget & LODs

| Finding | What to do |
|---|---|
| Over the triangle budget | **Fix** adds a Decimate modifier sized to the budget. For a cleaner result, **Retopologize** or reduce it by hand. The budget comes from the Preset (50,000 by default). |
| LODs that don't deform | Hand-made or older LODs of a rigged asset: delete them and **Generate LODs** again. |
| LOD strays too far | Raise its ratio in the config, or fix the LOD by hand. The line gives the screen size from which it's under a pixel off. |
| A LOD strays more than the next one | The previous level lost a shape: check it with **Heatmap > LOD Error** on the LOD. |
| Micro-triangles | Too small on screen at the distance where they're seen. **Show** selects them: merge or dissolve them, or, on the last LOD (or an asset without LODs), add a coarser LOD to take over further away. |

**Generate LODs** makes `Chair_LOD1..3` in a `LODs` collection, each from the previous level. A rigged asset's LODs keep its Armature, with the joints protected. Shape keys are baked in their current shape. An asset that already has a hand-made `_LOD1` is skipped.

## Step 6: Final check & export

Every check runs once more. With no errors left, **Export** writes one file per asset, with its LODs, collisions and sockets, to `//exports/` (next to the `.blend`): FBX for Unreal and Unity, `.glb` for Godot. The export validates again before writing anything.

## Long tools and Esc

Hard Surface Prep, Auto Unwrap and Decompose show their progress in the status bar, and **Esc** stops them. With Prep and Auto Unwrap, the meshes already done keep the result, and the one in progress goes back to how it was.

## Batch validation

A technical artist can validate a folder of `.blend` files from the command line, with HTML/JSON reports (for CI). See *Batch validation* in the README.

## Licence

GPL-3.0-or-later. The bundled CoACD library is MIT: see `THIRD_PARTY_NOTICES.md` inside the add-on.

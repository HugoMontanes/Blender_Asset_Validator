"""The guided pipeline: the checks split into steps the artist reviews and
approves one at a time, in an order where each step's fixes don't undo an
earlier one (decimating comes after the topology work, export last)."""
from typing import Optional

APPROVED = "asset_validator_approved"  # object property: indices of the steps approved on it

# (label, what the artist should look at, check function names; None = every check)
STEPS = [
    ("Object setup", "Applied transforms, pivot, real-world size, modular grid, names, collisions, sockets, high-poly pairs, materials and textures",
     {"check_transforms", "check_pivot", "check_size", "check_modular", "check_naming", "check_collisions", "check_sockets", "check_bake_pairs", "check_materials"}),
    ("Mesh integrity", "Flipped normals, loose and non-manifold geometry, zero-area faces, overlapping and self-intersecting faces, T-junctions, tiny pieces, what unapplied modifiers export, and skin weights",
     {"check_normals", "check_manifold", "check_degenerate_faces", "check_surface", "check_modifiers", "check_skin_weights"}),
    ("Topology", "Ngons, warped quads, poles and slivers. Clean Topology / Retopologize / Set Flow live here",
     {"check_ngons", "check_quad_planarity", "check_topology"}),
    ("Shading & UVs", "Hard edges off UV seams, GPU vertex cost (and the mobile limit), mid-poly Weighted Normal, UV overlaps, texel density, stretch, gaps, lightmap UV",
     {"check_shading", "check_weighted_normal", "check_uvs", "check_uv_layout", "check_lightmap_uv"}),
    ("Budget & LODs", "Triangle budget, then generate the LODs (a rigged or morphing asset's LODs come out static), how far each strays and the screen size to switch to it, micro-triangles",
     {"check_polycount", "check_lod_deform", "check_lod_error", "check_micro_triangles"}),
    ("Final check & export", "Every check once more, then export",
     None),
]


def step_checks(scene) -> Optional[set]:
    """Check names of the scene's current step, or None (all checks) outside guided mode."""
    if not getattr(scene, "asset_validator_guided", False):
        return None
    return STEPS[min(scene.asset_validator_step, len(STEPS) - 1)][2]


def step_approved(objects, index: int) -> bool:
    """Approvals live on the objects: a new object (Retopologize) or another
    selection starts unapproved."""
    return bool(objects) and all(index in obj.get(APPROVED, []) for obj in objects)


def approve_step(objects, index: int) -> None:
    for obj in objects:
        obj[APPROVED] = sorted({*obj.get(APPROVED, []), index})

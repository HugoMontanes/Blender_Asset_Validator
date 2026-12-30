"""Set Pivot: the origin to the centre of the base or the minimum corner of the box, and a root asset to the world
origin, with everything that fits it (collisions, LODs and theirs, highs, children) moving along."""
import bpy
import numpy as np
from mathutils import Matrix, Vector

from ..checks.transforms import _fixable
from ..core.roles import collisions_of, highs_of
from .lod import lods_of


def set_pivot(obj: bpy.types.Object, where: str, config: dict) -> str:
    """where: BASE or CORNER. ValueError (nothing changed) on a mesh shared, linked or animated."""
    if not _fixable(obj):
        raise ValueError(f"'{obj.name}' shares its mesh, is linked from another file or is animated: "
                         "moving its origin would move the others, or the animation would put it back")
    bpy.context.view_layer.update()  # matrix_world is stale after a parent's Set Pivot in the same click
    corners = np.array(obj.bound_box)  # object space, the mesh that exports
    lo, hi = corners.min(0), corners.max(0)
    p = Vector(lo) if where == "CORNER" else Vector(((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]))
    # shortcut: modifiers that read the origin (Mirror, Array by offset) move with it, as with Blender's Set Origin
    old = obj.matrix_world.copy()
    scene = bpy.context.scene.objects
    lods = [lod for lod in lods_of(obj) if scene.get(lod.name) == lod]  # lods_of looks in every scene
    followers = {*collisions_of(obj, config), *lods, *highs_of(obj, config),
                 *(c for lod in lods for c in collisions_of(lod, config))} - set(obj.children)
    shift = Matrix.Translation(-p)
    obj.data.transform(shift, shape_keys=True)
    for child in obj.children:  # sockets and parts keep their place on the geometry
        child.matrix_parent_inverse = shift @ child.matrix_parent_inverse
    pivot = old @ Matrix.Translation(p)
    new = pivot if obj.parent else Matrix.Translation(-pivot.translation) @ pivot  # a part stays on its parent
    obj.matrix_world = new
    move = new @ shift @ old.inverted()  # how far the geometry went in the world
    for other in followers:
        if (other.type == "MESH" and other.data.users == 1 and other.data.is_editable
                and np.allclose(np.array(other.matrix_world), np.array(old), atol=1e-6)):
            other.data.transform(shift, shape_keys=True)  # it shared the asset's transform: it keeps sharing it
            other.matrix_world = new
        else:
            other.matrix_world = move @ other.matrix_world
    return (f"'{obj.name}': origin at its {'base centre' if where == 'BASE' else 'corner'}"
            + ("" if obj.parent else ", placed at the world origin")
            + (f", with {len(followers)} collision(s)/LOD(s)/high(s)" if followers else ""))

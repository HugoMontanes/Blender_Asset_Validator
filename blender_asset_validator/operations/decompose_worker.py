"""CoACD in Blender's own Python (no bpy), started by collision.decompose_steps so Esc can kill it and a crash in
CoACD's C++ can't take the artist's session down.
    python -I decompose_worker.py <coacd's folder> <in.npz> <out.npz>
in: co (V, 3), tris (T, 3), threshold, max_hulls. out: co (all parts' vertices), counts (vertices per part)."""
import os
import sys

import numpy as np


def main(site, src, dst):
    sys.path.insert(0, site)
    import coacd
    coacd.set_log_level("error")
    with np.load(src) as job:
        mesh = coacd.Mesh(job["co"].astype(np.float64), job["tris"].astype(np.int64))
        parts = coacd.run_coacd(mesh, threshold=float(job["threshold"]), max_convex_hull=int(job["max_hulls"]), seed=0)
    co = np.concatenate([np.asarray(v, np.float64) for v, _ in parts]) if parts else np.empty((0, 3))
    partial = dst + ".part.npz"
    np.savez(partial, co=co, counts=np.array([len(v) for v, _ in parts], np.int64))
    os.replace(partial, dst)  # whole or not at all: the parent polls for it


if __name__ == "__main__":
    main(*sys.argv[1:4])

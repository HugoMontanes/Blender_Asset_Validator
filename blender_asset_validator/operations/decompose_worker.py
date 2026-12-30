"""CoACD in Blender's own Python (no bpy), started by collision.decompose_steps so Esc can kill it and a crash in
CoACD's C++ can't take the artist's session down.
    python -I decompose_worker.py <coacd's folder> <in.npz> <out.npz>
in: co (V, 3), tris (T, 3), threshold, max_hulls. out: co (all parts' vertices), counts (vertices per part)."""
import os
import sys
import threading

import numpy as np


def _watch_parent():
    """Blender holds our stdin pipe open: end of file means it was killed or crashed, so don't run on orphaned."""
    while os.read(0, 4096):  # the raw fd: a thread blocked in sys.stdin's buffered reader aborts the normal exit
        pass
    os._exit(1)


def main(site, src, dst):
    threading.Thread(target=_watch_parent, daemon=True).start()
    sys.path.insert(0, site)
    import coacd
    coacd.set_log_level("error")
    with np.load(src) as job:
        mesh = coacd.Mesh(job["co"].astype(np.float64), job["tris"].astype(np.int64))
        try:
            parts = coacd.run_coacd(mesh, threshold=float(job["threshold"]), max_convex_hull=int(job["max_hulls"]), seed=0)
        except OSError as e:  # Windows hands CoACD's C++ exception over as a bare 0xE06D7363
            sys.exit(f"CoACD's C++ code failed on this mesh ({e}); a mesh with no volume, such as a Solidify of "
                     "thickness 0, does that: use Generate Collision > Hull")
    co = np.concatenate([np.asarray(v, np.float64) for v, _ in parts]) if parts else np.empty((0, 3))
    partial = dst + ".part.npz"
    np.savez(partial, co=co, counts=np.array([len(v) for v, _ in parts], np.int64))
    os.replace(partial, dst)  # whole or not at all: the parent polls for it


if __name__ == "__main__":
    main(*sys.argv[1:4])

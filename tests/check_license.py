"""Phase 6: the add-on is GPL-3.0-or-later (extensions.blender.org requires it) and every bundled wheel's
licence is in THIRD_PARTY_NOTICES.md, word for word."""
import sys, os, re, traceback, tomllib, zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
ADDON = os.path.join(REPO, "blender_asset_validator")
OUT_DIR = os.path.join(HERE, "_out")
os.makedirs(OUT_DIR, exist_ok=True)
OUT = os.path.join(OUT_DIR, os.path.splitext(os.path.basename(__file__))[0] + ".txt")
out = open(OUT, "w", encoding="utf-8")
def say(m): out.write(m + "\n"); out.flush()
def check(name, cond, extra=""): say(f"{'PASS' if cond else 'FAIL'}  {name}  {extra}")
def read(path):
    with open(path, "rb") as f:
        return f.read()
try:
    with open(os.path.join(ADDON, "blender_manifest.toml"), "rb") as f:
        manifest = tomllib.load(f)
    check("the manifest's licence is GPL-3.0-or-later, with a copyright line",
          manifest["license"] == ["SPDX:GPL-3.0-or-later"] and manifest.get("copyright"), str(manifest["license"]))

    root, shipped = read(os.path.join(REPO, "LICENSE")), read(os.path.join(ADDON, "LICENSE"))
    check("LICENSE is the GPL v3 text, and the copy that ships in the extension is the same",
          root == shipped and root.lstrip().startswith(b"GNU GENERAL PUBLIC LICENSE") and b"Version 3, 29 June 2007" in root)

    notices = read(os.path.join(ADDON, "THIRD_PARTY_NOTICES.md")).decode("utf-8").replace("\r\n", "\n")
    for wheel in manifest["wheels"]:
        path = os.path.join(ADDON, wheel)
        name, version = os.path.basename(wheel).split("-")[:2]
        if not os.path.exists(path):
            say(f"SKIP  {wheel} not fetched (python tools/fetch_wheels.py)")
            continue
        with zipfile.ZipFile(path) as z:
            texts = [z.read(n).decode().replace("\r\n", "\n").strip() for n in z.namelist()
                     if re.search(r"\.dist-info/(licenses/)?LICEN[CS]E", n)]
        check(f"{os.path.basename(wheel)}: its version and licence text are in the notices",
              f"{name} {version}".lower() in notices.lower() and texts and all(t in notices for t in texts),
              f"{len(texts)} licence file(s)")
except Exception:
    say("EXCEPTION\n" + traceback.format_exc())
say("DONE")
out.close()
if "bpy" in sys.modules:
    import bpy
    bpy.ops.wm.quit_blender()

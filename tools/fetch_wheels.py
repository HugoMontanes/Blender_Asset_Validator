"""Downloads the wheels blender_manifest.toml lists into blender_asset_validator/wheels/ (they aren't committed).
Run it once before building the extension or running tests/check_decompose.py:
    python tools/fetch_wheels.py"""
import os
import re
import subprocess
import sys

ADDON = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "blender_asset_validator")
MANIFEST = os.path.join(ADDON, "blender_manifest.toml")

for name in re.findall(r'"\./wheels/([^"]+\.whl)"', open(MANIFEST, encoding="utf-8").read()):
    if os.path.exists(os.path.join(ADDON, "wheels", name)):
        continue
    package, version, _, _, platform = name[:-4].split("-")
    subprocess.run([sys.executable, "-m", "pip", "download", f"{package}=={version}", "--no-deps", "--only-binary=:all:",
                    "--python-version", "3.11", "--platform", platform.split(".")[-1], "-d", os.path.join(ADDON, "wheels")],
                   check=True)
    if not os.path.exists(os.path.join(ADDON, "wheels", name)):
        sys.exit(f"pip didn't fetch {name}: check the name in blender_manifest.toml")
print("wheels ready")

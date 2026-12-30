"""Runs every case of StressTest.blend through the add-on the way an artist would: Validate, Export, Generate
LODs, the heatmaps, Retopologize, Make SubD High + Bake, the tools that rewrite a mesh (each on a copy: Clean
Topology, Auto Unwrap, Prep, Set Texel Density, Map to Trim, Set Flow, Set Pivot, Generate Collision x4,
Decompose), Fix All and Export again, then Show, Mesh Analysis, Accept every warning, the guided steps and
Export Bake Pairs. Plus the whole scene on each engine and preset, and the CLI's report. One Blender per case,
so a crash or a hang is a finding, not the end of the run.
    python tests/stress/run_stress.py [--jobs 3] [--timeout 1500] [case ...]
Writes tests/stress/_out/results/<case>.json (after every step, so a killed run keeps what it did),
_out/logs/<case>.log, _out/work/<case>.blend (the case after its tools: open it to look) and _out/summary.json."""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(HERE, "_out")
BLEND = os.path.join(HERE, "StressTest.blend")
MANIFEST = os.path.join(HERE, "StressTest_manifest.json")
BLENDER = os.environ.get("BLENDER", r"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe")
SCENES = {"__whole_scene__": ("unreal", "NONE"), "__scene_unity__": ("unity", "NONE"), "__scene_godot__": ("godot", "NONE"),
          "__scene_mobile__": ("unreal", "mobile"), "__scene_cinematic__": ("unreal", "cinematic")}  # (engine, preset)
CLI_CASE = "__cli__"
COACD = os.path.join(OUT, "coacd_site")


# ------------------------------------------------------------------------------------------ orchestrator

def orchestrate(argv):
    from concurrent.futures import ThreadPoolExecutor
    jobs = int(argv[argv.index("--jobs") + 1]) if "--jobs" in argv else 3
    timeout = int(argv[argv.index("--timeout") + 1]) if "--timeout" in argv else 1500
    wanted = [a for i, a in enumerate(argv) if not a.startswith("--") and (i == 0 or argv[i - 1] not in ("--jobs", "--timeout"))]
    with open(MANIFEST, encoding="utf-8") as f:
        cases = json.load(f)
    names = [c["name"] for c in cases] + [*SCENES, CLI_CASE]
    names = [n for n in names if not wanted or n in wanted]
    weight = {c["name"]: c.get("tris", 0) for c in cases}
    names.sort(key=lambda n: -weight.get(n, 10 ** 9 if n in SCENES or n == CLI_CASE else 0))  # heaviest first: they set the wall time
    for d in ("results", "logs", "work"):
        os.makedirs(os.path.join(OUT, d), exist_ok=True)
    unpack_coacd()

    def run(name):
        safe = _safe(name)
        log = os.path.join(OUT, "logs", safe + ".log")
        t = time.perf_counter()
        report = os.path.join(OUT, "work", "cli_report.html")
        command = ([BLENDER, "-b", "--factory-startup", "--python", os.path.join(REPO, "blender_asset_validator", "cli.py"),
                    "--", "--jobs", "1", "--report", report, BLEND] if name == CLI_CASE else
                   [BLENDER, "-b", "--factory-startup", "--python-exit-code", "2", "--python", __file__, "--", "case", name])
        result_path = os.path.join(OUT, "results", safe + ".json")
        for stale in (report if name == CLI_CASE else None, result_path):  # a case killed before its first step left none
            if stale and os.path.exists(stale):
                os.remove(stale)
        with open(log, "w", encoding="utf-8", errors="replace") as out:
            try:
                code = subprocess.run(command, stdout=out, stderr=subprocess.STDOUT, timeout=timeout).returncode
            except subprocess.TimeoutExpired:
                code = "timeout"
                kill_blender(name)
        seconds = time.perf_counter() - t
        result = json.load(open(result_path, encoding="utf-8")) if os.path.exists(result_path) else {"case": name, "steps": []}
        if name == CLI_CASE:  # exit 1 = the scene has errors, which it does on purpose
            result["steps"] = [{"step": "cli", "ok": code in (0, 1) and os.path.exists(report),
                                "report_bytes": os.path.getsize(report) if os.path.exists(report) else 0}]
        result["process"] = {"exit": code, "seconds": round(seconds, 1)}
        with open(result_path, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=1, ensure_ascii=False)
        print(f"{name:32s} exit={code!s:8s} {seconds:7.1f}s  {verdict(result)}", flush=True)
        return result

    t0 = time.perf_counter()
    with ThreadPoolExecutor(jobs) as pool:
        results = list(pool.map(run, names))
    with open(os.path.join(OUT, "summary.json"), "w", encoding="utf-8") as f:
        json.dump({"seconds": round(time.perf_counter() - t0), "results": results}, f, indent=1, ensure_ascii=False)
    print(f"done in {time.perf_counter() - t0:.0f}s -> {os.path.join(OUT, 'summary.json')}")


def verdict(result):
    steps = result.get("steps", [])
    crashed = [s["step"] for s in steps if not s.get("ok", True)]
    cut = [s["step"] for s in steps if "ok" not in s]  # started, never finished: the run was killed in it
    v = next((s for s in steps if s["step"] == "validate"), None)
    e = v.get("expectation") if v else None
    bad = [f"missed {e['missed']}" if e and e["missed"] else "", f"false+ {e['false_positive']}" if e and e["false_positive"] else "",
           "no validation" if v is None and not steps else ""]
    bad += [f"{s['step']}: {s['finding']}" for s in steps if s.get("finding")]
    bad += [f"CUT in {cut}" if cut else "", "TIMEOUT" if result.get("process", {}).get("exit") == "timeout" else ""]
    return " ".join(b for b in bad if b) + (f" FAILED {crashed}" if crashed else "") or "as expected"


def kill_blender(name):
    """The Store's launcher starts Blender apart from itself: a timeout kills the launcher and leaves Blender running."""
    # ponytail: Windows only, the one platform the Store launcher detaches on (a CoACD worker stops once its Blender is gone)
    if sys.platform == "win32":
        tail = "cli.py*" if name == CLI_CASE else "case " + name.replace("'", "''")
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        "Get-CimInstance Win32_Process -Filter \"Name='blender.exe'\" | Where-Object { $_.CommandLine -like '*"
                        + tail + "' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"])


def unpack_coacd():
    """CoACD from this platform's wheel, where an installed extension's wheels land (on sys.path), once per run."""
    import glob
    import shutil
    import zipfile
    tag = {"win32": "win_amd64", "linux": "manylinux", "darwin": "macosx"}.get(sys.platform, sys.platform)
    wheels = glob.glob(os.path.join(REPO, "blender_asset_validator", "wheels", f"coacd-*{tag}*.whl"))
    shutil.rmtree(COACD, ignore_errors=True)  # a half-unpacked one from a killed run can't be reused
    if not wheels:
        print("no CoACD wheel (python tools/fetch_wheels.py): Decompose will say it isn't installed")
        return
    try:
        zipfile.ZipFile(wheels[0]).extractall(COACD)
    except PermissionError as e:  # a CoACD worker left from a killed run holds its DLL
        print(f"CoACD not unpacked ({e}): stop the leftover python.exe running decompose_worker.py")


def _memory_gb():
    """This process's private memory now and its peak commit so far (can exceed Task Manager's peak), in GB: which step grows the case. Windows only."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [(n, ctypes.c_size_t) for n in (
            "peak_ws", "ws", "peak_paged", "paged", "peak_nonpaged", "nonpaged", "pagefile", "peak_pagefile", "private")]
    kernel, psapi = ctypes.windll.kernel32, ctypes.windll.psapi
    kernel.GetCurrentProcess.restype = wintypes.HANDLE  # a 64-bit pseudo-handle: as the default int it reads 0
    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
    c = Counters(cb=ctypes.sizeof(Counters))
    if not psapi.GetProcessMemoryInfo(kernel.GetCurrentProcess(), ctypes.byref(c), c.cb):
        return None  # failed: zeros would read as a case using no memory
    return {"now": round(c.private / 2**30, 2), "peak": round(c.peak_pagefile / 2**30, 2)}


def _safe(name):
    return "".join(c if c.isalnum() or c in "_-" else "_" for c in name)[:80]


# ------------------------------------------------------------------------------------------ inside Blender

def in_blender(name):
    import contextlib
    import faulthandler
    import io
    import shutil
    import traceback
    # A hang shows up as the stack it's stuck in (STRESS_DUMP seconds apart, default 300), in a file of its own:
    # the Store's launcher passes no stderr on
    stacks = open(os.path.join(OUT, "logs", _safe(name) + ".stacks.txt"), "w")
    faulthandler.dump_traceback_later(int(os.environ.get("STRESS_DUMP", 300)), repeat=True, file=stacks)

    import bpy
    import numpy as np
    sys.path.insert(0, REPO)
    import blender_asset_validator as bav
    from blender_asset_validator.core import engine
    from blender_asset_validator.core.registry import get_checks
    from blender_asset_validator.core.roles import role

    with open(MANIFEST, encoding="utf-8") as f:
        cases = {c["name"]: c for c in json.load(f)}
    if os.path.isdir(COACD):
        sys.path.insert(0, COACD)
    if name in SCENES:
        engine_name, preset = SCENES[name]
        case = {"name": name, "intent": f"Select everything and Validate once, like an artist checking a whole scene ({engine_name}, preset {preset})",
                "objects": sorted({o for c in cases.values() for o in c["objects"]}), "select": None,
                "expect": [], "forbid": [], "artist_ok": [], "gap": "", "tools": ["validate"], "engine": engine_name, "preset": preset}
    else:
        case = cases[name]
    safe = _safe(name)
    work = os.path.join(OUT, "work", safe)
    shutil.rmtree(work, ignore_errors=True)  # exports and bakes of an earlier run would read as this one's
    os.makedirs(work, exist_ok=True)
    result = {"case": name, "intent": case["intent"], "steps": []}
    result_path = os.path.join(OUT, "results", safe + ".json")

    def flush():
        with open(result_path, "w", encoding="utf-8") as f:
            json.dump(result, f, indent=1, ensure_ascii=False, default=str)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    bav.register()
    with open(os.path.join(HERE, engine.PROJECT_CONFIG), encoding="utf-8") as f:
        project = json.load(f)  # the scene's own, written by build_stress_scene.py
    project.update({"export": {"path": "//exports/"}, "bake": {"path": "//bakes/"}})
    for key, value in case.get("config", {}).items():
        project[key] = {**project.get(key, {}), **value}
    with open(os.path.join(work, engine.PROJECT_CONFIG), "w", encoding="utf-8") as f:
        json.dump(project, f)
    t = time.perf_counter()
    with bpy.data.libraries.load(BLEND, link=False) as (src, dst):
        dst.objects = [n for n in case["objects"] if n in src.objects]
    scene = bpy.context.scene
    for obj in dst.objects:
        if obj is not None:
            scene.collection.objects.link(obj)
    scene.asset_validator_engine = case.get("engine", "unreal")
    scene.asset_validator_preset = case.get("preset", "NONE")
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(work, safe + ".blend"))
    result["load_seconds"] = round(time.perf_counter() - t, 2)
    config = engine.load_config()

    def objs(names):
        return [bpy.data.objects[n] for n in names if n in bpy.data.objects]

    selected = objs(case["select"]) if case["select"] else [o for o in scene.objects if o.type == "MESH"]
    meshes = [o for o in selected if o.type == "MESH"]
    tris = sum(_tris(o) for o in meshes)
    result["tris"] = tris
    tools = case["tools"]
    every = ["validate", "export", "lods", "heatmap", "retopo", "subd_high", "bake", "clean", "unwrap", "prep", "texel", "trim", "flow",
             "pivot", "fix_all", "show", "analysis", "waive", "steps", "bake_pairs", "collision", "decompose"]  # crash and hang last
    if tools == "auto":
        tools = (every if tris <= 100_000 else
                 ["validate", "export", "lods", "heatmap", "retopo", "clean", "texel", "pivot", "fix_all", "waive", "steps", "collision"]
                 if tris <= 600_000 else
                 ["validate", "export", "lods", "fix_all", "heatmap", "waive", "collision"])  # the slowest last: a timeout keeps the rest
    elif tools == "all":
        tools = every
    if os.environ.get("STRESS_TOOLS"):  # e.g. STRESS_TOOLS=validate,lods to look at one step
        tools = os.environ["STRESS_TOOLS"].split(",")
    result["tools"] = tools

    def select(objects):
        for o in scene.objects:
            o.select_set(False)
        for o in objects:
            o.hide_set(False)
            o.select_set(True)
        if objects:
            bpy.context.view_layer.objects.active = objects[0]

    def issues(objects):
        """{object: {check: worst severity}} of warnings and errors, plus the full list."""
        res = engine.run_validation(config, objects)
        found = {}
        for r in res:
            if r.severity.value in ("WARNING", "ERROR") and r.waived is None:
                worst = found.setdefault(r.object_name, {})
                worst[r.check_name] = "ERROR" if r.severity.value == "ERROR" or worst.get(r.check_name) == "ERROR" else "WARNING"
        return res, found

    def step(label, fn):
        entry = {"step": label, "started": True}
        result["steps"].append(entry)
        flush()
        out = io.StringIO()
        t = time.perf_counter()
        try:
            with contextlib.redirect_stdout(out):
                entry.update(fn() or {})
            entry["ok"] = True
        except Exception:
            entry["ok"] = False
            entry["error"] = traceback.format_exc()[-3000:]
        entry["seconds"] = round(time.perf_counter() - t, 2)
        entry["memory_gb"] = _memory_gb()
        entry["printed"] = out.getvalue()[-4000:]
        entry.pop("started")
        flush()
        if bpy.context.mode != "OBJECT":
            bpy.ops.object.mode_set(mode="OBJECT")
        return entry

    def op(call, **kw):
        try:
            return sorted(call(**kw))
        except RuntimeError as e:  # operator reported an ERROR
            return [f"RuntimeError: {str(e).strip()[:500]}"]

    # 1. Validate, with each check timed
    def validate():
        res, found = issues(selected)
        base_found.update({o: found.get(o.name, {}) for o in selected})  # by object: Fix All renames them (SM_)
        timings = {}
        roles = {o: role(o, config) for o in meshes}
        for check in get_checks():
            targets = [o for o in meshes if roles[o] in check.roles]
            if targets:
                t = time.perf_counter()
                try:
                    check(targets, config)
                except Exception as e:
                    timings[check.__name__ + " RAISED"] = str(e)[:300]
                timings[check.__name__] = round(time.perf_counter() - t, 3)
        scope = {case["on"]: found.get(case["on"], {})} if case.get("on") else found  # expectations about one object
        fired = {c for d in scope.values() for c in d}
        errors = {c for d in scope.values() for c, s in d.items() if s == "ERROR"}
        forbid = set(case["forbid"])
        false_positive = sorted((fired & forbid) | ({"*error"} if "*error" in forbid and errors else set()))
        return {
            "results": [{"object": r.object_name, "check": r.check_name, "severity": r.severity.value,
                         "message": r.message[:300], "fix": r.fix is not None} for r in res],
            "check_seconds": timings,
            "expectation": {"missed": sorted(set(case["expect"]) - fired), "false_positive": false_positive,
                            "artist_ok_fired": sorted(set(case["artist_ok"]) & fired), "fired": sorted(fired),
                            "errors": sorted(errors), "gap": case["gap"]},
        }

    base_found = {}


    def export(tag):
        def run():
            select(selected)
            ret = op(bpy.ops.asset_validator.export)
            folder = os.path.join(work, "exports")
            files = {f: os.path.getsize(os.path.join(folder, f)) for f in os.listdir(folder)} if os.path.isdir(folder) else {}
            return {"return": ret, "files": files}
        return run

    def delta(objects, reference):
        """Checks firing on the tool's output that didn't on its source (what the tool broke) and the other way round."""
        res, found = issues(objects)
        fired = {c for o in objects for c in found.get(o.name, {})}
        why = {(r.object_name, r.check_name): r.message[:200] for r in reversed(res) if r.severity.value in ("WARNING", "ERROR")}  # the first of each
        out = {"gone": sorted(set(reference) - fired)} if objects else {}
        for o in objects:
            new = {c: s for c, s in found.get(o.name, {}).items() if c not in reference}
            out[o.name] = {"tris": _tris(o), "issues": found.get(o.name, {}), "introduced": new,
                           "why": {c: why.get((o.name, c), "") for c in new},
                           "shape_keys": len(o.data.shape_keys.key_blocks) if o.type == "MESH" and o.data.shape_keys else 0}
        return out

    def source_issues(objects):
        return {c for o in objects for c in base_found.get(o, {})}

    def lods():
        from blender_asset_validator.operations.lod import lods_of
        assets = [o for o in meshes if role(o, config) == "asset"]
        select(assets)
        ret = op(bpy.ops.asset_validator.generate_lods)
        made = [l for o in assets for l in lods_of(o)]
        return {"return": ret, "lods": delta(made, source_issues(assets)),
                "stray": [l.name for l in made if "asset_validator_lod_stray" in l]}

    def retopo():
        before = set(bpy.data.objects)
        select(meshes)
        ret = op(bpy.ops.asset_validator.retopologize, ratio=0.5)
        made = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
        return {"return": ret, "made": delta(made, source_issues(meshes))}

    def subd_high():
        before = set(bpy.data.objects)
        select(meshes)
        ret = op(bpy.ops.asset_validator.make_high)
        made = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
        return {"return": ret, "highs": {o.name: _tris(o, evaluated=True) for o in made}}

    def bake():
        select(meshes)
        return {"return": op(bpy.ops.asset_validator.bake_normals),
                "images": [i.name for i in bpy.data.images if i.name.endswith("_N")]}

    def on_copies(label, operator, edit=None, **kw):
        """operator on a copy of each asset mesh; edit = "FACE" or "EDGE" runs it in Edit Mode on what the mesh has
        selected, or on everything if nothing is."""
        def run():
            copies = []
            for o in meshes:
                if role(o, config) != "asset":
                    continue
                c = o.copy()
                c.data = o.data.copy()
                c.name = o.name[:52] + "_Copy"
                scene.collection.objects.link(c)
                copies.append((o, c))
            if not copies:
                return {"skipped": "no asset meshes"}
            before = set(bpy.data.objects)
            start = {c: _co(c) for _, c in copies}
            select([c for _, c in copies])
            if edit:
                chosen = any(e.select for _, c in copies for e in (c.data.polygons if edit == "FACE" else c.data.edges))
                bpy.ops.object.mode_set(mode="EDIT")
                bpy.ops.mesh.select_mode(type=edit)
                if not chosen:
                    bpy.ops.mesh.select_all(action="SELECT")
            ret = op(operator, **kw)
            if bpy.context.mode != "OBJECT":
                bpy.ops.object.mode_set(mode="OBJECT")
            reference = source_issues([o for o, _ in copies])
            out = {"return": ret, "copies": delta([c for _, c in copies], reference)}
            for _, c in copies:  # how far the tool moved the vertices, when it kept them
                end = _co(c)
                if len(end) == len(start[c]) and len(end):
                    out["copies"][c.name]["moved_m"] = float(np.nanmax(np.linalg.norm(end - start[c], axis=1)))
            made = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
            if made:  # collision meshes: validated with their asset, whose checks read them
                out["made"] = delta(made, reference)
            for o, c in copies:  # keep the result in the work file, out of the way
                c.name = o.name[:48] + "_" + label
            for o in [c for _, c in copies] + made:
                o.hide_set(True)
            return out
        return run

    def collisions():
        return {shape: on_copies(f"Col{shape.title()}", bpy.ops.asset_validator.generate_collision, shape=shape)()
                for shape in ("HULL", "BOX", "CAPSULE", "SPHERE")}

    def heatmaps():
        from blender_asset_validator.operations.heatmap import METRICS, shown_colors
        from blender_asset_validator.operations.lod import lods_of
        out = {}
        for metric in METRICS:
            targets = [l for o in meshes for l in lods_of(o)] if metric == "LOD_ERROR" else meshes
            if not targets:
                out[metric] = {"skipped": "no LODs"}
                continue
            select(targets)
            t = time.perf_counter()
            ret = op(bpy.ops.asset_validator.show_heatmap, metric=metric)
            out[metric] = {"return": ret, "seconds": round(time.perf_counter() - t, 2),
                           "drawn": sum(shown_colors(o) is not None for o in targets), "of": len(targets)}
        out["clear"] = op(bpy.ops.asset_validator.clear_heatmap)
        return out

    def validated_results():
        from blender_asset_validator.core.state import get_results
        select(selected)
        bpy.ops.asset_validator.validate()
        return get_results() or []

    def show():
        results = validated_results()
        shown = []
        for i, r in enumerate(results):
            if r.select is not None and len(shown) < 40:
                shown.append([r.object_name, r.check_name, op(bpy.ops.asset_validator.select_result, result_index=i)])
        return {"shown": len(shown), "failed": [s for s in shown if s[2] != ["FINISHED"]]}

    def analysis():
        select(meshes)
        return {kind: op(bpy.ops.asset_validator.mesh_analysis, analysis=kind)
                for kind in ("THICKNESS", "INTERSECT", "DISTORT", "SHARP", "OVERHANG", "OFF")}

    def waive():
        from blender_asset_validator.core.waivers import apply_waivers
        results = validated_results()
        accepted, refused = 0, {}
        for i, r in enumerate(results):
            apply_waivers(results)  # an accepted warning's twins (same object and check) are accepted with it
            if r.waived is not None or not r.object_name or r.severity.value not in ("WARNING", "ERROR"):
                continue
            ret = op(bpy.ops.asset_validator.waive_result, result_index=i, reason="stress: accepted")
            if r.severity.value == "WARNING" and ret == ["FINISHED"]:
                accepted += 1
            elif r.severity.value == "WARNING" or ret == ["FINISHED"]:
                refused[f"{r.object_name} {r.check_name} {r.severity.value}"] = ret
        left = [f"{r.object_name} {r.check_name}" for r in engine.run_validation(config, selected)
                if r.severity.value == "WARNING" and r.object_name and r.waived is None]
        entry = {"accepted": accepted, "unexpected": refused, "left": left[:30]}
        if refused or left:
            entry["finding"] = f"{len(refused)} accept(s) went wrong, {len(left)} warning(s) still open"
        return entry

    def steps():
        from blender_asset_validator.core.state import get_results
        from blender_asset_validator.core.steps import STEPS
        scene.asset_validator_guided = True
        select(selected)
        try:
            per_step = {}
            for i, (title, _, _) in enumerate(STEPS):
                bpy.ops.asset_validator.go_to_step(index=i)
                per_step[title] = sorted({r.check_name for r in get_results() or []})
            bpy.ops.asset_validator.go_to_step(index=0)
            walk = []
            while True:
                i = scene.asset_validator_step
                walk.append([STEPS[i][0], op(bpy.ops.asset_validator.approve_step)])
                if scene.asset_validator_step == i:  # blocked by errors, or the last
                    break
        finally:
            scene.asset_validator_guided = False
        final = set(per_step[STEPS[-1][0]])
        outside = sorted(final - {c for title, found in per_step.items() if title != STEPS[-1][0] for c in found})
        entry = {"per_step": per_step, "walk": walk, "reached": STEPS[scene.asset_validator_step][0]}
        if outside:
            entry["finding"] = f"{outside} fire only in the final check, in no step of their own"
        return entry

    def bake_pairs():
        select(selected)
        ret = op(bpy.ops.asset_validator.export_bake_pairs)
        folder = os.path.join(work, "bakes")
        return {"return": ret, "files": sorted(os.listdir(folder)) if os.path.isdir(folder) else []}

    def fix_all():
        select(selected)
        bpy.ops.asset_validator.validate()
        ret = op(bpy.ops.asset_validator.fix_all)
        after = delta(meshes, source_issues(meshes))
        _, found = issues(selected)
        remaining_fixable = [(r.object_name, r.check_name) for r in engine.run_validation(config, selected) if r.fix is not None]
        return {"return": ret, "after": after, "still_fixable": remaining_fixable[:50]}

    ops = bpy.ops.asset_validator
    plan = {
        "validate": validate, "export": export("as-is"), "lods": lods, "heatmap": heatmaps, "retopo": retopo,
        "subd_high": subd_high, "bake": bake, "clean": on_copies("Clean", ops.clean_topology),
        "unwrap": on_copies("Unwrap", ops.auto_unwrap), "prep": on_copies("Prep", ops.hard_surface_prep, bevel=True),
        "texel": on_copies("Texel", ops.set_texel_density, density=512), "trim": on_copies("Trim", ops.map_to_trim, edit="FACE", strip=2),
        "flow": on_copies("Flow", ops.set_flow, edit="EDGE"), "pivot": on_copies("Pivot", ops.set_pivot, where="BASE"),
        "collision": collisions, "decompose": on_copies("Hulls", ops.decompose_collision),
        "fix_all": fix_all, "show": show, "analysis": analysis, "waive": waive, "steps": steps, "bake_pairs": bake_pairs,
    }
    for tool in tools:
        if tool == "bake" and tris > 30_000:
            continue  # Cycles in -b: a big bake is minutes of CPU for little news
        step(tool, plan[tool])
        if tool == "fix_all":
            step("export_after_fix", export("after Fix All"))
    t = time.perf_counter()
    bpy.ops.wm.save_mainfile()
    result["save_seconds"] = round(time.perf_counter() - t, 2)
    result["done"] = True
    flush()


def _co(obj):
    import numpy as np
    co = np.empty(len(obj.data.vertices) * 3, np.float32)
    obj.data.vertices.foreach_get("co", co)
    return co.reshape(-1, 3)


def _tris(obj, evaluated=False):
    import bpy
    if obj.type != "MESH":
        return 0
    if evaluated:
        from blender_asset_validator.core.mesh_utils import evaluated_triangle_count
        return evaluated_triangle_count(obj)
    import numpy as np
    total = np.empty(len(obj.data.polygons), np.int32)
    obj.data.polygons.foreach_get("loop_total", total)
    return int((total - 2).sum())


if __name__ == "__main__":
    if "--" in sys.argv and sys.argv[sys.argv.index("--") + 1:][:1] == ["case"]:
        in_blender(sys.argv[sys.argv.index("--") + 2])
    else:
        orchestrate(sys.argv[1:])

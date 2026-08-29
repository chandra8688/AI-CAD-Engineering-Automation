"""
Sprint A0 Correction — FreeCAD Pipeline Runner
================================================
Detects FreeCAD installation, finds bundled Python,
and runs the FreeCAD-specific scripts (s07-s10) using
FreeCAD's own Python interpreter.

This is necessary because FreeCAD modules (FreeCAD, Part, TechDraw)
only exist inside FreeCAD's bundled Python environment.
"""

import os
import sys
import json
import subprocess
from datetime import datetime

BASE_DIR     = os.path.dirname(os.path.abspath(__file__))
REPORTS_DIR  = os.path.join(BASE_DIR, "..", "reports")
OUTPUTS_DIR  = os.path.join(BASE_DIR, "..", "outputs")

FREECAD_BIN_CANDIDATES = [
    r"C:\Program Files\FreeCAD 1.1\bin",
    r"C:\Program Files\FreeCAD 1.0\bin",
    r"C:\Program Files\FreeCAD 0.21\bin",
    r"C:\Program Files\FreeCAD 0.20\bin",
    r"C:\Program Files\FreeCAD\bin",
    r"C:\Users\Chandra Shekar\AppData\Local\Programs\FreeCAD\bin",
]


def find_freecad_bin():
    """Find FreeCAD bin directory."""
    for d in FREECAD_BIN_CANDIDATES:
        if os.path.isdir(d) and os.path.exists(os.path.join(d, "FreeCAD.exe")):
            return d
    # Wider search in Program Files
    for base in [r"C:\Program Files", r"C:\Program Files (x86)"]:
        if not os.path.isdir(base):
            continue
        for entry in os.listdir(base):
            if "freecad" in entry.lower():
                candidate = os.path.join(base, entry, "bin")
                if os.path.isdir(candidate) and os.path.exists(os.path.join(candidate, "FreeCAD.exe")):
                    return candidate
    return None


def find_freecad_python(bin_dir):
    """Find bundled Python in FreeCAD bin directory."""
    for name in ["python.exe", "python311.exe", "python310.exe", "python39.exe"]:
        p = os.path.join(bin_dir, name)
        if os.path.exists(p):
            return p
    # Any python*.exe
    for f in os.listdir(bin_dir):
        if f.lower().startswith("python") and f.lower().endswith(".exe"):
            return os.path.join(bin_dir, f)
    return None


def run_script(python_exe, script_path, env=None):
    """Run a script with FreeCAD's Python and capture result."""
    print(f"\n  Running: {os.path.basename(script_path)}")
    print(f"  Python:  {python_exe}")
    start = datetime.utcnow()
    try:
        result = subprocess.run(
            [python_exe, "-X", "utf8", script_path],
            capture_output=False,
            timeout=120,
            env=env,
        )
        elapsed = (datetime.utcnow() - start).total_seconds()
        return result.returncode == 0, elapsed
    except subprocess.TimeoutExpired:
        return False, 120.0
    except Exception as e:
        print(f"  ERROR: {e}")
        return False, 0.0


def main():
    print("=" * 60)
    print("SPRINT A0 CORRECTION -- FREECAD PIPELINE RUNNER")
    print("=" * 60)
    os.makedirs(REPORTS_DIR, exist_ok=True)
    os.makedirs(OUTPUTS_DIR, exist_ok=True)

    # ── Find FreeCAD ──────────────────────────────────────────────
    freecad_bin = find_freecad_bin()
    if not freecad_bin:
        print("\nFAIL: FreeCAD not installed or not found.")
        print("  Searched:")
        for d in FREECAD_BIN_CANDIDATES:
            print(f"    {d}")
        result = {
            "status": "BLOCKED",
            "reason": "FreeCAD not installed",
            "timestamp": datetime.utcnow().isoformat() + "Z",
        }
        with open(os.path.join(REPORTS_DIR, "freecad_pipeline_report.json"), "w") as f:
            json.dump(result, f, indent=2)
        return 1

    freecad_exe  = os.path.join(freecad_bin, "FreeCAD.exe")
    freecadcmd   = os.path.join(freecad_bin, "FreeCADCmd.exe")
    freecad_py   = find_freecad_python(freecad_bin)

    print(f"\nFreeCAD bin:    {freecad_bin}")
    print(f"FreeCAD.exe:    {'FOUND' if os.path.exists(freecad_exe) else 'NOT FOUND'}")
    print(f"FreeCADCmd.exe: {'FOUND' if os.path.exists(freecadcmd) else 'NOT FOUND'}")
    print(f"Bundled Python: {freecad_py or 'NOT FOUND'}")

    if not freecad_py:
        print("\nFAIL: FreeCAD bundled Python not found.")
        return 1

    # ── Environment for FreeCAD Python ─────────────────────────────
    env = os.environ.copy()
    env["PATH"] = freecad_bin + os.pathsep + env.get("PATH", "")
    env["FREECAD_USER_HOME"] = os.path.join(OUTPUTS_DIR, "freecad_user")

    # ── Run FreeCAD scripts ────────────────────────────────────────
    scripts = [
        ("s07_freecad_verify_install.py",  "FreeCAD installation verification"),
        ("s08_freecad_step_import.py",     "FreeCAD STEP import + FCStd save"),
        ("s09_freecad_techdraw.py",        "FreeCAD TechDraw page + views"),
        ("s10_freecad_pdf_export.py",      "FreeCAD TechDraw export test"),
    ]

    pipeline_results = []
    for script_name, label in scripts:
        script_path = os.path.join(BASE_DIR, script_name)
        if not os.path.exists(script_path):
            print(f"\n  SKIP: {script_name} not found")
            pipeline_results.append({"script": script_name, "status": "SKIP"})
            continue
        print(f"\n{'='*60}")
        print(f"STEP: {label}")
        print(f"{'='*60}")
        ok, elapsed = run_script(freecad_py, script_path, env=env)
        status = "PASS" if ok else "FAIL"
        print(f"  -> {status}  ({elapsed:.1f}s)")
        pipeline_results.append({
            "script": script_name,
            "label": label,
            "status": status,
            "elapsed": elapsed,
        })

    # ── Summary ────────────────────────────────────────────────────
    print(f"\n{'='*60}")
    print("FREECAD PIPELINE SUMMARY")
    print(f"{'='*60}")
    passed = sum(1 for r in pipeline_results if r["status"] == "PASS")
    failed = sum(1 for r in pipeline_results if r["status"] == "FAIL")
    skipped = sum(1 for r in pipeline_results if r["status"] == "SKIP")

    for r in pipeline_results:
        icon = {"PASS": "OK", "FAIL": "XX", "SKIP": "--"}.get(r["status"], "??")
        print(f"  [{icon}] {r.get('label', r['script'])}")

    print(f"\n  PASS={passed}  FAIL={failed}  SKIP={skipped}")

    report = {
        "freecad_bin": freecad_bin,
        "freecad_exe": freecad_exe,
        "freecad_python": freecad_py,
        "steps": pipeline_results,
        "summary": {"pass": passed, "fail": failed, "skip": skipped},
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }
    report_path = os.path.join(REPORTS_DIR, "freecad_pipeline_report.json")
    with open(report_path, "w") as f:
        json.dump(report, f, indent=2)
    print(f"\nReport -> {report_path}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

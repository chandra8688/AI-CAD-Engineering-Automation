"""
Sprint A0 Correction — FreeCAD Environment Verification
=========================================================
Discovers and verifies the actual FreeCAD installation.
Checks:
  - executable path(s)
  - FreeCADCmd availability
  - version
  - Python API access (FreeCAD module importable)
  - TechDraw workbench availability

Run this AFTER FreeCAD is installed.
"""

import os
import sys
import json
import subprocess
from datetime import datetime

REPORT = {}

# Known FreeCAD installation paths (Windows)
CANDIDATE_PATHS = [
    r"C:\Program Files\FreeCAD 1.1\bin\FreeCAD.exe",
    r"C:\Program Files\FreeCAD 1.0\bin\FreeCAD.exe",
    r"C:\Program Files\FreeCAD 0.21\bin\FreeCAD.exe",
    r"C:\Program Files\FreeCAD 0.20\bin\FreeCAD.exe",
    r"C:\Program Files\FreeCAD\bin\FreeCAD.exe",
    r"C:\Program Files (x86)\FreeCAD\bin\FreeCAD.exe",
    r"C:\Users\Chandra Shekar\AppData\Local\Programs\FreeCAD\bin\FreeCAD.exe",
]

CMD_CANDIDATES = [
    r"C:\Program Files\FreeCAD 1.1\bin\FreeCADCmd.exe",
    r"C:\Program Files\FreeCAD 1.0\bin\FreeCADCmd.exe",
    r"C:\Program Files\FreeCAD 0.21\bin\FreeCADCmd.exe",
    r"C:\Program Files\FreeCAD 0.20\bin\FreeCADCmd.exe",
    r"C:\Program Files\FreeCAD\bin\FreeCADCmd.exe",
    r"C:\Users\Chandra Shekar\AppData\Local\Programs\FreeCAD\bin\FreeCADCmd.exe",
]


def find_freecad_exe():
    """Find FreeCAD.exe on the system."""
    for p in CANDIDATE_PATHS:
        if os.path.exists(p):
            return p

    # Also try a wider search in Program Files
    for base in [r"C:\Program Files", r"C:\Program Files (x86)"]:
        if not os.path.isdir(base):
            continue
        for entry in os.listdir(base):
            if "freecad" in entry.lower():
                candidate = os.path.join(base, entry, "bin", "FreeCAD.exe")
                if os.path.exists(candidate):
                    return candidate
    return None


def find_freecadcmd():
    for p in CMD_CANDIDATES:
        if os.path.exists(p):
            return p
    if FREECAD_EXE:
        candidate = FREECAD_EXE.replace("FreeCAD.exe", "FreeCADCmd.exe")
        if os.path.exists(candidate):
            return candidate
    return None


def get_freecad_python(freecad_bin_dir):
    """Find the Python bundled with FreeCAD."""
    py = os.path.join(freecad_bin_dir, "python.exe")
    if os.path.exists(py):
        return py
    py = os.path.join(freecad_bin_dir, "python311.exe")
    if os.path.exists(py):
        return py
    # Try any python*.exe
    for f in os.listdir(freecad_bin_dir):
        if f.lower().startswith("python") and f.lower().endswith(".exe"):
            return os.path.join(freecad_bin_dir, f)
    return None


def run_freecad_python_check(freecad_python, freecad_bin_dir):
    """Run a quick FreeCAD module import check through bundled Python."""
    if not freecad_python:
        return None, "no bundled Python found"

    script = (
        "import sys, os; "
        f"sys.path.insert(0, r'{freecad_bin_dir}'); "
        "import FreeCAD; "
        "print('FreeCAD version:', FreeCAD.Version()); "
        "import TechDraw; "
        "print('TechDraw: OK')"
    )
    try:
        result = subprocess.run(
            [freecad_python, "-c", script],
            capture_output=True, text=True, timeout=30,
            env={**os.environ, "PATH": freecad_bin_dir + os.pathsep + os.environ.get("PATH", "")},
        )
        return result.returncode == 0, result.stdout + result.stderr
    except Exception as e:
        return False, str(e)


def run_freecadcmd_check(freecadcmd):
    """Run a version check using FreeCADCmd."""
    if not freecadcmd:
        return None, "FreeCADCmd not found"
    try:
        result = subprocess.run(
            [freecadcmd, "--version"],
            capture_output=True, text=True, timeout=20,
        )
        return result.returncode == 0, result.stdout + result.stderr
    except Exception as e:
        return None, str(e)


def main():
    global FREECAD_EXE
    print("=" * 60)
    print("SPRINT A0 CORRECTION -- FREECAD ENVIRONMENT VERIFICATION")
    print("=" * 60)

    # Find FreeCAD.exe
    FREECAD_EXE = find_freecad_exe()
    if FREECAD_EXE:
        freecad_bin_dir = os.path.dirname(FREECAD_EXE)
        print(f"\nFreeCAD.exe:    FOUND -> {FREECAD_EXE}")
        REPORT["freecad_exe"] = FREECAD_EXE
        REPORT["freecad_bin_dir"] = freecad_bin_dir
        REPORT["freecad_installed"] = True
    else:
        print("\nFreeCAD.exe:    NOT FOUND in any known location")
        print("  Searched:")
        for p in CANDIDATE_PATHS:
            print(f"    {p}")
        REPORT["freecad_exe"] = None
        REPORT["freecad_installed"] = False
        REPORT["freecad_bin_dir"] = None
        freecad_bin_dir = None

    # Find FreeCADCmd
    FREECAD_EXE_ref = FREECAD_EXE  # for closure
    freecadcmd = find_freecadcmd()
    if freecadcmd:
        print(f"FreeCADCmd:     FOUND -> {freecadcmd}")
        REPORT["freecadcmd"] = freecadcmd
    else:
        print("FreeCADCmd:     NOT FOUND")
        REPORT["freecadcmd"] = None

    # FreeCADCmd version check
    if freecadcmd:
        ok, out = run_freecadcmd_check(freecadcmd)
        print(f"FreeCADCmd run: {'OK' if ok else 'FAIL'}")
        if out.strip():
            print(f"  Output: {out.strip()[:200]}")
        REPORT["freecadcmd_version_check"] = {"ok": ok, "output": out.strip()}
    
    # Bundled Python check
    if freecad_bin_dir:
        freecad_python = get_freecad_python(freecad_bin_dir)
        REPORT["freecad_python"] = freecad_python
        if freecad_python:
            print(f"Bundled Python: FOUND -> {freecad_python}")
            ok, out = run_freecad_python_check(freecad_python, freecad_bin_dir)
            print(f"FreeCAD API:    {'OK' if ok else 'FAIL'}")
            if out.strip():
                for line in out.strip().splitlines()[:10]:
                    print(f"  {line}")
            REPORT["freecad_python_api"] = {"ok": ok, "output": out.strip()}
        else:
            print("Bundled Python: NOT FOUND")
            REPORT["freecad_python_api"] = {"ok": False, "output": "No bundled Python"}
    else:
        REPORT["freecad_python"] = None
        REPORT["freecad_python_api"] = {"ok": False, "output": "FreeCAD not installed"}

    # Summary
    installed = REPORT["freecad_installed"]
    has_cmd   = bool(REPORT.get("freecadcmd"))
    has_api   = REPORT.get("freecad_python_api", {}).get("ok", False)

    print("\n-- SUMMARY --")
    print(f"  FreeCAD installed:    {'PASS' if installed else 'FAIL'}")
    print(f"  FreeCADCmd:           {'PASS' if has_cmd else 'FAIL'}")
    print(f"  FreeCAD Python API:   {'PASS' if has_api else 'FAIL / NOT TESTED'}")

    REPORT["summary_pass"] = installed and has_cmd
    REPORT["timestamp"] = datetime.utcnow().isoformat() + "Z"

    # Save
    out_dir = os.path.join(os.path.dirname(__file__), "..", "reports")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "freecad_environment_report.json")
    with open(out_path, "w") as f:
        json.dump(REPORT, f, indent=2)
    print(f"\nReport -> {out_path}")
    return REPORT


FREECAD_EXE = None
if __name__ == "__main__":
    main()

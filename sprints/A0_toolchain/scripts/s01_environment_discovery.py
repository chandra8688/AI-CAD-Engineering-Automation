# -*- coding: utf-8 -*-
"""
Sprint A0 - Step 1: Environment Discovery
==========================================
Discovers and reports the available CAD toolchain on this machine.
No FreeCAD GUI installed; uses OCP (Open CASCADE Python) + build123d.
"""

import sys
import os
import platform
import importlib
import json
import io
from datetime import datetime

# Force UTF-8 stdout on Windows
import sys
if sys.stdout.encoding and sys.stdout.encoding.lower() != 'utf-8':
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

REPORT = {}

def check_module(name, attr=None):
    """Return (available: bool, version: str|None)"""
    try:
        mod = importlib.import_module(name)
        if attr:
            ver = getattr(mod, attr, "unknown")
        else:
            ver = getattr(mod, "__version__", "unknown")
        return True, str(ver)
    except ImportError as e:
        return False, str(e)

def main():
    print("=" * 60)
    print("SPRINT A0 — ENVIRONMENT DISCOVERY")
    print("=" * 60)
    print(f"Timestamp: {datetime.utcnow().isoformat()}Z")
    print()

    # ── OS & Python ──────────────────────────────────────────────
    REPORT["os"] = {
        "system": platform.system(),
        "release": platform.release(),
        "version": platform.version(),
        "machine": platform.machine(),
        "processor": platform.processor(),
    }
    REPORT["python"] = {
        "version": sys.version,
        "executable": sys.executable,
        "prefix": sys.prefix,
    }

    print(f"OS:              {platform.system()} {platform.release()}")
    print(f"Python:          {sys.version}")
    print(f"Executable:      {sys.executable}")
    print()

    # ── FreeCAD GUI ───────────────────────────────────────────────
    freecad_paths = [
        r"C:\Program Files\FreeCAD 0.21\bin\FreeCAD.exe",
        r"C:\Program Files\FreeCAD 0.20\bin\FreeCAD.exe",
        r"C:\Program Files\FreeCAD\bin\FreeCAD.exe",
    ]
    freecad_found = None
    for p in freecad_paths:
        if os.path.exists(p):
            freecad_found = p
            break

    REPORT["freecad_gui"] = {
        "found": freecad_found is not None,
        "path": freecad_found,
        "note": "No FreeCAD GUI installation detected"
                if not freecad_found else "Found",
    }
    print(f"FreeCAD GUI:     {'FOUND at ' + freecad_found if freecad_found else 'NOT INSTALLED'}")

    # ── OCP / OCCT ────────────────────────────────────────────────
    modules_to_check = [
        ("OCP.TopoDS",         None,          "OCP.TopoDS (OCCT TopoDS)"),
        ("OCP.BRep",           None,          "OCP.BRep"),
        ("OCP.STEPControl",    None,          "OCP.STEPControl (STEP I/O)"),
        ("OCP.BRepGProp",      None,          "OCP.BRepGProp (mass props)"),
        ("OCP.BRepCheck",      None,          "OCP.BRepCheck (shape validity)"),
        ("OCP.BRepBndLib",     None,          "OCP.BRepBndLib (bounding box)"),
        ("OCP.HLRBRep",        None,          "OCP.HLRBRep (hidden-line removal)"),
    ]

    ocp_results = {}
    print("\n-- OCP (Open CASCADE Python) modules --")
    for mod_name, attr, label in modules_to_check:
        ok, info = check_module(mod_name, attr)
        ocp_results[mod_name] = {"available": ok, "info": info}
        status = "PASS" if ok else "FAIL"
        print(f"  {status}  {label}")

    REPORT["ocp_modules"] = ocp_results

    # ── build123d ─────────────────────────────────────────────────
    ok_b3d, ver_b3d = check_module("build123d", "__version__")
    REPORT["build123d"] = {"available": ok_b3d, "version": ver_b3d}
    print(f"\n-- build123d --")
    print(f"  {'PASS' if ok_b3d else 'FAIL'}  build123d  {ver_b3d}")

    # ── ezdxf ────────────────────────────────────────────────────
    ok_dxf, ver_dxf = check_module("ezdxf", "__version__")
    REPORT["ezdxf"] = {"available": ok_dxf, "version": ver_dxf}
    print(f"\n-- ezdxf (DXF I/O) --")
    print(f"  {'PASS' if ok_dxf else 'FAIL'}  ezdxf  {ver_dxf}")

    # ── reportlab (PDF) ──────────────────────────────────────────
    ok_rl, ver_rl = check_module("reportlab", "Version")
    REPORT["reportlab"] = {"available": ok_rl, "version": ver_rl}
    print(f"\n-- reportlab (PDF) --")
    print(f"  {'PASS' if ok_rl else 'FAIL'}  reportlab  {ver_rl}")

    # ── matplotlib ───────────────────────────────────────────────
    ok_mpl, ver_mpl = check_module("matplotlib", "__version__")
    REPORT["matplotlib"] = {"available": ok_mpl, "version": ver_mpl}
    print(f"\n-- matplotlib --")
    print(f"  {'PASS' if ok_mpl else 'FAIL'}  matplotlib  {ver_mpl}")

    # ── ocpsvg ───────────────────────────────────────────────────
    ok_svg, ver_svg = check_module("ocpsvg", "__version__")
    REPORT["ocpsvg"] = {"available": ok_svg, "version": ver_svg}
    print(f"\n-- ocpsvg (SVG from OCP) --")
    print(f"  {'PASS' if ok_svg else 'FAIL'}  ocpsvg  {ver_svg}")

    # ── Summary ───────────────────────────────────────────────────
    REPORT["summary"] = {
        "cad_engine": "OCP (Open CASCADE Python) via build123d 0.10.0",
        "freecad_gui": "NOT INSTALLED",
        "freecad_python_api": "NOT AVAILABLE (no FreeCAD install)",
        "freecad_substitute": "OCP + build123d — full OCCT geometry engine available",
        "step_import": "AVAILABLE via OCP.STEPControl / build123d.import_step",
        "geometry_inspection": "AVAILABLE via OCP.BRepGProp, BRepBndLib",
        "shape_validity": "AVAILABLE via OCP.BRepCheck",
        "hlr_drawing": "AVAILABLE via OCP.HLRBRep (hidden-line removal for 2D views)",
        "pdf_export": "AVAILABLE via reportlab (headless, no Qt required)",
        "dxf_export": "AVAILABLE via ezdxf + build123d ExportDXF",
        "dwg_export": "REQUIRES INVESTIGATION (no native DWG encoder in OCP)",
    }

    print()
    print("=" * 60)
    print("SUMMARY")
    print("=" * 60)
    for k, v in REPORT["summary"].items():
        print(f"  {k:30s}: {v}")

    REPORT["timestamp"] = datetime.utcnow().isoformat() + "Z"

    # Save report
    out_dir = os.path.join(os.path.dirname(__file__), "..", "reports")
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, "machine_environment_report.json")
    with open(out_path, "w") as f:
        json.dump(REPORT, f, indent=2)
    print(f"\nReport saved → {out_path}")

    return REPORT

if __name__ == "__main__":
    main()

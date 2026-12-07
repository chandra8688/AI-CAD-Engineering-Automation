"""
Sprint A0 Correction — FreeCAD STEP Import + FCStd Save
=========================================================
Uses the ACTUAL FreeCAD Python API (not OCP standalone) to:
  1. Open FreeCAD document
  2. Import STEP file via FreeCAD's Part module
  3. Inspect the imported shape
  4. Save as .FCStd document

This is the REAL FreeCAD workflow — not the OCP headless path.

Run via FreeCAD's bundled Python:
    <FreeCAD_bin>\python.exe -X utf8 s08_freecad_step_import.py
or via FreeCADCmd:
    FreeCADCmd -c s08_freecad_step_import.py
"""

import os
import sys
import json
from datetime import datetime

# Determine FreeCAD bin dir from this script's environment or a known path
# The script should be run with FreeCAD's bundled Python which already has
# FreeCAD in its path. But we add common paths as fallback.
FREECAD_BIN_CANDIDATES = [
    r"C:\Program Files\FreeCAD 1.1\bin",
    r"C:\Program Files\FreeCAD 1.0\bin",
    r"C:\Program Files\FreeCAD 0.21\bin",
    r"C:\Program Files\FreeCAD 0.20\bin",
    r"C:\Program Files\FreeCAD\bin",
]

def setup_freecad_path():
    """Add FreeCAD bin to sys.path if not already importable."""
    try:
        import FreeCAD
        return True, os.path.dirname(FreeCAD.__file__)
    except ImportError:
        pass

    for d in FREECAD_BIN_CANDIDATES:
        if os.path.isdir(d):
            if d not in sys.path:
                sys.path.insert(0, d)
            try:
                import FreeCAD
                return True, d
            except ImportError:
                continue
    return False, None


def main():
    print("=" * 60)
    print("SPRINT A0 CORRECTION -- FREECAD STEP IMPORT")
    print("=" * 60)

    # ── Setup FreeCAD path ────────────────────────────────────────
    ok, freecad_dir = setup_freecad_path()
    if not ok:
        print("FAIL: Cannot import FreeCAD module")
        print("  Run this script with FreeCAD's bundled Python")
        print("  e.g.: \"C:\\Program Files\\FreeCAD 1.1\\bin\\python.exe\" s08_freecad_step_import.py")
        return {"status": "FAIL", "error": "FreeCAD module not importable"}

    import FreeCAD
    import Part

    ver = FreeCAD.Version()
    print(f"\nFreeCAD version: {'.'.join(str(v) for v in ver[:3])}")
    print(f"FreeCAD dir:     {freecad_dir}")

    # ── Paths ─────────────────────────────────────────────────────
    base         = os.path.dirname(os.path.abspath(__file__))
    examples_dir = os.path.join(base, "..", "examples")
    outputs_dir  = os.path.join(base, "..", "outputs")
    reports_dir  = os.path.join(base, "..", "reports")
    os.makedirs(outputs_dir, exist_ok=True)
    os.makedirs(reports_dir, exist_ok=True)

    step_path  = os.path.join(examples_dir, "RetroPad_DPad.step")
    fcstd_path = os.path.join(outputs_dir, "a0_freecad_step.FCStd")

    if not os.path.exists(step_path):
        step_path = os.path.join(examples_dir, "simple_cylinder.step")
    if not os.path.exists(step_path):
        print("FAIL: No STEP file found in examples/")
        return {"status": "FAIL", "error": "no STEP file"}

    print(f"\nSTEP file: {os.path.basename(step_path)} ({os.path.getsize(step_path):,} bytes)")

    # ── Create FreeCAD document ───────────────────────────────────
    print("\nCreating FreeCAD document...")
    doc = FreeCAD.newDocument("A0_Sprint")
    print(f"  Document: {doc.Name}")

    # ── Import STEP ───────────────────────────────────────────────
    print(f"Importing STEP: {step_path}")
    try:
        Part.insert(step_path, doc.Name)
        doc.recompute()
        print("  STEP import: OK")
    except Exception as e:
        print(f"  STEP import FAIL: {e}")
        return {"status": "FAIL", "error": str(e)}

    # ── Inspect imported objects ──────────────────────────────────
    objects = doc.Objects
    print(f"\nDocument objects ({len(objects)}):")
    shape_obj = None
    for obj in objects:
        print(f"  {obj.Name}: {obj.TypeId}")
        if hasattr(obj, "Shape") and not obj.Shape.isNull():
            shape_obj = obj

    if shape_obj is None:
        print("FAIL: No object with a valid Shape found")
        return {"status": "FAIL", "error": "no shape after import"}

    shape = shape_obj.Shape
    solids = shape.Solids
    print(f"\nShape inspection:")
    print(f"  Object name:   {shape_obj.Name}")
    print(f"  Object type:   {shape_obj.TypeId}")
    print(f"  Solids:        {len(solids)}")
    print(f"  Faces:         {len(shape.Faces)}")
    print(f"  Edges:         {len(shape.Edges)}")
    print(f"  Vertices:      {len(shape.Vertexes)}")
    print(f"  Volume:        {shape.Volume:.4f} mm3")
    print(f"  Area:          {shape.Area:.4f} mm2")
    bb = shape.BoundBox
    print(f"  BBox:          {bb.XLength:.3f} x {bb.YLength:.3f} x {bb.ZLength:.3f} mm")
    print(f"  Is valid:      {shape.isValid()}")

    # ── Save FCStd ────────────────────────────────────────────────
    print(f"\nSaving FCStd: {fcstd_path}")
    try:
        if os.path.exists(fcstd_path):
            os.remove(fcstd_path)  # overwriting makes FreeCAD leave a timestamped .FCBak backup
        doc.saveAs(fcstd_path)
        fcstd_size = os.path.getsize(fcstd_path)
        print(f"  Saved: {fcstd_size:,} bytes  PASS")
    except Exception as e:
        print(f"  Save FAIL: {e}")
        fcstd_size = 0

    # ── Save report ───────────────────────────────────────────────
    result = {
        "status": "PASS" if fcstd_size > 0 else "FAIL",
        "freecad_version": ".".join(str(v) for v in ver[:3]),
        "step_file": step_path,
        "step_size_bytes": os.path.getsize(step_path),
        "fcstd_path": fcstd_path,
        "fcstd_size_bytes": fcstd_size,
        "shape": {
            "object_name": shape_obj.Name,
            "object_type": shape_obj.TypeId,
            "n_solids": len(solids),
            "n_faces": len(shape.Faces),
            "n_edges": len(shape.Edges),
            "n_vertices": len(shape.Vertexes),
            "volume_mm3": shape.Volume,
            "area_mm2": shape.Area,
            "bbox_mm": {
                "x": bb.XLength, "y": bb.YLength, "z": bb.ZLength,
            },
            "is_valid": shape.isValid(),
        },
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }

    report_path = os.path.join(reports_dir, "freecad_step_import_report.json")
    with open(report_path, "w") as f:
        json.dump(result, f, indent=2)
    print(f"Report -> {report_path}")
    print(f"\nOVERALL: {result['status']}")
    return result


if __name__ == "__main__":
    main()

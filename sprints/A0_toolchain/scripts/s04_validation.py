"""
Sprint A0 — Step 5: Basic Geometry Validation
===============================================
Runs a deterministic validation suite on imported STEP models.
Checks:
  A. Object exists (shape not null)
  B. Shape is non-null
  C. At least one solid
  D. Volume > 0 (where solid expected)
  E. BRepCheck validity (OCCT internal validity)
  F. Bounding box dimensions > 0
  G. Face count > 0
  H. Edge count > 0

Outputs machine-readable JSON validation report.
"""

import os
import sys
import json
import logging
from datetime import datetime
from typing import Any

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger(__name__)

try:
    from OCP.STEPControl import STEPControl_Reader
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.TopAbs import TopAbs_SOLID, TopAbs_FACE, TopAbs_EDGE
    from OCP.TopExp import TopExp_Explorer
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.BRepBndLib import BRepBndLib
    from OCP.Bnd import Bnd_Box
    from OCP.BRepCheck import BRepCheck_Analyzer
    OCP_AVAILABLE = True
except ImportError as e:
    OCP_AVAILABLE = False
    log.error(f"OCP not available: {e}")


def count_topo(shape, topo_type) -> int:
    n = 0
    ex = TopExp_Explorer(shape, topo_type)
    while ex.More():
        n += 1
        ex.Next()
    return n


def run_validation(label: str, step_path: str) -> dict:
    """Run all validation checks on a STEP file."""
    checks = {}
    all_pass = True

    def check(key: str, description: str, passed: bool, detail: Any = None):
        nonlocal all_pass
        if not passed:
            all_pass = False
        checks[key] = {
            "description": description,
            "result": "PASS" if passed else "FAIL",
            "detail": detail,
        }
        status = "PASS" if passed else "FAIL"
        print(f"  [{status}] {key}: {description}"
              + (f" → {detail}" if detail is not None else ""))

    # ── A: File exists ────────────────────────────────────────────
    file_exists = os.path.exists(step_path)
    file_size   = os.path.getsize(step_path) if file_exists else 0
    check("A_file_exists",
          "STEP file exists on filesystem",
          file_exists, f"{file_size:,} bytes")

    if not file_exists:
        return {
            "label": label, "file": step_path,
            "overall": "FAIL",
            "checks": checks,
            "timestamp": datetime.utcnow().isoformat() + "Z",
        }

    # ── Import ────────────────────────────────────────────────────
    reader = STEPControl_Reader()
    status = reader.ReadFile(step_path)
    import_ok = (status == IFSelect_RetDone)
    check("B_step_readable",
          "STEP file is parseable by OCC reader",
          import_ok, f"status={status}")

    if not import_ok:
        return {
            "label": label, "file": step_path,
            "overall": "FAIL",
            "checks": checks,
            "timestamp": datetime.utcnow().isoformat() + "Z",
        }

    reader.TransferRoots()
    shape = reader.OneShape()

    # ── B: Shape non-null ─────────────────────────────────────────
    shape_valid = not shape.IsNull()
    check("C_shape_non_null",
          "Transferred shape is non-null",
          shape_valid)

    if not shape_valid:
        return {
            "label": label, "file": step_path,
            "overall": "FAIL",
            "checks": checks,
            "timestamp": datetime.utcnow().isoformat() + "Z",
        }

    # ── C: Solid count ────────────────────────────────────────────
    n_solids = count_topo(shape, TopAbs_SOLID)
    check("D_at_least_one_solid",
          "Shape contains ≥1 solid",
          n_solids > 0, f"{n_solids} solids")

    # ── D: Volume > 0 ─────────────────────────────────────────────
    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, props)
    volume = props.Mass()
    check("E_positive_volume",
          "Volume > 0 (solid body expected)",
          volume > 1e-6, f"{volume:.4f} mm³")

    # ── E: BRepCheck validity ─────────────────────────────────────
    analyzer = BRepCheck_Analyzer(shape)
    occt_valid = analyzer.IsValid()
    check("F_occt_shape_valid",
          "BRepCheck_Analyzer reports shape valid",
          bool(occt_valid),
          "IsValid()=" + str(bool(occt_valid)))

    # ── F: Bounding box positive ──────────────────────────────────
    bbox = Bnd_Box()
    BRepBndLib.Add_s(shape, bbox)
    xmin, ymin, zmin, xmax, ymax, zmax = bbox.Get()
    dx, dy, dz = xmax - xmin, ymax - ymin, zmax - zmin
    bbox_ok = (dx > 0 and dy > 0 and dz > 0)
    check("G_bbox_positive",
          "Bounding box dims > 0 in all axes",
          bbox_ok, f"{dx:.3f} × {dy:.3f} × {dz:.3f} mm")

    # ── G: Face count > 0 ─────────────────────────────────────────
    n_faces = count_topo(shape, TopAbs_FACE)
    check("H_face_count",
          "Shape has ≥1 face",
          n_faces > 0, f"{n_faces} faces")

    # ── H: Edge count > 0 ─────────────────────────────────────────
    n_edges = count_topo(shape, TopAbs_EDGE)
    check("I_edge_count",
          "Shape has ≥1 edge",
          n_edges > 0, f"{n_edges} edges")

    overall = "PASS" if all_pass else "FAIL"
    return {
        "label": label,
        "file": step_path,
        "overall": overall,
        "checks": checks,
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }


def main():
    print("=" * 60)
    print("SPRINT A0 — GEOMETRY VALIDATION")
    print("=" * 60)

    if not OCP_AVAILABLE:
        print("CRITICAL FAIL: OCP not available")
        sys.exit(1)

    base        = os.path.dirname(__file__)
    examples_dir = os.path.join(base, "..", "examples")
    reports_dir  = os.path.join(base, "..", "reports")
    os.makedirs(reports_dir, exist_ok=True)

    test_files = [
        ("RetroPad_DPad", os.path.join(examples_dir, "RetroPad_DPad.step")),
        ("simple_cylinder", os.path.join(examples_dir, "simple_cylinder.step")),
    ]

    all_results = {}
    overall_pass = 0
    overall_fail = 0

    for label, path in test_files:
        print(f"\n── Validating: {label} ──")
        result = run_validation(label, path)
        all_results[label] = result
        if result.get("status") == "SKIP" or not os.path.exists(path):
            print(f"  SKIP (file not found)")
            continue
        if result["overall"] == "PASS":
            overall_pass += 1
        else:
            overall_fail += 1
        print(f"  OVERALL: {result['overall']}")

    # Save validation report
    report_data = {
        "sprint": "A0",
        "title": "Geometry Validation Report",
        "summary": {
            "total": overall_pass + overall_fail,
            "pass": overall_pass,
            "fail": overall_fail,
        },
        "results": all_results,
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }

    out_path = os.path.join(reports_dir, "validation_report.json")
    with open(out_path, "w") as f:
        json.dump(report_data, f, indent=2)

    print(f"\n{'='*60}")
    print(f"VALIDATION SUMMARY: {overall_pass} PASS, {overall_fail} FAIL")
    print(f"Report saved → {out_path}")
    print(f"{'='*60}")

    return report_data


if __name__ == "__main__":
    main()

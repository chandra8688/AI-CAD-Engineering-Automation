"""
Sprint A0 — Steps 3+4: STEP Import & Geometry Inspection
=========================================================
Uses OCP (Open CASCADE Python) to:
  1. Import a STEP file
  2. Inspect topology (solids, shells, faces, edges, vertices)
  3. Compute mass properties (volume, surface area, bounding box, CoM)
  4. Check shape validity via BRepCheck
  5. Save results to JSON

This replaces FreeCAD's Python API with the equivalent OCCT-Python stack.
The OCP API is the same underlying C++ engine FreeCAD uses internally.
"""

import os
import sys
import json
import logging
from datetime import datetime
from typing import Optional

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# OCP imports
# ─────────────────────────────────────────────────────────────────────────────
try:
    from OCP.STEPControl import STEPControl_Reader
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.TopoDS import TopoDS_Shape, TopoDS_Compound
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import (
        TopAbs_SOLID, TopAbs_SHELL, TopAbs_FACE,
        TopAbs_EDGE, TopAbs_VERTEX,
    )
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.BRepBndLib import BRepBndLib
    from OCP.Bnd import Bnd_Box
    from OCP.BRepCheck import BRepCheck_Analyzer
    from OCP.BRep import BRep_Builder
    from OCP.gp import gp_Pnt
    OCP_AVAILABLE = True
except ImportError as e:
    OCP_AVAILABLE = False
    log.error(f"OCP not available: {e}")


def count_shapes(shape: TopoDS_Shape, shape_type) -> int:
    """Count topology elements of a given type."""
    count = 0
    explorer = TopExp_Explorer(shape, shape_type)
    while explorer.More():
        count += 1
        explorer.Next()
    return count


def import_step(step_path: str) -> Optional[TopoDS_Shape]:
    """Import STEP file and return OCC TopoDS_Shape."""
    reader = STEPControl_Reader()
    status = reader.ReadFile(step_path)

    if status != IFSelect_RetDone:
        log.error(f"STEP read failed, status={status}")
        return None

    n_roots = reader.NbRootsForTransfer()
    log.info(f"  STEP roots for transfer: {n_roots}")

    ok = reader.TransferRoots()
    if not ok:
        log.error("TransferRoots() failed")
        return None

    shape = reader.OneShape()
    if shape.IsNull():
        log.error("Transferred shape is null")
        return None

    log.info(f"  Shape type: {shape.ShapeType()}")
    return shape


def inspect_geometry(shape: TopoDS_Shape) -> dict:
    """Compute full geometry statistics for the shape."""
    result = {}

    # ── Topology counts ──
    result["n_solids"]   = count_shapes(shape, TopAbs_SOLID)
    result["n_shells"]   = count_shapes(shape, TopAbs_SHELL)
    result["n_faces"]    = count_shapes(shape, TopAbs_FACE)
    result["n_edges"]    = count_shapes(shape, TopAbs_EDGE)
    result["n_vertices"] = count_shapes(shape, TopAbs_VERTEX)
    result["shape_type"] = str(shape.ShapeType())

    log.info(f"  Solids:   {result['n_solids']}")
    log.info(f"  Shells:   {result['n_shells']}")
    log.info(f"  Faces:    {result['n_faces']}")
    log.info(f"  Edges:    {result['n_edges']}")
    log.info(f"  Vertices: {result['n_vertices']}")

    # ── Volume ──────────────────────────────────────────────────
    vol_props = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, vol_props)
    volume = vol_props.Mass()
    result["volume_mm3"] = volume
    log.info(f"  Volume:   {volume:.4f} mm³")

    # ── Surface area ────────────────────────────────────────────
    surf_props = GProp_GProps()
    BRepGProp.SurfaceProperties_s(shape, surf_props)
    surf_area = surf_props.Mass()
    result["surface_area_mm2"] = surf_area
    log.info(f"  SurfArea: {surf_area:.4f} mm²")

    # ── Center of mass ──────────────────────────────────────────
    com = vol_props.CentreOfMass()
    result["center_of_mass_mm"] = {
        "x": com.X(), "y": com.Y(), "z": com.Z()
    }
    log.info(f"  CoM:      ({com.X():.3f}, {com.Y():.3f}, {com.Z():.3f}) mm")

    # ── Bounding box ────────────────────────────────────────────
    bbox = Bnd_Box()
    BRepBndLib.Add_s(shape, bbox)
    xmin, ymin, zmin, xmax, ymax, zmax = bbox.Get()
    dx = xmax - xmin
    dy = ymax - ymin
    dz = zmax - zmin
    result["bounding_box_mm"] = {
        "xmin": xmin, "ymin": ymin, "zmin": zmin,
        "xmax": xmax, "ymax": ymax, "zmax": zmax,
        "dx": dx, "dy": dy, "dz": dz,
    }
    log.info(f"  BBox:     {dx:.3f} × {dy:.3f} × {dz:.3f} mm")

    # ── Shape validity (BRepCheck) ──────────────────────────────
    analyzer = BRepCheck_Analyzer(shape)
    is_valid = analyzer.IsValid()
    result["occt_shape_valid"] = bool(is_valid)
    log.info(f"  Valid:    {is_valid}")

    return result


def main():
    print("=" * 60)
    print("SPRINT A0 — STEP IMPORT & GEOMETRY INSPECTION")
    print("=" * 60)

    if not OCP_AVAILABLE:
        print("CRITICAL FAIL: OCP not available")
        sys.exit(1)

    base = os.path.dirname(__file__)
    examples_dir  = os.path.join(base, "..", "examples")
    outputs_dir   = os.path.join(base, "..", "outputs")
    reports_dir   = os.path.join(base, "..", "reports")
    os.makedirs(outputs_dir, exist_ok=True)
    os.makedirs(reports_dir, exist_ok=True)

    # Test both STEP files
    step_files = [
        ("RetroPad_DPad.step",  os.path.join(examples_dir, "RetroPad_DPad.step")),
        ("simple_cylinder.step", os.path.join(examples_dir, "simple_cylinder.step")),
    ]

    all_results = {}

    for label, step_path in step_files:
        print(f"\n{'─'*50}")
        print(f"Processing: {label}")
        print(f"{'─'*50}")

        if not os.path.exists(step_path):
            print(f"  SKIP — file not found: {step_path}")
            all_results[label] = {"status": "SKIP", "reason": "file not found"}
            continue

        file_size = os.path.getsize(step_path)
        log.info(f"  File size: {file_size:,} bytes")

        # Import
        log.info("  Importing STEP...")
        shape = import_step(step_path)

        if shape is None:
            all_results[label] = {"status": "FAIL", "reason": "import failed"}
            print(f"  RESULT: FAIL (import)")
            continue

        # Inspect
        log.info("  Inspecting geometry...")
        geom = inspect_geometry(shape)

        result = {
            "status": "PASS",
            "file": step_path,
            "file_size_bytes": file_size,
            "geometry": geom,
            "timestamp": datetime.utcnow().isoformat() + "Z",
        }
        all_results[label] = result

        print(f"\n  ── Results for {label} ──")
        print(f"  Solids:     {geom['n_solids']}")
        print(f"  Faces:      {geom['n_faces']}")
        print(f"  Edges:      {geom['n_edges']}")
        print(f"  Vertices:   {geom['n_vertices']}")
        print(f"  Volume:     {geom['volume_mm3']:.4f} mm³")
        print(f"  SurfArea:   {geom['surface_area_mm2']:.4f} mm²")
        bb = geom['bounding_box_mm']
        print(f"  BBox:       {bb['dx']:.3f} × {bb['dy']:.3f} × {bb['dz']:.3f} mm")
        print(f"  OCC Valid:  {geom['occt_shape_valid']}")
        print(f"  RESULT:     {result['status']}")

    # Save combined geometry report
    report_path = os.path.join(reports_dir, "geometry_inspection.json")
    with open(report_path, "w") as f:
        json.dump(all_results, f, indent=2)
    print(f"\nGeometry report saved → {report_path}")

    return all_results


if __name__ == "__main__":
    main()

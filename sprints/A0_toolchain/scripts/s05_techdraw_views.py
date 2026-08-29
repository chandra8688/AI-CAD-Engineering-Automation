"""
Sprint A0 — Step 6: Technical Drawing Generation
==================================================
Creates engineering drawing views using OCP's Hidden Line Removal (HLR)
algorithm — the same OCCT engine FreeCAD's TechDraw module uses internally.

This is the OCP-native equivalent of FreeCAD's TechDraw:
  FreeCAD TechDraw → uses OCCT HLRBRep internally
  This script     → uses OCCT HLRBRep directly

Generates:
  - Front view (XY projection)
  - Top view (XZ projection)
  - Right/Side view (YZ projection)
  - Isometric view (approximate)

Outputs:
  - SVG drawing with all views
  - JSON metadata about views produced
"""

import os
import sys
import json
import math
import logging
from datetime import datetime
from typing import Optional

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger(__name__)

try:
    from OCP.STEPControl import STEPControl_Reader
    from OCP.IFSelect import IFSelect_RetDone
    from OCP.HLRBRep import HLRBRep_Algo, HLRBRep_HLRToShape
    from OCP.HLRAlgo import HLRAlgo_Projector
    from OCP.gp import gp_Ax2, gp_Pnt, gp_Dir, gp_XYZ
    from OCP.BRepGProp import BRepGProp
    from OCP.GProp import GProp_GProps
    from OCP.BRepBndLib import BRepBndLib
    from OCP.Bnd import Bnd_Box
    from OCP.TopExp import TopExp_Explorer
    from OCP.TopAbs import TopAbs_EDGE
    from OCP.BRep import BRep_Tool
    from OCP.TopoDS import TopoDS_Edge
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    from OCP.GeomAbs import GeomAbs_Line, GeomAbs_Circle, GeomAbs_BSplineCurve, GeomAbs_Ellipse
    from OCP.GCPnts import GCPnts_UniformAbscissa
    from OCP.TopoDS import TopoDS
    HLR_AVAILABLE = True
except ImportError as e:
    HLR_AVAILABLE = False
    log.warning(f"HLR not fully available: {e}")


VIEWS = {
    "front":      (gp_Dir(0, -1, 0), gp_Dir(0, 0, 1)),   # look -Y, up +Z
    "top":        (gp_Dir(0, 0, -1), gp_Dir(0, 1, 0)),   # look -Z, up +Y
    "right":      (gp_Dir(1, 0, 0),  gp_Dir(0, 0, 1)),   # look +X, up +Z
    "isometric":  (gp_Dir(-1/1.732, -1/1.732, 1/1.732), gp_Dir(0, 0, 1)), # normalized iso
}


def load_step(step_path: str):
    """Load a STEP file and return the OCC shape."""
    reader = STEPControl_Reader()
    status = reader.ReadFile(step_path)
    if status != IFSelect_RetDone:
        raise RuntimeError(f"STEP read failed status={status}")
    reader.TransferRoots()
    shape = reader.OneShape()
    if shape.IsNull():
        raise RuntimeError("Shape is null after transfer")
    return shape


def get_bounding_box(shape):
    bbox = Bnd_Box()
    BRepBndLib.Add_s(shape, bbox)
    return bbox.Get()  # xmin, ymin, zmin, xmax, ymax, zmax


def edges_to_polylines(edge_compound, tolerance: float = 0.1):
    """
    Convert an OCC edge compound to a list of 2D polylines.
    Each polyline is a list of (x, y) tuples.
    Returns [] if compound is null/empty.
    """
    polylines = []
    if edge_compound is None or edge_compound.IsNull():
        return polylines

    explorer = TopExp_Explorer(edge_compound, TopAbs_EDGE)
    while explorer.More():
        edge = TopoDS.Edge_s(explorer.Current())
        adaptor = BRepAdaptor_Curve(edge)
        curve_type = adaptor.GetType()
        first = adaptor.FirstParameter()
        last  = adaptor.LastParameter()

        pts = []
        if curve_type == GeomAbs_Line:
            p1 = adaptor.Value(first)
            p2 = adaptor.Value(last)
            pts = [(p1.X(), p1.Y()), (p2.X(), p2.Y())]
        else:
            # Discretise curve uniformly
            discretiser = GCPnts_UniformAbscissa()
            n_pts = max(5, int(abs(last - first) / tolerance) + 2)
            discretiser.Initialize(adaptor, n_pts, first, last)
            if discretiser.IsDone():
                for i in range(1, discretiser.NbPoints() + 1):
                    param = discretiser.Parameter(i)
                    p = adaptor.Value(param)
                    pts.append((p.X(), p.Y()))
            else:
                # Fallback: sample 10 points
                n = 10
                for i in range(n + 1):
                    param = first + (last - first) * i / n
                    p = adaptor.Value(param)
                    pts.append((p.X(), p.Y()))

        if len(pts) >= 2:
            polylines.append(pts)
        explorer.Next()

    return polylines


def run_hlr(shape, view_dir: gp_Dir, up_dir: gp_Dir):
    """Run Hidden Line Removal for one projection direction."""
    try:
        # Build projector
        eye = gp_Pnt(view_dir.X() * 1000, view_dir.Y() * 1000, view_dir.Z() * 1000)
        ax = gp_Ax2(gp_Pnt(0, 0, 0), view_dir, up_dir)
        projector = HLRAlgo_Projector(ax)

        algo = HLRBRep_Algo()
        algo.Add(shape)
        algo.Projector(projector)
        algo.Update()
        algo.Hide()

        extractor = HLRBRep_HLRToShape(algo)

        visible_edges   = extractor.VCompound()
        hidden_edges    = extractor.HCompound()
        sharp_edges     = extractor.Rg1LineVCompound()

        return {
            "visible":  visible_edges,
            "hidden":   hidden_edges,
            "sharp":    sharp_edges,
        }
    except Exception as e:
        log.error(f"HLR failed: {e}")
        return None


def build_svg(views_data: dict, bbox_3d: tuple, output_path: str):
    """
    Build an SVG engineering drawing with multiple views laid out
    in a standard first-angle projection arrangement.
    """
    # SVG canvas
    PAGE_W, PAGE_H = 1122, 794  # A3 landscape in px (96 dpi)
    VIEW_W, VIEW_H = 250, 220   # each view box
    MARGIN = 60
    GAP = 30

    # Layout: front (col 0, row 1), top (col 0, row 0),
    #         right (col 1, row 1), iso (col 2, row 1)
    layout = {
        "front":     (MARGIN,           MARGIN + VIEW_H + GAP),
        "top":       (MARGIN,           MARGIN),
        "right":     (MARGIN + VIEW_W + GAP, MARGIN + VIEW_H + GAP),
        "isometric": (MARGIN + 2*(VIEW_W + GAP), MARGIN),
    }

    view_label = {
        "front":     "FRONT VIEW",
        "top":       "TOP VIEW",
        "right":     "RIGHT VIEW",
        "isometric": "ISOMETRIC VIEW (approx.)",
    }

    svg_lines = [
        f'<?xml version="1.0" encoding="utf-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg"',
        f'     width="{PAGE_W}" height="{PAGE_H}"',
        f'     viewBox="0 0 {PAGE_W} {PAGE_H}">',
        # Background
        f'  <rect width="{PAGE_W}" height="{PAGE_H}" fill="white" stroke="black" stroke-width="2"/>',
        # Title block
        f'  <text x="{PAGE_W//2}" y="30" font-size="14" font-weight="bold" '
        f'text-anchor="middle" font-family="Arial">',
        f'    SPRINT A0 — ENGINEERING DRAWING PROOF</text>',
        f'  <text x="{PAGE_W//2}" y="48" font-size="10" text-anchor="middle" font-family="Arial">',
        f'    OCP/OCCT Hidden-Line-Removal Drawing Views</text>',
    ]

    all_view_results = {}

    for view_name, (vx, vy) in layout.items():
        if view_name not in views_data:
            all_view_results[view_name] = {"status": "SKIP", "polylines": 0}
            continue

        vdata = views_data[view_name]
        visible_plines = vdata.get("visible_polylines", [])
        hidden_plines  = vdata.get("hidden_polylines", [])
        n_visible = len(visible_plines)
        n_hidden  = len(hidden_plines)
        all_view_results[view_name] = {
            "status": "PASS" if (n_visible > 0 or n_hidden > 0) else "EMPTY",
            "n_visible_polylines": n_visible,
            "n_hidden_polylines":  n_hidden,
        }

        # View border
        svg_lines.append(
            f'  <rect x="{vx}" y="{vy}" width="{VIEW_W}" height="{VIEW_H}" '
            f'fill="#f8f8f8" stroke="#333" stroke-width="1"/>'
        )
        # Label
        svg_lines.append(
            f'  <text x="{vx + VIEW_W//2}" y="{vy + VIEW_H + 16}" '
            f'font-size="9" text-anchor="middle" font-family="Arial" fill="#444">'
            f'{view_label.get(view_name, view_name.upper())}</text>'
        )

        if not visible_plines and not hidden_plines:
            svg_lines.append(
                f'  <text x="{vx + VIEW_W//2}" y="{vy + VIEW_H//2}" '
                f'font-size="8" text-anchor="middle" fill="#aaa">(no geometry)</text>'
            )
            continue

        # Compute bounds of 2D projected points
        all_pts = [p for pl in visible_plines + hidden_plines for p in pl]
        if not all_pts:
            continue
        xs = [p[0] for p in all_pts]
        ys = [p[1] for p in all_pts]
        px_min, px_max = min(xs), max(xs)
        py_min, py_max = min(ys), max(ys)
        pw = px_max - px_min or 1
        ph = py_max - py_min or 1

        pad = 20
        scale_x = (VIEW_W - 2 * pad) / pw
        scale_y = (VIEW_H - 2 * pad) / ph
        scale   = min(scale_x, scale_y) * 0.9

        def to_svg(px, py):
            sx = vx + pad + (px - px_min) * scale
            sy = vy + pad + (VIEW_H - 2 * pad) - (py - py_min) * scale
            return sx, sy

        # Draw visible edges (solid black)
        for poly in visible_plines:
            if len(poly) < 2:
                continue
            pts_str = " ".join(f"{to_svg(p[0], p[1])[0]:.1f},{to_svg(p[0], p[1])[1]:.1f}" for p in poly)
            svg_lines.append(
                f'  <polyline points="{pts_str}" '
                f'fill="none" stroke="black" stroke-width="0.8"/>'
            )

        # Draw hidden edges (dashed gray)
        for poly in hidden_plines:
            if len(poly) < 2:
                continue
            pts_str = " ".join(f"{to_svg(p[0], p[1])[0]:.1f},{to_svg(p[0], p[1])[1]:.1f}" for p in poly)
            svg_lines.append(
                f'  <polyline points="{pts_str}" '
                f'fill="none" stroke="#888" stroke-width="0.5" stroke-dasharray="4,3"/>'
            )

    # Close SVG
    svg_lines.append("</svg>")
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(svg_lines))

    log.info(f"SVG saved → {output_path}")
    return all_view_results


def main():
    print("=" * 60)
    print("SPRINT A0 — TECHNICAL DRAWING GENERATION (OCP/HLR)")
    print("=" * 60)

    if not HLR_AVAILABLE:
        print("FAIL: OCP HLR modules not available")
        sys.exit(1)

    base         = os.path.dirname(__file__)
    examples_dir = os.path.join(base, "..", "examples")
    outputs_dir  = os.path.join(base, "..", "outputs")
    reports_dir  = os.path.join(base, "..", "reports")
    os.makedirs(outputs_dir, exist_ok=True)
    os.makedirs(reports_dir, exist_ok=True)

    # Use the primary test STEP
    step_path = os.path.join(examples_dir, "RetroPad_DPad.step")
    if not os.path.exists(step_path):
        step_path = os.path.join(examples_dir, "simple_cylinder.step")
    if not os.path.exists(step_path):
        print("FAIL: No STEP file available")
        sys.exit(1)

    step_label = os.path.basename(step_path)
    print(f"\nLoading: {step_label}")
    shape = load_step(step_path)

    bbox_3d = get_bounding_box(shape)
    xmin, ymin, zmin, xmax, ymax, zmax = bbox_3d
    print(f"  BBox: {xmax-xmin:.1f} × {ymax-ymin:.1f} × {zmax-zmin:.1f} mm")

    # ── Run HLR for each view ──────────────────────────────────────
    views_data = {}
    print("\n── Running HLR projections ──")

    for view_name, (vdir, udir) in VIEWS.items():
        print(f"  Processing {view_name} view...", end=" ", flush=True)
        hlr_result = run_hlr(shape, vdir, udir)
        if hlr_result is None:
            print("FAIL")
            views_data[view_name] = {
                "status": "FAIL",
                "visible_polylines": [],
                "hidden_polylines": [],
            }
            continue

        visible_pl = edges_to_polylines(hlr_result["visible"])
        hidden_pl  = edges_to_polylines(hlr_result["hidden"])

        views_data[view_name] = {
            "status": "PASS",
            "visible_polylines": visible_pl,
            "hidden_polylines":  hidden_pl,
        }
        print(f"PASS  ({len(visible_pl)} visible, {len(hidden_pl)} hidden polylines)")

    # ── Save SVG drawing ──────────────────────────────────────────
    svg_path = os.path.join(outputs_dir, "a0_drawing_views.svg")
    print(f"\n── Building SVG drawing ──")
    view_results = build_svg(views_data, bbox_3d, svg_path)

    # ── Save metadata ─────────────────────────────────────────────
    drawing_report = {
        "sprint": "A0",
        "title": "TechDraw-equivalent: OCP HLR Drawing Views",
        "step_file": step_path,
        "method": "OCP.HLRBRep_Algo + HLRBRep_HLRToShape (same as FreeCAD TechDraw internals)",
        "views": view_results,
        "svg_output": svg_path,
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }

    report_path = os.path.join(reports_dir, "drawing_report.json")
    with open(report_path, "w") as f:
        json.dump(drawing_report, f, indent=2)

    print(f"\n── RESULTS ──")
    for vname, vres in view_results.items():
        print(f"  {vname:15s}: {vres.get('status', 'N/A')} "
              + (f"  ({vres.get('n_visible_polylines', 0)} vis, "
                 f"{vres.get('n_hidden_polylines', 0)} hid)"
                 if vres.get("status") != "SKIP" else ""))

    svg_size = os.path.getsize(svg_path) if os.path.exists(svg_path) else 0
    print(f"\nSVG drawing: {svg_path}  ({svg_size:,} bytes)")
    print(f"Report:      {report_path}")

    pass_count = sum(1 for v in view_results.values() if v.get("status") == "PASS")
    print(f"\nVIEWS GENERATED: {pass_count}/{len(VIEWS)}")

    return drawing_report


if __name__ == "__main__":
    main()

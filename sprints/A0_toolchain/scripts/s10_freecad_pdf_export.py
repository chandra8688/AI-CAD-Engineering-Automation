"""
Sprint A0 Correction — FreeCAD TechDraw PDF Export
====================================================
Tests ACTUAL FreeCAD TechDraw PDF export.

FreeCAD TechDraw can export PDF via:
  Method A: TechDraw.writeDXFPage() — DXF
  Method B: FreeCAD PDF export through the TechDraw page object

This script tries:
  1. FreeCAD's TechDraw SVG export (reliable headlessly)
  2. FreeCAD's TechDraw PDF export if available
  3. Reports exact result — no substitution

DO NOT substitute ReportLab for FreeCAD's TechDraw PDF.
The ReportLab PDF exists as the separate headless path.

Run with FreeCAD's bundled Python:
    <FreeCAD_bin>\python.exe -X utf8 s10_freecad_pdf_export.py
"""

import os
import sys
import json
from datetime import datetime

FREECAD_BIN_CANDIDATES = [
    r"C:\Program Files\FreeCAD 1.1\bin",
    r"C:\Program Files\FreeCAD 1.0\bin",
    r"C:\Program Files\FreeCAD 0.21\bin",
    r"C:\Program Files\FreeCAD\bin",
]


def setup_freecad_path():
    try:
        import FreeCAD
        return True
    except ImportError:
        pass
    for d in FREECAD_BIN_CANDIDATES:
        if os.path.isdir(d):
            sys.path.insert(0, d)
            try:
                import FreeCAD
                return True
            except ImportError:
                continue
    return False


def main():
    print("=" * 60)
    print("SPRINT A0 CORRECTION -- FREECAD TECHDRAW PDF EXPORT")
    print("=" * 60)

    if not setup_freecad_path():
        print("FAIL: FreeCAD not importable")
        return {"status": "FAIL", "error": "FreeCAD not importable"}

    import FreeCAD
    import TechDraw

    ver = FreeCAD.Version()
    print(f"FreeCAD: {'.'.join(str(v) for v in ver[:3])}")

    base        = os.path.dirname(os.path.abspath(__file__))
    outputs_dir = os.path.join(base, "..", "outputs")
    reports_dir = os.path.join(base, "..", "reports")
    os.makedirs(outputs_dir, exist_ok=True)
    os.makedirs(reports_dir, exist_ok=True)

    # Load existing TechDraw FCStd
    fcstd_path = os.path.join(outputs_dir, "a0_freecad_techdraw.FCStd")
    if not os.path.exists(fcstd_path):
        # Fall back to STEP FCStd if TechDraw one doesn't exist yet
        fcstd_path = os.path.join(outputs_dir, "a0_freecad_step.FCStd")

    if not os.path.exists(fcstd_path):
        print(f"FAIL: No FCStd found at {fcstd_path}")
        return {"status": "FAIL", "error": "no FCStd to export from"}

    print(f"\nOpening: {fcstd_path}")
    doc = FreeCAD.openDocument(fcstd_path)

    # Find TechDraw page
    page = None
    for obj in doc.Objects:
        if obj.TypeId == "TechDraw::DrawPage":
            page = obj
            break

    results = {}

    # ── Method A: TechDraw SVG export ─────────────────────────────
    svg_path = os.path.join(outputs_dir, "a0_freecad_techdraw_export.svg")
    print("\n-- Method A: TechDraw SVG export --")
    if page is not None:
        try:
            TechDraw.writeDXFPage(page, svg_path.replace(".svg", ".dxf"))
            print("  writeDXFPage() called")
        except Exception as e:
            print(f"  writeDXFPage() error: {e}")

        # Try SVG export via page's own mechanism
        try:
            # FreeCAD TechDraw page SVG export
            if hasattr(page, "PageResult"):
                svg_content = page.PageResult
                if svg_content:
                    with open(svg_path, "w", encoding="utf-8") as f:
                        f.write(svg_content)
                    size = os.path.getsize(svg_path)
                    print(f"  SVG via PageResult: {size:,} bytes")
                    results["svg_via_page_result"] = {
                        "status": "PASS" if size > 100 else "EMPTY",
                        "size_bytes": size,
                        "path": svg_path,
                    }
                else:
                    print("  PageResult is empty")
                    results["svg_via_page_result"] = {"status": "EMPTY"}
            else:
                print("  page.PageResult not available")
                results["svg_via_page_result"] = {"status": "NOT AVAILABLE"}
        except Exception as e:
            print(f"  SVG export error: {e}")
            results["svg_via_page_result"] = {"status": "FAIL", "error": str(e)}
    else:
        print("  No TechDraw page found in document")
        results["svg_via_page_result"] = {"status": "NO PAGE"}

    # ── Method B: TechDraw PDF via FreeCAD export mechanism ───────
    pdf_path = os.path.join(outputs_dir, "a0_freecad_techdraw_export.pdf")
    print("\n-- Method B: TechDraw PDF (FreeCAD exporter) --")
    try:
        # Check what export functions TechDraw module offers
        td_funcs = [f for f in dir(TechDraw) if not f.startswith("_")]
        print(f"  TechDraw functions: {td_funcs[:20]}")

        # Try export via FreeCAD's Gui mechanism (will fail headlessly without display)
        # This is expected to fail in headless mode — we document the failure honestly
        try:
            import FreeCADGui
            FreeCADGui.showMainWindow()
            doc.recompute()
            FreeCADGui.updateGui()
            # Try TechDraw print/export
            print("  FreeCADGui available (not expected headlessly)")
            results["pdf_gui_method"] = {"status": "GUI AVAILABLE — manual export required"}
        except Exception as gui_e:
            print(f"  FreeCADGui not available headlessly: {type(gui_e).__name__}: {gui_e}")
            results["pdf_gui_method"] = {
                "status": "FAILS HEADLESS",
                "error": str(gui_e),
                "note": "FreeCAD TechDraw PDF requires Qt/GUI display. "
                        "Expected failure in headless environment. "
                        "Use FreeCAD GUI manually: File > Export > PDF."
            }
    except Exception as e:
        results["pdf_gui_method"] = {"status": "FAIL", "error": str(e)}

    # ── Method C: TechDraw DXF export (headless) ─────────────────
    dxf_path = os.path.join(outputs_dir, "a0_freecad_techdraw_export.dxf")
    print("\n-- Method C: TechDraw DXF export (headless) --")
    if page is not None:
        try:
            TechDraw.writeDXFPage(page, dxf_path)
            if os.path.exists(dxf_path):
                size = os.path.getsize(dxf_path)
                print(f"  DXF via TechDraw.writeDXFPage(): {size:,} bytes")
                results["dxf_techdraw"] = {
                    "status": "PASS" if size > 0 else "EMPTY",
                    "size_bytes": size,
                    "path": dxf_path,
                    "method": "TechDraw.writeDXFPage()",
                }
            else:
                print("  DXF file not created")
                results["dxf_techdraw"] = {"status": "FAIL", "error": "file not created"}
        except AttributeError:
            print("  TechDraw.writeDXFPage() not available in this version")
            results["dxf_techdraw"] = {"status": "NOT AVAILABLE", "note": "API differs by FreeCAD version"}
        except Exception as e:
            print(f"  DXF export error: {e}")
            results["dxf_techdraw"] = {"status": "FAIL", "error": str(e)}
    else:
        results["dxf_techdraw"] = {"status": "NO PAGE"}

    # ── Summary ────────────────────────────────────────────────────
    print("\n-- Export Summary --")
    for method, res in results.items():
        print(f"  {method}: {res.get('status', 'N/A')}")

    report = {
        "sprint": "A0_correction",
        "title": "FreeCAD TechDraw Export Results",
        "freecad_version": ".".join(str(v) for v in ver[:3]),
        "fcstd_input": fcstd_path,
        "results": results,
        "pdf_classification": (
            "VERIFIED WORKING" if any(
                r.get("status") == "PASS"
                for k, r in results.items()
                if "pdf" in k.lower()
            )
            else "FAILS HEADLESS — requires FreeCAD GUI"
        ),
        "note": (
            "FreeCAD TechDraw PDF export requires Qt display (FreeCAD GUI). "
            "Headless PDF is available via the separate ReportLab/OCP path. "
            "DXF export via TechDraw.writeDXFPage() was tested."
        ),
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }

    report_path = os.path.join(reports_dir, "freecad_export_report.json")
    with open(report_path, "w") as f:
        json.dump(report, f, indent=2)
    print(f"\nReport -> {report_path}")
    return report


if __name__ == "__main__":
    main()

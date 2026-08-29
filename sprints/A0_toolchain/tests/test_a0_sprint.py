"""
Sprint A0 — Automated Test Suite
==================================
Lightweight pytest tests covering all A0 success criteria.

Tests are organized by dependency:
  1. Environment / API availability
  2. STEP model creation (simple_cylinder)
  3. STEP import (RetroPad_DPad.step + cylinder)
  4. Geometry inspection
  5. Shape validity
  6. HLR drawing views
  7. PDF export
  8. DXF export
  9. DWG investigation
  10. Artifact inspection

Test classes:
  TestEnvironment
  TestSTEPCreation
  TestSTEPImport
  TestGeometryInspection
  TestValidation
  TestDrawingViews
  TestPDFExport
  TestDXFExport
  TestDWGInvestigation
  TestArtifacts
"""

import os
import sys
import json
import math
import pytest
import logging

log = logging.getLogger(__name__)

# ─── Paths ────────────────────────────────────────────────────────────────
BASE_DIR     = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
EXAMPLES_DIR = os.path.join(BASE_DIR, "examples")
OUTPUTS_DIR  = os.path.join(BASE_DIR, "outputs")
REPORTS_DIR  = os.path.join(BASE_DIR, "reports")
SCRIPTS_DIR  = os.path.join(BASE_DIR, "scripts")

RETRO_STEP   = os.path.join(EXAMPLES_DIR, "RetroPad_DPad.step")
CYL_STEP     = os.path.join(EXAMPLES_DIR, "simple_cylinder.step")

# Ensure output dirs exist for test artifacts
os.makedirs(OUTPUTS_DIR, exist_ok=True)
os.makedirs(REPORTS_DIR, exist_ok=True)


# ═══════════════════════════════════════════════════════════════════════════
# 1. ENVIRONMENT
# ═══════════════════════════════════════════════════════════════════════════

class TestEnvironment:
    def test_python_version(self):
        """Python 3.10+ required."""
        assert sys.version_info >= (3, 10), f"Python too old: {sys.version}"

    def test_ocp_topods_available(self):
        """OCP.TopoDS must be importable (core OCCT)."""
        import OCP.TopoDS  # noqa

    def test_ocp_step_control_available(self):
        """OCP.STEPControl must be importable (STEP I/O)."""
        from OCP.STEPControl import STEPControl_Reader  # noqa

    def test_ocp_brepgprop_available(self):
        """OCP.BRepGProp must be importable (mass props)."""
        from OCP.BRepGProp import BRepGProp  # noqa

    def test_ocp_brepcheck_available(self):
        """OCP.BRepCheck must be importable (shape validity)."""
        from OCP.BRepCheck import BRepCheck_Analyzer  # noqa

    def test_ocp_hlr_available(self):
        """OCP.HLRBRep must be importable (hidden line removal / TechDraw equivalent)."""
        from OCP.HLRBRep import HLRBRep_Algo, HLRBRep_HLRToShape  # noqa

    def test_build123d_available(self):
        """build123d must be importable."""
        import build123d  # noqa
        assert hasattr(build123d, "__version__")

    def test_ezdxf_available(self):
        """ezdxf must be importable."""
        import ezdxf  # noqa

    def test_reportlab_available(self):
        """reportlab must be importable."""
        from reportlab.pdfgen import canvas  # noqa

    def test_matplotlib_available(self):
        """matplotlib must be importable."""
        import matplotlib  # noqa


# ═══════════════════════════════════════════════════════════════════════════
# 2. STEP MODEL CREATION
# ═══════════════════════════════════════════════════════════════════════════

class TestSTEPCreation:
    def test_examples_dir_exists(self):
        assert os.path.isdir(EXAMPLES_DIR), f"examples dir missing: {EXAMPLES_DIR}"

    def test_retro_step_exists(self):
        """RetroPad_DPad.step must exist (real user STEP)."""
        assert os.path.exists(RETRO_STEP), f"Missing: {RETRO_STEP}"

    def test_retro_step_nonzero_size(self):
        size = os.path.getsize(RETRO_STEP)
        assert size > 1000, f"STEP file suspiciously small: {size} bytes"

    def test_create_cylinder_step(self):
        """build123d must be able to create and save a cylinder STEP."""
        import build123d as b3d

        with b3d.BuildPart() as part:
            b3d.Cylinder(radius=25, height=80)

        shape = part.part
        assert shape is not None
        assert shape.volume > 1e3, f"Volume too small: {shape.volume}"

        b3d.export_step(shape, CYL_STEP)
        assert os.path.exists(CYL_STEP), "Cylinder STEP not saved"
        assert os.path.getsize(CYL_STEP) > 100, "Cylinder STEP is empty"

    def test_cylinder_step_exists(self):
        """After creation, cylinder STEP must exist."""
        # Will pass only after test_create_cylinder_step runs
        assert os.path.exists(CYL_STEP), "Cylinder STEP missing"


# ═══════════════════════════════════════════════════════════════════════════
# 3. STEP IMPORT
# ═══════════════════════════════════════════════════════════════════════════

class TestSTEPImport:
    def _import(self, path):
        from OCP.STEPControl import STEPControl_Reader
        from OCP.IFSelect import IFSelect_RetDone
        reader = STEPControl_Reader()
        status = reader.ReadFile(path)
        assert status == IFSelect_RetDone, f"STEP read failed: status={status}"
        reader.TransferRoots()
        shape = reader.OneShape()
        assert not shape.IsNull(), "Shape is null"
        return shape

    def test_import_retro_step(self):
        self._import(RETRO_STEP)

    def test_import_cylinder_step(self):
        if not os.path.exists(CYL_STEP):
            pytest.skip("Cylinder STEP not yet created")
        self._import(CYL_STEP)

    def test_retro_shape_type(self):
        shape = self._import(RETRO_STEP)
        assert shape.ShapeType() is not None


# ═══════════════════════════════════════════════════════════════════════════
# 4. GEOMETRY INSPECTION
# ═══════════════════════════════════════════════════════════════════════════

class TestGeometryInspection:
    @pytest.fixture(scope="class")
    def retro_shape(self):
        from OCP.STEPControl import STEPControl_Reader
        from OCP.IFSelect import IFSelect_RetDone
        reader = STEPControl_Reader()
        reader.ReadFile(RETRO_STEP)
        reader.TransferRoots()
        return reader.OneShape()

    def _count(self, shape, topo_type):
        from OCP.TopExp import TopExp_Explorer
        n = 0
        ex = TopExp_Explorer(shape, topo_type)
        while ex.More():
            n += 1
            ex.Next()
        return n

    def test_solid_count(self, retro_shape):
        from OCP.TopAbs import TopAbs_SOLID
        n = self._count(retro_shape, TopAbs_SOLID)
        assert n >= 1, f"Expected ≥1 solid, got {n}"

    def test_face_count(self, retro_shape):
        from OCP.TopAbs import TopAbs_FACE
        n = self._count(retro_shape, TopAbs_FACE)
        assert n >= 1, f"Expected ≥1 face, got {n}"

    def test_edge_count(self, retro_shape):
        from OCP.TopAbs import TopAbs_EDGE
        n = self._count(retro_shape, TopAbs_EDGE)
        assert n >= 1, f"Expected ≥1 edge, got {n}"

    def test_volume_positive(self, retro_shape):
        from OCP.BRepGProp import BRepGProp
        from OCP.GProp import GProp_GProps
        props = GProp_GProps()
        BRepGProp.VolumeProperties_s(retro_shape, props)
        vol = props.Mass()
        assert vol > 0, f"Volume not positive: {vol}"

    def test_surface_area_positive(self, retro_shape):
        from OCP.BRepGProp import BRepGProp
        from OCP.GProp import GProp_GProps
        props = GProp_GProps()
        BRepGProp.SurfaceProperties_s(retro_shape, props)
        area = props.Mass()
        assert area > 0, f"Surface area not positive: {area}"

    def test_bounding_box_positive(self, retro_shape):
        from OCP.BRepBndLib import BRepBndLib
        from OCP.Bnd import Bnd_Box
        bbox = Bnd_Box()
        BRepBndLib.Add_s(retro_shape, bbox)
        xmin, ymin, zmin, xmax, ymax, zmax = bbox.Get()
        assert xmax > xmin, "BBox dx not positive"
        assert ymax > ymin, "BBox dy not positive"
        assert zmax > zmin, "BBox dz not positive"

    def test_center_of_mass(self, retro_shape):
        from OCP.BRepGProp import BRepGProp
        from OCP.GProp import GProp_GProps
        props = GProp_GProps()
        BRepGProp.VolumeProperties_s(retro_shape, props)
        com = props.CentreOfMass()
        # CoM should be a real number (not NaN/inf)
        assert math.isfinite(com.X())
        assert math.isfinite(com.Y())
        assert math.isfinite(com.Z())


# ═══════════════════════════════════════════════════════════════════════════
# 5. VALIDATION
# ═══════════════════════════════════════════════════════════════════════════

class TestValidation:
    @pytest.fixture(scope="class")
    def retro_shape(self):
        from OCP.STEPControl import STEPControl_Reader
        from OCP.IFSelect import IFSelect_RetDone
        reader = STEPControl_Reader()
        reader.ReadFile(RETRO_STEP)
        reader.TransferRoots()
        return reader.OneShape()

    def test_shape_not_null(self, retro_shape):
        assert not retro_shape.IsNull()

    def test_occt_brepcheck_valid(self, retro_shape):
        from OCP.BRepCheck import BRepCheck_Analyzer
        analyzer = BRepCheck_Analyzer(retro_shape)
        assert analyzer.IsValid(), "BRepCheck_Analyzer reports shape INVALID"

    def test_volume_nonzero(self, retro_shape):
        from OCP.BRepGProp import BRepGProp
        from OCP.GProp import GProp_GProps
        props = GProp_GProps()
        BRepGProp.VolumeProperties_s(retro_shape, props)
        assert props.Mass() > 1e-6

    def test_cylinder_brepcheck_valid(self):
        """Our generated cylinder must also pass BRepCheck."""
        if not os.path.exists(CYL_STEP):
            pytest.skip("Cylinder STEP not created yet")
        from OCP.STEPControl import STEPControl_Reader
        from OCP.BRepCheck import BRepCheck_Analyzer
        reader = STEPControl_Reader()
        reader.ReadFile(CYL_STEP)
        reader.TransferRoots()
        shape = reader.OneShape()
        analyzer = BRepCheck_Analyzer(shape)
        assert analyzer.IsValid()


# ═══════════════════════════════════════════════════════════════════════════
# 6. DRAWING VIEWS (TechDraw equivalent)
# ═══════════════════════════════════════════════════════════════════════════

class TestDrawingViews:
    @pytest.fixture(scope="class")
    def retro_shape(self):
        from OCP.STEPControl import STEPControl_Reader
        from OCP.IFSelect import IFSelect_RetDone
        reader = STEPControl_Reader()
        reader.ReadFile(RETRO_STEP)
        reader.TransferRoots()
        return reader.OneShape()

    def _run_hlr(self, shape, view_dir, up_dir):
        from OCP.HLRBRep import HLRBRep_Algo, HLRBRep_HLRToShape
        from OCP.HLRAlgo import HLRAlgo_Projector
        from OCP.gp import gp_Ax2, gp_Pnt
        ax = gp_Ax2(gp_Pnt(0, 0, 0), view_dir, up_dir)
        proj = HLRAlgo_Projector(ax)
        algo = HLRBRep_Algo()
        algo.Add(shape)
        algo.Projector(proj)
        algo.Update()
        algo.Hide()
        extractor = HLRBRep_HLRToShape(algo)
        return extractor.VCompound(), extractor.HCompound()

    def _count_edges(self, compound):
        from OCP.TopExp import TopExp_Explorer
        from OCP.TopAbs import TopAbs_EDGE
        from OCP.TopoDS import TopoDS
        if compound is None or compound.IsNull():
            return 0
        n = 0
        ex = TopExp_Explorer(compound, TopAbs_EDGE)
        while ex.More():
            n += 1
            ex.Next()
        return n

    def test_front_view(self, retro_shape):
        from OCP.gp import gp_Dir
        vis, hid = self._run_hlr(retro_shape, gp_Dir(0, -1, 0), gp_Dir(0, 0, 1))
        n_vis = self._count_edges(vis)
        n_hid = self._count_edges(hid)
        assert n_vis + n_hid > 0, "Front view produced no edges"

    def test_top_view(self, retro_shape):
        from OCP.gp import gp_Dir
        vis, hid = self._run_hlr(retro_shape, gp_Dir(0, 0, -1), gp_Dir(0, 1, 0))
        n_vis = self._count_edges(vis)
        n_hid = self._count_edges(hid)
        assert n_vis + n_hid > 0, "Top view produced no edges"

    def test_right_view(self, retro_shape):
        from OCP.gp import gp_Dir
        vis, hid = self._run_hlr(retro_shape, gp_Dir(1, 0, 0), gp_Dir(0, 0, 1))
        n_vis = self._count_edges(vis)
        n_hid = self._count_edges(hid)
        assert n_vis + n_hid > 0, "Right view produced no edges"

    def test_svg_output_exists(self):
        """SVG drawing must exist after draw script runs."""
        svg_path = os.path.join(OUTPUTS_DIR, "a0_drawing_views.svg")
        if not os.path.exists(svg_path):
            pytest.skip("SVG not yet generated by s05_techdraw_views.py")
        assert os.path.getsize(svg_path) > 500, "SVG file is too small"


# ═══════════════════════════════════════════════════════════════════════════
# 7. PDF EXPORT
# ═══════════════════════════════════════════════════════════════════════════

class TestPDFExport:
    def test_reportlab_create_pdf(self, tmp_path):
        """reportlab must be able to create a valid PDF headlessly."""
        from reportlab.pdfgen import canvas as rl_canvas
        from reportlab.lib.pagesizes import A4

        out = str(tmp_path / "test.pdf")
        c = rl_canvas.Canvas(out, pagesize=A4)
        c.setFont("Helvetica", 12)
        c.drawString(100, 700, "Sprint A0 test")
        c.save()

        assert os.path.exists(out)
        assert os.path.getsize(out) > 500

    def test_pdf_header_is_valid(self, tmp_path):
        """Created PDF must start with %PDF- magic bytes."""
        from reportlab.pdfgen import canvas as rl_canvas
        from reportlab.lib.pagesizes import A4

        out = str(tmp_path / "header_test.pdf")
        c = rl_canvas.Canvas(out, pagesize=A4)
        c.save()

        with open(out, "rb") as f:
            header = f.read(5)
        assert header == b"%PDF-", f"Bad PDF header: {header}"

    def test_a0_pdf_exists(self):
        """The main A0 PDF artifact must exist."""
        pdf_path = os.path.join(OUTPUTS_DIR, "a0_engineering_drawing.pdf")
        if not os.path.exists(pdf_path):
            pytest.skip("A0 PDF not yet generated by s06_export_pdf_dxf_dwg.py")
        size = os.path.getsize(pdf_path)
        assert size > 1000, f"A0 PDF is too small: {size} bytes"

    def test_a0_pdf_valid_header(self):
        """The main A0 PDF must have valid PDF header."""
        pdf_path = os.path.join(OUTPUTS_DIR, "a0_engineering_drawing.pdf")
        if not os.path.exists(pdf_path):
            pytest.skip("A0 PDF not yet generated")
        with open(pdf_path, "rb") as f:
            header = f.read(5)
        assert header == b"%PDF-"


# ═══════════════════════════════════════════════════════════════════════════
# 8. DXF EXPORT
# ═══════════════════════════════════════════════════════════════════════════

class TestDXFExport:
    def test_ezdxf_create_dxf(self, tmp_path):
        """ezdxf must be able to create a valid DXF file."""
        import ezdxf

        doc = ezdxf.new("R2010")
        msp = doc.modelspace()
        msp.add_line((0, 0), (100, 0))
        msp.add_line((100, 0), (100, 50))
        out = str(tmp_path / "test.dxf")
        doc.saveas(out)

        assert os.path.exists(out)
        assert os.path.getsize(out) > 100

    def test_ezdxf_read_back(self, tmp_path):
        """DXF created by ezdxf must be re-readable."""
        import ezdxf

        doc = ezdxf.new("R2010")
        msp = doc.modelspace()
        msp.add_line((0, 0), (50, 50))
        out = str(tmp_path / "rr.dxf")
        doc.saveas(out)

        doc2 = ezdxf.readfile(out)
        msp2 = doc2.modelspace()
        lines = list(msp2.query("LINE"))
        assert len(lines) == 1

    def test_a0_dxf_exists(self):
        """The main A0 DXF artifact must exist."""
        dxf_path = os.path.join(OUTPUTS_DIR, "a0_engineering_drawing.dxf")
        if not os.path.exists(dxf_path):
            pytest.skip("A0 DXF not yet generated by s06_export_pdf_dxf_dwg.py")
        assert os.path.getsize(dxf_path) > 100

    def test_a0_dxf_readable(self):
        """The main A0 DXF must be re-readable by ezdxf."""
        import ezdxf
        dxf_path = os.path.join(OUTPUTS_DIR, "a0_engineering_drawing.dxf")
        if not os.path.exists(dxf_path):
            pytest.skip("A0 DXF not yet generated")
        doc = ezdxf.readfile(dxf_path)
        msp = doc.modelspace()
        # Should have some entities from our views
        entities = list(msp)
        assert len(entities) > 0, "DXF modelspace is empty"

    def test_a0_dxf_has_geometry(self):
        """The A0 DXF must contain LINE entities (projected geometry)."""
        import ezdxf
        dxf_path = os.path.join(OUTPUTS_DIR, "a0_engineering_drawing.dxf")
        if not os.path.exists(dxf_path):
            pytest.skip("A0 DXF not yet generated")
        doc = ezdxf.readfile(dxf_path)
        msp = doc.modelspace()
        lines = list(msp.query("LINE"))
        assert len(lines) > 0, "DXF has no LINE entities"


# ═══════════════════════════════════════════════════════════════════════════
# 9. DWG INVESTIGATION
# ═══════════════════════════════════════════════════════════════════════════

class TestDWGInvestigation:
    def test_ezdxf_no_native_dwg_write(self):
        """Verify that ezdxf does NOT have a DWG write function (honest test)."""
        import ezdxf
        # ezdxf deliberately has no DWG writer
        assert not hasattr(ezdxf, "write_dwg"), "Unexpected DWG write support in ezdxf"
        assert not hasattr(ezdxf, "saveas_dwg"), "Unexpected DWG write support"

    def test_ocp_no_native_dwg_write(self):
        """Verify OCP has no DWG writer (honest test)."""
        try:
            from OCP import DWGControl  # type: ignore
            assert False, "Unexpected DWG module found in OCP"
        except ImportError:
            pass  # Expected — OCP has no DWG support

    @pytest.mark.xfail(reason="DWG export requires external tool (ODA/Teigha)", strict=False)
    def test_dwg_conversion_possible(self):
        """This is expected to fail until ODA File Converter is installed."""
        oda_paths = [
            r"C:\Program Files\ODA\ODAFileConverter",
            r"C:\Program Files (x86)\ODA\ODAFileConverter",
        ]
        oda_available = any(os.path.exists(p) for p in oda_paths)
        assert oda_available, "ODA File Converter not installed"

    def test_dwg_report_documents_path(self):
        """Export report must document the DWG investigation."""
        report_path = os.path.join(REPORTS_DIR, "export_report.json")
        if not os.path.exists(report_path):
            pytest.skip("Export report not yet generated")
        with open(report_path) as f:
            report = json.load(f)
        assert "dwg" in report, "DWG key missing from export report"
        assert "classification" in report["dwg"]


# ═══════════════════════════════════════════════════════════════════════════
# 10. ARTIFACT INSPECTION
# ═══════════════════════════════════════════════════════════════════════════

class TestArtifacts:
    def test_geometry_report_exists(self):
        path = os.path.join(REPORTS_DIR, "geometry_inspection.json")
        if not os.path.exists(path):
            pytest.skip("Geometry report not yet generated")
        with open(path) as f:
            data = json.load(f)
        assert "RetroPad_DPad.step" in data or len(data) > 0

    def test_validation_report_exists(self):
        path = os.path.join(REPORTS_DIR, "validation_report.json")
        if not os.path.exists(path):
            pytest.skip("Validation report not yet generated")
        with open(path) as f:
            data = json.load(f)
        assert "results" in data

    def test_export_report_exists(self):
        path = os.path.join(REPORTS_DIR, "export_report.json")
        if not os.path.exists(path):
            pytest.skip("Export report not yet generated")
        with open(path) as f:
            data = json.load(f)
        assert "pdf" in data and "dxf" in data and "dwg" in data

    def test_outputs_dir_populated(self):
        files = os.listdir(OUTPUTS_DIR) if os.path.exists(OUTPUTS_DIR) else []
        assert len(files) > 0, f"Outputs directory is empty: {OUTPUTS_DIR}"

    def test_reports_dir_populated(self):
        files = os.listdir(REPORTS_DIR) if os.path.exists(REPORTS_DIR) else []
        assert len(files) > 0, f"Reports directory is empty: {REPORTS_DIR}"

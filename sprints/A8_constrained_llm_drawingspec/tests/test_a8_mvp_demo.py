"""
test_a8_mvp_demo.py — Regression tests for the unified MVP Pipeline
====================================================================

Verifies the end-to-end CAD demonstration orchestration:
  1. Full end-to-end execution from STEP to FreeCAD drawing artifact
  2. Fail-closed rejection of invalid dimension proposals before rendering
  3. Spatial-uniqueness rejection of ambiguous hole proposals
  4. Nonexistent feature rejection
  5. Deterministic geometry extraction traceability
  6. Honest real LLM access handling (no mock-labeling, fails cleanly when unconfigured)
  7. Verification of generated demo reports (.json and .md)
"""

import os
import sys
import json
import shutil
import unittest
import tempfile

WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
sys.path.insert(0, WORKSPACE_ROOT)

import run_mvp_demo
from sprints.A8_constrained_llm_drawingspec.scripts.llm_provider import (
    get_llm_provider,
    MockLLMProvider,
    RealLLMProvider
)


class TestA8MVPDemo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.step_path = os.path.join(
            WORKSPACE_ROOT,
            "sprints",
            "A4_reference_drawing_workflow",
            "outputs",
            "reference_part.step"
        )
        cls.freecad_python = run_mvp_demo.find_freecad_python()

    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="ai_cad_mvp_test_")

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_01_freecad_python_available(self):
        """FreeCAD Python interpreter must be located for the MVP pipeline."""
        self.assertIsNotNone(
            self.freecad_python,
            "FreeCAD Python interpreter not found in candidate paths."
        )
        self.assertTrue(
            os.path.exists(self.freecad_python),
            f"FreeCAD Python path does not exist: {self.freecad_python}"
        )

    def test_02_step_geometry_extraction(self):
        """STEP BRep geometry is deterministically extracted via OpenCASCADE kernel."""
        obs = run_mvp_demo.extract_step_geometry(self.step_path, self.freecad_python)
        self.assertEqual(obs.get("status"), "SUCCESS")
        bb = obs.get("bounding_box", {})
        self.assertEqual(bb.get("length_x"), 120.0)
        self.assertEqual(bb.get("width_y"), 80.0)
        self.assertEqual(bb.get("thickness_z"), 20.0)
        self.assertEqual(obs.get("holes_d10_count"), 4)

    def test_03_end_to_end_mvp_success(self):
        """Valid output mode completes full pipeline and produces native .FCStd and .dxf."""
        code, run_data = run_mvp_demo.run_pipeline(
            step_path=self.step_path,
            mode="valid_output",
            provider_type="mock",
            output_dir=self.test_dir
        )
        self.assertEqual(code, 0, "Pipeline should return 0 on successful execution")
        self.assertEqual(run_data["execution_status"], "SUCCESS")

        # Verify generated artifacts
        fcstd_path = os.path.join(self.test_dir, "mechanical_drawing.FCStd")
        dxf_path = os.path.join(self.test_dir, "mechanical_drawing.dxf")
        report_json = os.path.join(self.test_dir, "mvp_demo_report.json")
        report_md = os.path.join(self.test_dir, "mvp_demo_report.md")

        self.assertTrue(os.path.exists(fcstd_path), "Native FCStd drawing must exist")
        self.assertGreater(os.path.getsize(fcstd_path), 1000, "FCStd file must not be empty")

        self.assertTrue(os.path.exists(dxf_path), "DXF export must exist")
        self.assertGreater(os.path.getsize(dxf_path), 1000, "DXF export must not be empty")

        self.assertTrue(os.path.exists(report_json), "JSON demo report must exist")
        self.assertTrue(os.path.exists(report_md), "Markdown demo report must exist")

        with open(report_json, "r") as f:
            data = json.load(f)
        self.assertEqual(data["llm_provider"]["type"], "MOCK")
        self.assertFalse(data["llm_provider"]["is_real_model"])
        self.assertEqual(data["evidence_validation"]["status"], "PASS")

    def test_04_fail_closed_wrong_dimension(self):
        """Invalid dimensions proposed by LLM are rejected before rendering."""
        code, run_data = run_mvp_demo.run_pipeline(
            step_path=self.step_path,
            mode="wrong_dimension",
            provider_type="mock",
            output_dir=self.test_dir
        )
        self.assertEqual(code, 1, "Pipeline must exit with code 1 on validation rejection")
        self.assertEqual(run_data["execution_status"], "VALIDATION_REJECTED")

        # Confirm renderer was NOT invoked
        fcstd_path = os.path.join(self.test_dir, "mechanical_drawing.FCStd")
        self.assertFalse(os.path.exists(fcstd_path), "No drawing document should be generated on rejection")

        val = run_data["validation_result"]
        self.assertEqual(val["status"], "REJECT")
        self.assertIn("130", val["reason"])

    def test_05_fail_closed_ambiguous_hole(self):
        """Ambiguous hole callouts without review flag are rejected by spatial-uniqueness gate."""
        code, run_data = run_mvp_demo.run_pipeline(
            step_path=self.step_path,
            mode="ambiguous_hole",
            provider_type="mock",
            output_dir=self.test_dir
        )
        self.assertEqual(code, 1, "Pipeline must exit with code 1 on ambiguity rejection")
        self.assertEqual(run_data["execution_status"], "VALIDATION_REJECTED")

        val = run_data["validation_result"]
        self.assertEqual(val["status"], "REJECT")
        self.assertIn("AMBIGUOUS_FEATURE", val["reason"])

    def test_06_fail_closed_nonexistent_feature(self):
        """Nonexistent features are rejected before rendering."""
        code, run_data = run_mvp_demo.run_pipeline(
            step_path=self.step_path,
            mode="nonexistent_feature",
            provider_type="mock",
            output_dir=self.test_dir
        )
        self.assertEqual(code, 1)
        self.assertEqual(run_data["execution_status"], "VALIDATION_REJECTED")
        self.assertIn("HOLE-H99", run_data["validation_result"]["reason"])

    def test_07_real_provider_honest_failure(self):
        """Requesting real provider without API key raises clear error (no mock masquerading)."""
        # Save and clear any keys for test isolation
        saved_gemini = os.environ.pop("GEMINI_API_KEY", None)
        saved_google = os.environ.pop("GOOGLE_API_KEY", None)
        saved_openai = os.environ.pop("OPENAI_API_KEY", None)
        try:
            with self.assertRaises(RuntimeError) as ctx:
                get_llm_provider("real")
            self.assertIn("Real LLM requested but no API key is present", str(ctx.exception))
        finally:
            if saved_gemini:
                os.environ["GEMINI_API_KEY"] = saved_gemini
            if saved_google:
                os.environ["GOOGLE_API_KEY"] = saved_google
            if saved_openai:
                os.environ["OPENAI_API_KEY"] = saved_openai

    def test_08_drawing_dimension_placement_clearance(self):
        """Generated drawing dimension and view stay within sheet borders and clear of title block."""
        code, run_data = run_mvp_demo.run_pipeline(
            step_path=self.step_path,
            mode="valid_output",
            provider_type="mock",
            output_dir=self.test_dir
        )
        self.assertEqual(code, 0)
        dxf_path = os.path.join(self.test_dir, "mechanical_drawing.dxf")
        self.assertTrue(os.path.exists(dxf_path))

        with open(dxf_path, "r") as f:
            raw_lines = [l.strip() for l in f.readlines()]
        pairs = [(raw_lines[i], raw_lines[i+1]) for i in range(0, len(raw_lines)-1, 2)]

        dim_entities = []
        in_dim = False
        cur_dim = {}
        for code_str, val in pairs:
            if code_str == "0" and val == "DIMENSION":
                in_dim = True
                cur_dim = {}
                dim_entities.append(cur_dim)
                continue
            if in_dim:
                if code_str == "0":
                    in_dim = False
                    continue
                cur_dim[code_str] = val

        self.assertGreater(len(dim_entities), 0, "At least one DIMENSION entity must be present")
        dims_120 = [d for d in dim_entities if d.get("1") == "120"]
        self.assertEqual(len(dims_120), 1, "Exactly one overall-length dimension reading 120 must be present")
        dim = dims_120[0]

        # A4 landscape template (page mm, Y up):
        #   inner frame  X in [15, 282], Y in [15, 195]
        #   title block  X in [157, 282], Y in [15, 50]
        # View placement is computed by the renderer layout engine, so the checks are
        # layout-relative invariants instead of fixed coordinates.
        FRAME = (15.0, 15.0, 282.0, 195.0)
        TITLE = (157.0, 15.0, 282.0, 50.0)

        def inside_frame(x, y):
            return FRAME[0] < x < FRAME[2] and FRAME[1] < y < FRAME[3]

        def in_title_block(x, y):
            return TITLE[0] <= x <= TITLE[2] and TITLE[1] <= y <= TITLE[3]

        x1, y1 = float(dim["13"]), float(dim["23"])
        x2, y2 = float(dim["14"]), float(dim["24"])
        self.assertAlmostEqual(abs(x2 - x1), 120.0, places=1, msg="Measured distance must be 120 mm")
        self.assertAlmostEqual(y1, y2, places=3, msg="Horizontal dimension extension points share Y")

        text_x, text_y = float(dim["11"]), float(dim["21"])
        dim_line_x, dim_line_y = float(dim["10"]), float(dim["20"])

        # 1. Text and dimension line centred between the extension lines
        expected_mid_x = (x1 + x2) / 2.0
        self.assertAlmostEqual(text_x, expected_mid_x, places=0,
                               msg=f"Dimension text X ({text_x}) must be centered ({expected_mid_x})")
        self.assertAlmostEqual(dim_line_x, expected_mid_x, places=0,
                               msg=f"Dimension line X ({dim_line_x}) must be centered ({expected_mid_x})")

        # 2. Every point inside the frame and clear of the title block
        for label, (px, py) in {"ext1": (x1, y1), "ext2": (x2, y2), "text": (text_x, text_y),
                                "dim_line": (dim_line_x, dim_line_y)}.items():
            self.assertTrue(inside_frame(px, py), f"{label} ({px}, {py}) must lie inside the sheet frame")
            self.assertFalse(in_title_block(px, py), f"{label} ({px}, {py}) must not enter the title block")
        self.assertGreaterEqual(min(x1, x2) - FRAME[0], 10.0, "Left border clearance must be >= 10 mm")

        # 3. Dimension line is offset from the measured edge (not drawn on the outline)
        self.assertGreaterEqual(abs(dim_line_y - y1), 5.0,
                                "Dimension line must be offset at least 5 mm from the part outline")

        # 4. The renderer's own layout QA must agree
        with open(os.path.join(self.test_dir, "render_validation.json"), "r", encoding="utf-8") as f:
            render = json.load(f)
        layout = [r for r in render["render_validation"] if r["requirement_id"] == "LAYOUT_SHEET_CLEARANCE"]
        self.assertEqual(len(layout), 1)
        self.assertEqual(layout[0]["status"], "PASS", layout[0])

if __name__ == "__main__":
    unittest.main()

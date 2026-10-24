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


if __name__ == "__main__":
    unittest.main()

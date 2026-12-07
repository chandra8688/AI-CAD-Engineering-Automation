"""
test_a9_generalization.py — Sprint A9 Geometry Generalization Prototype Tests
==============================================================================

Verifies generalization capabilities and boundaries of the AI-CAD pipeline:
1. Stepped block STEP fixture integrity and geometric ground truth.
2. Geometry extraction agreement with analytical CAD measurements.
3. Fail-closed safety on mismatched evidence and mock provider assumptions.
4. EvidenceValidator compliance for valid generalization specs.
5. Verification of live evaluation artifacts and provider execution trace.
6. Baseline integrity preservation for Sprint A8 evaluation cases.
"""

import os
import sys
import json
import pytest

WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
A9_ROOT = os.path.join(WORKSPACE_ROOT, "sprints", "A9_generalization")
A9_FIXTURES = os.path.join(A9_ROOT, "fixtures")
A9_REPORTS = os.path.join(A9_ROOT, "reports")
A8_SCRIPTS = os.path.join(WORKSPACE_ROOT, "sprints", "A8_constrained_llm_drawingspec", "scripts")
A8_REPORTS = os.path.join(WORKSPACE_ROOT, "sprints", "A8_constrained_llm_drawingspec", "reports")
DEMO_REAL_DIR = os.path.join(WORKSPACE_ROOT, "demo_outputs_a9_real")
DEMO_MOCK_DIR = os.path.join(WORKSPACE_ROOT, "demo_outputs_a9_mock")

if WORKSPACE_ROOT not in sys.path:
    sys.path.insert(0, WORKSPACE_ROOT)
if A8_SCRIPTS not in sys.path:
    sys.path.insert(0, A8_SCRIPTS)

from run_mvp_demo import extract_step_geometry, find_freecad_python, run_pipeline
from evidence_validator import EvidenceValidator
from llm_provider import MockLLMProvider


class TestA9FixtureAndGeometryExtraction:
    """Verifies that the new STEP fixture and geometry inspection are valid and accurate."""

    def test_01_fixture_files_exist(self):
        step_path = os.path.join(A9_FIXTURES, "stepped_block.step")
        spec_path = os.path.join(A9_FIXTURES, "stepped_block_spec.json")
        req_path = os.path.join(A9_FIXTURES, "engineering_request_stepped_block.json")

        assert os.path.exists(step_path), f"Fixture missing: {step_path}"
        assert os.path.exists(spec_path), f"Ground truth spec missing: {spec_path}"
        assert os.path.exists(req_path), f"Request missing: {req_path}"

        assert os.path.getsize(step_path) > 5000

    def test_02_geometry_extraction_agrees_with_ground_truth(self):
        step_path = os.path.join(A9_FIXTURES, "stepped_block.step")
        spec_path = os.path.join(A9_FIXTURES, "stepped_block_spec.json")

        with open(spec_path, "r", encoding="utf-8") as f:
            gt_spec = json.load(f)

        freecad_py = find_freecad_python()
        assert freecad_py is not None, "FreeCAD Python interpreter required"

        geo_obs = extract_step_geometry(step_path, freecad_py)

        assert geo_obs["status"] == "SUCCESS"
        bb = geo_obs["bounding_box"]
        expected_bb = gt_spec["geometry"]["overall"]

        # Dimensions must agree with ground truth within 0.01mm
        assert abs(bb["length_x"] - expected_bb["length_x"]) < 1e-3
        assert abs(bb["width_y"] - expected_bb["width_y"]) < 1e-3
        assert abs(bb["thickness_z"] - expected_bb["thickness_z"]) < 1e-3

        # Volume must match analytical calculation (178,429.2037 mm³)
        assert abs(geo_obs["volume_mm3"] - 178429.2037) < 0.05

        # Feature counts
        assert geo_obs["total_circular_edges"] == 2
        assert geo_obs["holes_d10_count"] == 1
        assert 10.0 in geo_obs["unique_diameters"]

    def test_03_geometry_extraction_reports_hole_on_lower_step(self):
        """
        Regression for the former ZMax assumption in extract_step_geometry: hole centres used
        to be filtered by c["center"][2] == bb.ZLength, so the hole on the lower step (Z=20,
        part top Z=40) was dropped and hole_sample_centers was []. A10 groups full circular
        edges into holes and reports each hole's top centre regardless of its Z level.
        """
        step_path = os.path.join(A9_FIXTURES, "stepped_block.step")
        freecad_py = find_freecad_python()
        geo_obs = extract_step_geometry(step_path, freecad_py)

        assert geo_obs["holes_d10_count"] == 1
        assert geo_obs["hole_sample_centers"] == [[25.0, 30.0, 20.0]]
        assert geo_obs["hole_count_by_diameter"] == {"10.0": 1}


class TestA9FailClosedSafety:
    """Verifies that invalid or mismatched proposals remain strictly fail-closed."""

    def test_04_mock_provider_fails_closed_due_to_hardcoded_dimensions(self):
        step_path = os.path.join(A9_FIXTURES, "stepped_block.step")
        spec_path = os.path.join(A9_FIXTURES, "stepped_block_spec.json")
        req_path = os.path.join(A9_FIXTURES, "engineering_request_stepped_block.json")

        mock = MockLLMProvider(mode="valid_output")
        with open(req_path, "r", encoding="utf-8") as f:
            req = json.load(f)

        proposed_spec = mock.generate_drawingspec({}, req)
        validator = EvidenceValidator(spec_path)
        val_result = validator.validate(proposed_spec)

        assert val_result["status"] == "REJECT"
        # Mock proposed 120.0 (A4 plate), but stepped block is 100.0
        assert "Wrong dimension OVERALL_BOUNDING_DIMENSION_X: 120.0 != 100.0" in val_result["reason"]

    def test_05_mismatched_evidence_fails_closed_on_real_proposal(self):
        """
        Verifies that when a real proposal for the stepped block (X=100) is checked against
        the A4 reference plate evidence (X=120), EvidenceValidator fails closed before rendering.
        """
        a4_evidence = os.path.join(
            WORKSPACE_ROOT, "sprints", "A4_reference_drawing_workflow", "examples", "reference_part_spec.json"
        )
        validator = EvidenceValidator(a4_evidence)

        # DrawingSpec proposing stepped block dimensions
        spec_json = json.dumps({
            "metadata": {"version": "1.0", "part_name": "A9_Prototype_Stepped_Block"},
            "title_block": {"revision": "A", "drawing_number": "DWG-A9-001", "part_name": "A9_Prototype_Stepped_Block"},
            "views": [{"view_id": "TOP", "view_type": "orthographic", "direction": [0.0, 0.0, 1.0], "required": True}],
            "dimensions": [
                {
                    "dimension_id": "DIM-001",
                    "dimension_type": "linear",
                    "target_view": "TOP",
                    "source_reference": {"type": "semantic", "semantic": "OVERALL_BOUNDING_DIMENSION_X"},
                    "expected_value": 100.0
                }
            ],
            "callouts": [
                {
                    "callout_id": "CALL-001",
                    "feature_id": "HOLE-H1",
                    "nominal_size": 10.0,
                    "displayed_text": "1x Ø10.0 THRU",
                    "target_view": "TOP"
                }
            ],
            "automation_metadata": {"requires_engineer_review": True}
        })

        val_result = validator.validate(spec_json)
        assert val_result["status"] == "REJECT"
        assert "Wrong dimension OVERALL_BOUNDING_DIMENSION_X: 100.0 != 120.0" in val_result["reason"]

    def test_06_nonexistent_feature_fails_closed(self):
        spec_path = os.path.join(A9_FIXTURES, "stepped_block_spec.json")
        validator = EvidenceValidator(spec_path)

        spec_json = json.dumps({
            "dimensions": [
                {
                    "dimension_id": "DIM-001",
                    "source_reference": {"type": "semantic", "semantic": "OVERALL_BOUNDING_DIMENSION_X"},
                    "expected_value": 100.0
                }
            ],
            "callouts": [
                {
                    "callout_id": "CALL-001",
                    "feature_id": "HOLE-H99",  # Nonexistent
                    "target_view": "TOP"
                }
            ]
        })

        val_result = validator.validate(spec_json)
        assert val_result["status"] == "REJECT"
        assert "Nonexistent feature: HOLE-H99" in val_result["reason"]


class TestA9GeneralizationExecutionAndEvaluation:
    """Verifies the live generalization evaluation run and saved artifacts."""

    def test_07_evidence_validator_passes_on_consistent_proposal(self):
        spec_path = os.path.join(A9_FIXTURES, "stepped_block_spec.json")
        validator = EvidenceValidator(spec_path)

        spec_json = json.dumps({
            "metadata": {"version": "1.0", "part_name": "A9_Prototype_Stepped_Block"},
            "title_block": {"revision": "A", "drawing_number": "DWG-A9-001", "part_name": "A9_Prototype_Stepped_Block"},
            "views": [{"view_id": "TOP", "view_type": "orthographic", "direction": [0.0, 0.0, 1.0], "required": True}],
            "dimensions": [
                {
                    "dimension_id": "DIM-001",
                    "dimension_type": "linear",
                    "target_view": "TOP",
                    "source_reference": {"type": "semantic", "semantic": "OVERALL_BOUNDING_DIMENSION_X"},
                    "expected_value": 100.0
                },
                {
                    "dimension_id": "DIM-002",
                    "dimension_type": "linear",
                    "target_view": "TOP",
                    "source_reference": {"type": "semantic", "semantic": "OVERALL_BOUNDING_DIMENSION_Y"},
                    "expected_value": 60.0
                },
                {
                    "dimension_id": "DIM-003",
                    "dimension_type": "linear",
                    "target_view": "TOP",
                    "source_reference": {"type": "semantic", "semantic": "OVERALL_BOUNDING_DIMENSION_Z"},
                    "expected_value": 40.0
                }
            ],
            "callouts": [
                {
                    "callout_id": "CALL-001",
                    "feature_id": "HOLE-H1",
                    "callout_type": "hole_diameter",
                    "target_view": "TOP",
                    "nominal_size": 10.0,
                    "displayed_text": "1x Ø10.0 THRU"
                }
            ],
            "automation_metadata": {"requires_engineer_review": False}
        })

        val_result = validator.validate(spec_json)
        assert val_result["status"] == "PASS"
        assert val_result["reason"] == "Evidence consistent"

    def test_08_live_evaluation_artifacts_exist_and_are_valid(self):
        required_artifacts = [
            "proposed_drawingspec.json",
            "provider_execution_trace.json",
            "raw_model_response.json",
            "evidence_validation_result.json",
            "render_validation.json",
            "mechanical_drawing.FCStd",
            "mechanical_drawing.dxf",
            "mvp_demo_report.json",
            "mvp_demo_report.md"
        ]

        for art in required_artifacts:
            path = os.path.join(DEMO_REAL_DIR, art)
            assert os.path.exists(path), f"Artifact missing from live real run: {art}"
            assert os.path.getsize(path) > 0, f"Artifact empty: {art}"

    def test_09_live_evaluation_dimensions_and_trace(self):
        spec_path = os.path.join(DEMO_REAL_DIR, "proposed_drawingspec.json")
        trace_path = os.path.join(DEMO_REAL_DIR, "provider_execution_trace.json")
        raw_path = os.path.join(DEMO_REAL_DIR, "raw_model_response.json")
        render_path = os.path.join(DEMO_REAL_DIR, "render_validation.json")

        with open(spec_path, "r", encoding="utf-8") as f:
            spec = json.load(f)
        with open(trace_path, "r", encoding="utf-8") as f:
            trace = json.load(f)
        with open(raw_path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        with open(render_path, "r", encoding="utf-8") as f:
            render = json.load(f)

        # Check part name
        assert spec["metadata"]["part_name"] == "A9_Prototype_Stepped_Block"

        # Check dimensions
        dim_map = {d["source_reference"]["semantic"]: d["expected_value"] for d in spec["dimensions"]}
        assert dim_map["OVERALL_BOUNDING_DIMENSION_X"] == 100.0
        assert dim_map["OVERALL_BOUNDING_DIMENSION_Y"] == 60.0
        assert dim_map["OVERALL_BOUNDING_DIMENSION_Z"] == 40.0

        # Check trace
        assert trace["provider_type"] == "REAL"
        assert trace["succeeded_model"] is not None
        assert trace["raw_envelope_captured"] is True
        assert trace["unstripped_text_captured"] is True

        # Check raw artifact
        assert raw["captured"] is True
        assert raw["response_envelope"] is not None

        # Check renderer dimension attachments
        dim_results = [r for r in render["render_validation"] if r["requirement_id"].startswith("DIM-")]
        for d in dim_results:
            assert d["observed"] == "Attached successfully"
            assert len(d["implementation_reference"]) == 2

    def test_10_eval_case_record_integrity(self):
        case_file = os.path.join(A9_REPORTS, "eval_case_generalization_01.json")
        assert os.path.exists(case_file)

        with open(case_file, "r", encoding="utf-8") as f:
            case = json.load(f)

        assert case["case_id"] == "generalization_01"
        assert case["classification"] == "PASS"
        assert case["request"]["part_name"] == "A9_Prototype_Stepped_Block"
        assert case["parsed_drawingspec"]["dimensions"][0]["expected_value"] == 100.0
        assert case["evidence_validation"]["status"] == "PASS"
        assert case["renderer"]["status"] == "INVOKED"
        assert os.path.exists(os.path.join(WORKSPACE_ROOT, case["renderer"]["native_fcstd_path"]))
        assert os.path.exists(os.path.join(WORKSPACE_ROOT, case["renderer"]["dxf_export_path"]))

    def test_11_a8_baselines_remain_unchanged(self):
        """Scope restriction: preserve all A8 baselines and evaluation cases."""
        smoke_01 = os.path.join(A8_REPORTS, "eval_case_live_smoke_01.json")
        smoke_02 = os.path.join(A8_REPORTS, "eval_case_live_smoke_02.json")

        assert os.path.exists(smoke_01)
        assert os.path.exists(smoke_02)

        with open(smoke_01, "r", encoding="utf-8") as f:
            c1 = json.load(f)
        with open(smoke_02, "r", encoding="utf-8") as f:
            c2 = json.load(f)

        assert c1["case_id"] == "live_smoke_01"
        assert c1["classification"] == "REJECTED"
        assert c2["case_id"] == "live_smoke_02"
        assert c2["classification"] == "PASS"

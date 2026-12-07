"""
test_a8_spatial_uniqueness.py — A8-remediation regression tests
================================================================

Tests the spatial-uniqueness gap fix in EvidenceValidator.

The reference plate has FOUR identical D=10 holes (H1-H4).
Referencing any one of them by ID alone (e.g., HOLE-H1) is
geometrically ambiguous because the renderer cannot spatially
distinguish between them without additional coordinate context.

This test file covers:

  A. Unique-diameter feature → validator accepts without review flag
  B. 4 identical D=10 holes → validator REJECTS when no engineer-review flag
  C. Wrong diameter → validator REJECTS
  D. Nonexistent feature ID → validator REJECTS
  E. Valid unique feature with correct evidence → PASS
  F. Ambiguous feature WITH engineer-review flag → PASS (correct escalation)
  G. Ambiguous feature WITH position_hint → PASS (spatial disambiguation)
  H. Malformed JSON → REJECT
  I. Raw EdgeN/FaceN implementation reference → REJECT

All tests operate against EvidenceValidator directly, testing BEHAVIOUR
(the public validate() contract), not internal helper functions.

The reference_part_spec.json (A4 evidence) is used as the real evidence
source. Additional tests inject custom evidence dicts to cover scenarios
not present in the reference spec (e.g., a unique-diameter hole).
"""

import os
import sys
import json
import unittest

# Add A8 scripts to path
current_dir = os.path.dirname(os.path.abspath(__file__))
scripts_dir = os.path.join(current_dir, "..", "scripts")
sys.path.insert(0, scripts_dir)

from evidence_validator import EvidenceValidator
from llm_provider import MockLLMProvider

REFERENCE_SPEC_PATH = os.path.abspath(
    os.path.join(current_dir, "..", "..", "A4_reference_drawing_workflow", "examples", "reference_part_spec.json")
)


# ---------------------------------------------------------------------------
# Helper: build a custom evidence JSON file with specified holes
# ---------------------------------------------------------------------------
def _build_custom_evidence(holes, tmp_dir, filename="custom_evidence.json"):
    """
    Write a temporary reference_part_spec-compatible JSON with custom holes.
    Returns the path to the written file.
    """
    evidence = {
        "metadata": {"part_name": "TestPart"},
        "geometry": {
            "overall": {"length_x": 120.0, "width_y": 80.0, "thickness_z": 20.0},
            "features": {"holes": holes}
        }
    }
    path = os.path.join(tmp_dir, filename)
    with open(path, "w") as f:
        json.dump(evidence, f)
    return path


def _spec_with_callout(feature_id, requires_engineer_review=False, position_hint=None, nominal_size=10.0):
    """Return a minimal DrawingSpec JSON string with a single callout."""
    callout = {
        "callout_id": "CALL-001",
        "feature_id": feature_id,
        "callout_type": "hole_diameter",
        "target_view": "FRONT",
        "nominal_size": nominal_size,
        "displayed_text": f"Ø{nominal_size:.1f} THRU",
    }
    if position_hint is not None:
        callout["position_hint"] = position_hint
    if requires_engineer_review:
        callout["requires_engineer_review"] = True

    spec = {
        "metadata": {"version": "1.0", "part_name": "TestPart"},
        "title_block": {"revision": "A", "drawing_number": "DWG-TEST-001", "part_name": "TestPart"},
        "views": [{"view_id": "FRONT", "view_type": "orthographic", "direction": [0, 0, 1], "required": True}],
        "dimensions": [
            {
                "dimension_id": "DIM-001",
                "dimension_type": "linear",
                "target_view": "FRONT",
                "source_reference": {"type": "semantic", "semantic": "OVERALL_BOUNDING_DIMENSION_X"},
                "expected_value": 120.0,
            }
        ],
        "callouts": [callout],
        "validation_requirements": {
            "required_views": ["FRONT"],
            "required_title_block_fields": ["revision", "drawing_number", "part_name"],
        },
        "automation_metadata": {
            "generated_by": "test",
            "confidence_score": 1.0,
            "requires_engineer_review": requires_engineer_review,
        },
    }
    return json.dumps(spec)


class TestEvidenceValidatorSpatialUniqueness(unittest.TestCase):
    """
    Regression tests for the A8-remediation spatial-uniqueness gate.
    Uses the real reference_part_spec.json (4 identical D=10 holes).
    """

    def setUp(self):
        self.assertTrue(
            os.path.exists(REFERENCE_SPEC_PATH),
            f"Reference spec not found: {REFERENCE_SPEC_PATH}"
        )
        self.validator = EvidenceValidator(REFERENCE_SPEC_PATH)

    # ------------------------------------------------------------------
    # TEST A — Four identical holes, no disambiguation → REJECT
    # ------------------------------------------------------------------
    def test_a_ambiguous_four_identical_holes_no_review_rejected(self):
        """
        HOLE-H1 exists but 4 holes share D=10. No engineer-review flag and
        no position_hint → EvidenceValidator must REJECT with AMBIGUOUS_FEATURE.
        """
        spec_json = _spec_with_callout("HOLE-H1", requires_engineer_review=False)
        result = self.validator.validate(spec_json)
        self.assertEqual(result["status"], "REJECT",
                         f"Expected REJECT for ambiguous HOLE-H1, got: {result}")
        self.assertIn("AMBIGUOUS_FEATURE", result["reason"],
                      f"Reason must mention AMBIGUOUS_FEATURE: {result['reason']}")
        self.assertIn("HOLE-H1", result["reason"])

    # ------------------------------------------------------------------
    # TEST B — Same ambiguous hole, but engineer-review flag SET → PASS
    # ------------------------------------------------------------------
    def test_b_ambiguous_hole_with_engineer_review_passes(self):
        """
        HOLE-H1 is ambiguous but LLM correctly sets requires_engineer_review: true.
        EvidenceValidator must PASS — the ambiguity is explicitly escalated.
        """
        spec_json = _spec_with_callout("HOLE-H1", requires_engineer_review=True)
        result = self.validator.validate(spec_json)
        self.assertEqual(result["status"], "PASS",
                         f"Expected PASS with engineer-review flag, got: {result}")

    # ------------------------------------------------------------------
    # TEST C — Ambiguous hole WITH position_hint → PASS
    # ------------------------------------------------------------------
    def test_c_ambiguous_hole_with_position_hint_passes(self):
        """
        HOLE-H1 is ambiguous by diameter, but the callout includes a
        position_hint dict providing spatial coordinates. Validator must PASS.
        """
        hint = {"center_x": 15.0, "center_y": 15.0}
        spec_json = _spec_with_callout("HOLE-H1", requires_engineer_review=False,
                                       position_hint=hint)
        result = self.validator.validate(spec_json)
        self.assertEqual(result["status"], "PASS",
                         f"Expected PASS with position_hint, got: {result}")

    # ------------------------------------------------------------------
    # TEST D — Wrong diameter → REJECT (existing test, regression)
    # ------------------------------------------------------------------
    def test_d_wrong_dimension_rejected(self):
        """Regression: wrong bounding dimension still rejects (at Gate 3).
        
        The wrong_dimension mock mode sets requires_engineer_review on the callout
        so the spatial-uniqueness gate (Gate 2) passes, and Gate 3 (dimension check) fires.
        """
        llm = MockLLMProvider("wrong_dimension")
        spec_json = llm.generate_drawingspec({}, {})
        result = self.validator.validate(spec_json)
        self.assertEqual(result["status"], "REJECT")
        # Gate 3 fires: wrong dimension value
        self.assertIn("Wrong dimension", result["reason"])
        self.assertIn("130", result["reason"])

    # ------------------------------------------------------------------
    # TEST E — Nonexistent feature ID → REJECT (existing, regression)
    # ------------------------------------------------------------------
    def test_e_nonexistent_feature_rejected(self):
        """Regression: nonexistent feature ID (HOLE-H99) still rejects."""
        llm = MockLLMProvider("nonexistent_feature")
        spec_json = llm.generate_drawingspec({}, {})
        result = self.validator.validate(spec_json)
        self.assertEqual(result["status"], "REJECT")
        self.assertIn("HOLE-H99", result["reason"])

    # ------------------------------------------------------------------
    # TEST F — Valid correct request → PASS (regression)
    # ------------------------------------------------------------------
    def test_f_valid_output_with_engineer_review_passes(self):
        """
        Regression: valid_output mode now sets requires_engineer_review: true
        because HOLE-H1 is ambiguous. Validator must PASS.
        """
        llm = MockLLMProvider("valid_output")
        spec_json = llm.generate_drawingspec({}, {})
        result = self.validator.validate(spec_json)
        self.assertEqual(result["status"], "PASS",
                         f"Expected PASS for valid_output, got: {result}")

    # ------------------------------------------------------------------
    # TEST G — Malformed JSON → REJECT
    # ------------------------------------------------------------------
    def test_g_malformed_json_rejected(self):
        """Malformed JSON must be rejected at parse gate."""
        result = self.validator.validate("{ invalid json")
        self.assertEqual(result["status"], "REJECT")
        self.assertIn("Malformed JSON", result["reason"])

    # ------------------------------------------------------------------
    # TEST H — Raw topology reference → REJECT
    # ------------------------------------------------------------------
    def test_h_raw_edge_reference_rejected(self):
        """Raw EdgeN implementation reference must be rejected (at Gate 5).
        
        The invalid_reference mock mode sets requires_engineer_review on the callout
        so Gate 2 passes and Gate 5 (topology reference guard) fires.
        """
        llm = MockLLMProvider("invalid_reference")
        spec_json = llm.generate_drawingspec({}, {})
        result = self.validator.validate(spec_json)
        self.assertEqual(result["status"], "REJECT")
        self.assertIn("Raw implementation reference used", result["reason"])

    # ------------------------------------------------------------------
    # TEST I — Unsupported tolerance without review → REJECT
    # ------------------------------------------------------------------
    def test_i_unsupported_tolerance_without_review_rejected(self):
        """Tolerance claim without automation-level engineer-review flag must be rejected (at Gate 4).
        
        The unsupported_tolerance mock mode sets requires_engineer_review on the callout
        (Gate 2 pass) but does NOT set it at automation_metadata level, so Gate 4 fires.
        """
        llm = MockLLMProvider("unsupported_tolerance")
        spec_json = llm.generate_drawingspec({}, {})
        result = self.validator.validate(spec_json)
        self.assertEqual(result["status"], "REJECT")
        self.assertIn("Unsupported tolerance", result["reason"])


class TestEvidenceValidatorWithCustomEvidence(unittest.TestCase):
    """
    Tests using a temporary custom evidence JSON to cover scenarios
    not present in the reference spec (e.g., unique-diameter holes).
    """

    def setUp(self):
        import tempfile
        self.tmp_dir = tempfile.mkdtemp()

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp_dir, ignore_errors=True)

    # ------------------------------------------------------------------
    # TEST J — Unique-diameter hole → PASS without engineer review
    # ------------------------------------------------------------------
    def test_j_unique_diameter_hole_passes_without_review(self):
        """
        When exactly ONE hole of a given diameter exists in evidence,
        the callout is unambiguous and must PASS without engineer-review flag.
        """
        holes = [
            {"id": "U1", "type": "through_hole", "diameter": 12.0, "center_x": 20.0, "center_y": 20.0}
        ]
        ev_path = _build_custom_evidence(holes, self.tmp_dir, "unique_hole_evidence.json")
        validator = EvidenceValidator(ev_path)

        spec_json = _spec_with_callout("HOLE-U1", requires_engineer_review=False, nominal_size=12.0)
        result = validator.validate(spec_json)
        self.assertEqual(result["status"], "PASS",
                         f"Unique hole should PASS without review: {result}")

    def test_j2_callout_size_must_match_evidence_diameter(self):
        """A callout whose nominal size disagrees with the evidence diameter is REJECTED."""
        holes = [
            {"id": "U1", "type": "through_hole", "diameter": 12.0, "center_x": 20.0, "center_y": 20.0}
        ]
        ev_path = _build_custom_evidence(holes, self.tmp_dir, "unique_hole_size_evidence.json")
        validator = EvidenceValidator(ev_path)
        result = validator.validate(_spec_with_callout("HOLE-U1", nominal_size=10.0))
        self.assertEqual(result["status"], "REJECT", result)
        self.assertIn("Wrong callout size", result["reason"])

    # ------------------------------------------------------------------
    # TEST K — Two holes same diameter → REJECT without review
    # ------------------------------------------------------------------
    def test_k_two_identical_diameter_holes_rejected_without_review(self):
        """
        Two holes sharing the same diameter are ambiguous.
        Without engineer-review, the callout must be REJECTED.
        """
        holes = [
            {"id": "A1", "type": "through_hole", "diameter": 8.0, "center_x": 20.0, "center_y": 20.0},
            {"id": "A2", "type": "through_hole", "diameter": 8.0, "center_x": 80.0, "center_y": 20.0},
        ]
        ev_path = _build_custom_evidence(holes, self.tmp_dir, "two_hole_evidence.json")
        validator = EvidenceValidator(ev_path)

        spec_json = _spec_with_callout("HOLE-A1", requires_engineer_review=False, nominal_size=8.0)
        result = validator.validate(spec_json)
        self.assertEqual(result["status"], "REJECT",
                         f"Two identical holes should REJECT: {result}")
        self.assertIn("AMBIGUOUS_FEATURE", result["reason"])

    # ------------------------------------------------------------------
    # TEST L — Two holes same diameter, engineer-review set → PASS
    # ------------------------------------------------------------------
    def test_l_two_identical_diameter_holes_with_review_passes(self):
        """
        Same two identical holes, but engineer-review is set → PASS.
        """
        holes = [
            {"id": "B1", "type": "through_hole", "diameter": 8.0, "center_x": 20.0, "center_y": 20.0},
            {"id": "B2", "type": "through_hole", "diameter": 8.0, "center_x": 80.0, "center_y": 20.0},
        ]
        ev_path = _build_custom_evidence(holes, self.tmp_dir, "two_hole_review_evidence.json")
        validator = EvidenceValidator(ev_path)

        spec_json = _spec_with_callout("HOLE-B1", requires_engineer_review=True, nominal_size=8.0)
        result = validator.validate(spec_json)
        self.assertEqual(result["status"], "PASS",
                         f"Ambiguous hole with review flag should PASS: {result}")


class TestEvidenceValidatorAdversarialQA(unittest.TestCase):
    """
    Adversarial QA tests: deliberately attempt to break the new validator.
    Key property: NO AMBIGUOUS GEOMETRY MAY BE SILENTLY TREATED AS RESOLVED.
    """

    def setUp(self):
        self.validator = EvidenceValidator(REFERENCE_SPEC_PATH)

    def test_adv_01_all_four_holes_no_review(self):
        """Referencing H2, H3, H4 without review also rejects (not just H1)."""
        for hole_id in ("HOLE-H2", "HOLE-H3", "HOLE-H4"):
            spec_json = _spec_with_callout(hole_id, requires_engineer_review=False)
            result = self.validator.validate(spec_json)
            self.assertEqual(result["status"], "REJECT",
                             f"{hole_id} without review should REJECT, got: {result}")
            self.assertIn("AMBIGUOUS_FEATURE", result["reason"])

    def test_adv_02_all_four_holes_with_review_pass(self):
        """Referencing any of H1-H4 WITH review passes."""
        for hole_id in ("HOLE-H1", "HOLE-H2", "HOLE-H3", "HOLE-H4"):
            spec_json = _spec_with_callout(hole_id, requires_engineer_review=True)
            result = self.validator.validate(spec_json)
            self.assertEqual(result["status"], "PASS",
                             f"{hole_id} with review should PASS, got: {result}")

    def test_adv_03_nonexistent_feature_with_review_still_rejects(self):
        """Even with review flag set, a nonexistent feature must be rejected."""
        spec_json = _spec_with_callout("HOLE-H99", requires_engineer_review=True)
        result = self.validator.validate(spec_json)
        self.assertEqual(result["status"], "REJECT")
        self.assertIn("Nonexistent feature", result["reason"])

    def test_adv_04_empty_callout_list_passes(self):
        """A DrawingSpec with no callouts must PASS the callout gates."""
        spec = {
            "metadata": {"version": "1.0", "part_name": "TestPart"},
            "title_block": {"revision": "A", "drawing_number": "DWG-T", "part_name": "TestPart"},
            "views": [{"view_id": "FRONT", "view_type": "orthographic",
                       "direction": [0, 0, 1], "required": True}],
            "dimensions": [{
                "dimension_id": "DIM-001",
                "dimension_type": "linear",
                "target_view": "FRONT",
                "source_reference": {"type": "semantic", "semantic": "OVERALL_BOUNDING_DIMENSION_X"},
                "expected_value": 120.0,
            }],
            "callouts": [],
            "validation_requirements": {
                "required_views": ["FRONT"],
                "required_title_block_fields": ["revision", "drawing_number", "part_name"],
            },
            "automation_metadata": {
                "generated_by": "test", "confidence_score": 1.0,
                "requires_engineer_review": False
            },
        }
        result = self.validator.validate(json.dumps(spec))
        self.assertEqual(result["status"], "PASS")

    def test_adv_05_position_hint_empty_dict_not_sufficient(self):
        """An empty position_hint dict should NOT be treated as sufficient disambiguation."""
        spec_json = _spec_with_callout(
            "HOLE-H1",
            requires_engineer_review=False,
            position_hint={}  # empty dict — falsy
        )
        result = self.validator.validate(spec_json)
        # Empty dict is falsy — should REJECT
        self.assertEqual(result["status"], "REJECT",
                         f"Empty position_hint should REJECT: {result}")

    def test_adv_06_ambiguous_hole_mode_rejects(self):
        """MockLLMProvider ambiguous_hole mode (backward compat alias) must REJECT."""
        llm = MockLLMProvider("ambiguous_hole")
        spec_json = llm.generate_drawingspec({}, {})
        result = self.validator.validate(spec_json)
        self.assertEqual(result["status"], "REJECT",
                         f"ambiguous_hole mode should REJECT: {result}")

    def test_adv_07_ambiguous_no_review_rejects(self):
        """MockLLMProvider ambiguous_no_review mode must REJECT."""
        llm = MockLLMProvider("ambiguous_no_review")
        spec_json = llm.generate_drawingspec({}, {})
        result = self.validator.validate(spec_json)
        self.assertEqual(result["status"], "REJECT")

    def test_adv_08_ambiguous_with_review_passes(self):
        """MockLLMProvider ambiguous_with_review mode must PASS."""
        llm = MockLLMProvider("ambiguous_with_review")
        spec_json = llm.generate_drawingspec({}, {})
        result = self.validator.validate(spec_json)
        self.assertEqual(result["status"], "PASS")

    def test_adv_09_is_geometrically_unique_introspection(self):
        """is_geometrically_unique() returns False for all 4 D=10 holes."""
        for hole_id in ("HOLE-H1", "HOLE-H2", "HOLE-H3", "HOLE-H4"):
            self.assertFalse(
                self.validator.is_geometrically_unique(hole_id),
                f"{hole_id} should NOT be geometrically unique"
            )

    def test_adv_10_get_hole_ids_returns_all_four(self):
        """get_hole_ids() must return all 4 known holes from reference spec."""
        ids = self.validator.get_hole_ids()
        self.assertIn("HOLE-H1", ids)
        self.assertIn("HOLE-H2", ids)
        self.assertIn("HOLE-H3", ids)
        self.assertIn("HOLE-H4", ids)

    def test_adv_11_nonexistent_is_not_unique(self):
        """is_geometrically_unique() returns False for a nonexistent feature."""
        self.assertFalse(self.validator.is_geometrically_unique("HOLE-H99"))

    def test_adv_12_wrong_dimension_still_rejects_after_fix(self):
        """Regression: wrong dimension still rejects even after spatial-uniqueness gate."""
        llm = MockLLMProvider("wrong_dimension")
        spec_json = llm.generate_drawingspec({}, {})
        result = self.validator.validate(spec_json)
        # wrong_dimension uses default requires_engineer_review=False, and
        # HOLE-H1 is ambiguous → may reject on spatial gate first.
        # Either way: REJECT.
        self.assertEqual(result["status"], "REJECT")

    def test_adv_13_no_callout_no_dimensions_passes(self):
        """A spec with no callouts and no dimensions passes all gates."""
        spec = {
            "metadata": {"version": "1.0", "part_name": "TestPart"},
            "title_block": {"revision": "A", "drawing_number": "DWG-T", "part_name": "TestPart"},
            "views": [],
            "dimensions": [],
            "callouts": [],
            "validation_requirements": {"required_views": [], "required_title_block_fields": []},
            "automation_metadata": {"generated_by": "test", "confidence_score": 1.0,
                                    "requires_engineer_review": False},
        }
        result = self.validator.validate(json.dumps(spec))
        self.assertEqual(result["status"], "PASS")


if __name__ == "__main__":
    unittest.main()

import json

class MockLLMProvider:
    def __init__(self, mode="valid_output"):
        """
        mode controls the mock LLM output.
        Supported modes:
        - valid_output            : Valid DrawingSpec; callout refs HOLE-H1 with
                                    requires_engineer_review: true (correct, since
                                    4 identical D=10 holes are ambiguous by diameter).
        - wrong_dimension         : DrawingSpec with length = 130 (wrong).
        - nonexistent_feature     : DrawingSpec calling HOLE-H99 (does not exist).
        - unsupported_tolerance   : DrawingSpec claiming ±0.1mm without review flag.
        - invalid_reference       : DrawingSpec using raw Edge99 reference.
        - valid_assumption        : DrawingSpec with explicit datum assumption + review flag.
        - ambiguous_hole          : HOLE-H1 callout without review flag (alias: ambiguous_no_review).
        - ambiguous_no_review     : HOLE-H1 callout, 4 identical holes, no review flag → REJECT.
        - ambiguous_with_review   : HOLE-H1 callout, review flag set → PASS (correct escalation).
        - unique_hole             : Hypothetical single D=12 hole (unique) → PASS without review.
        - malformed_json          : Returns invalid JSON → REJECT.
        """
        self.mode = mode

    def generate_drawingspec(self, context, request):
        if self.mode == "malformed_json":
            return "{ invalid json"

        spec = {
            "metadata": {
                "version": "1.0",
                "part_name": "A4_Prototype_Reference_Plate"
            },
            "title_block": {
                "revision": "B",
                "drawing_number": "DWG-A8-001",
                "part_name": "A4_Prototype_Reference_Plate"
            },
            "views": [
                {
                    "view_id": "FRONT",
                    "view_type": "orthographic",
                    "direction": [0.0, 0.0, 1.0],
                    "required": True
                }
            ],
            "dimensions": [
                {
                    "dimension_id": "DIM-001",
                    "dimension_type": "linear",
                    "target_view": "FRONT",
                    "source_reference": {
                        "type": "semantic",
                        "semantic": "OVERALL_BOUNDING_DIMENSION_X"
                    },
                    "expected_value": 120.0
                }
            ],
            "callouts": [
                {
                    "callout_id": "CALL-001",
                    "feature_id": "HOLE-H1",
                    "callout_type": "hole_diameter",
                    "target_view": "FRONT",
                    "nominal_size": 10.0,
                    "displayed_text": "4x \u00d810.0 THRU",
                    "automation_status": "PROVEN_IN_A5"
                }
            ],
            "validation_requirements": {
                "required_views": ["FRONT"],
                "required_title_block_fields": ["revision", "drawing_number", "part_name"]
            },
            "automation_metadata": {
                "generated_by": "mock_llm",
                "confidence_score": 0.95,
                "requires_engineer_review": False
            }
        }

        if self.mode == "wrong_dimension":
            spec["dimensions"][0]["expected_value"] = 130.0
            # Allow callout through Gate 2 so Gate 3 (dimension check) fires
            spec["callouts"][0]["requires_engineer_review"] = True

        if self.mode == "nonexistent_feature":
            spec["callouts"][0]["feature_id"] = "HOLE-H99"
            # Gate 1 (existence) fires before Gate 2; no change needed.

        if self.mode == "unsupported_tolerance":
            spec["dimensions"][0]["tolerance"] = {"type": "symmetric", "value": 0.1}
            # Allow callout through Gate 2 so Gate 4 (tolerance guard) fires
            spec["callouts"][0]["requires_engineer_review"] = True

        if self.mode == "invalid_reference":
            spec["dimensions"][0]["source_reference"] = {"type": "implementation", "value": "Edge99"}
            # Allow callout through Gate 2 so Gate 5 (topology reference guard) fires
            spec["callouts"][0]["requires_engineer_review"] = True

        if self.mode == "valid_assumption":
            spec["automation_metadata"]["requires_engineer_review"] = True
            spec["metadata"]["datum_assumption"] = "Assumed Datum A is bottom face"

        # valid_output: HOLE-H1 has 3 siblings at D=10 → ambiguous by diameter.
        # Correct LLM behaviour: flag for engineer review.
        if self.mode == "valid_output":
            spec["automation_metadata"]["requires_engineer_review"] = True

        # ambiguous_no_review / ambiguous_hole:
        # HOLE-H1 exists in evidence but has 3 diameter-siblings.
        # No engineer review flag → EvidenceValidator must REJECT.
        if self.mode in ("ambiguous_hole", "ambiguous_no_review"):
            spec["automation_metadata"]["requires_engineer_review"] = False

        # ambiguous_with_review:
        # HOLE-H1 exists and is ambiguous, but LLM correctly escalates.
        # EvidenceValidator must PASS.
        if self.mode == "ambiguous_with_review":
            spec["automation_metadata"]["requires_engineer_review"] = True

        # unique_hole:
        # Hypothetical single D=12 hole (not in reference spec, used only in
        # validator unit tests that build a custom evidence dict).
        # This mode generates a callout for HOLE-H99 to simulate the concept;
        # actual uniqueness tests use the EvidenceValidator directly with custom evidence.
        if self.mode == "unique_hole":
            # For the reference spec, use HOLE-H1 with review flag as a safe stand-in.
            spec["automation_metadata"]["requires_engineer_review"] = True

        return json.dumps(spec, indent=2)


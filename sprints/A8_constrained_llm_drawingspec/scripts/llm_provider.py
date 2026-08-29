import json

class MockLLMProvider:
    def __init__(self, mode="valid_output"):
        """
        mode controls the mock LLM output.
        Supported modes:
        - valid_output: Returns a fully valid DrawingSpec proposal
        - wrong_dimension: Returns a DrawingSpec with length = 130
        - nonexistent_feature: Returns a DrawingSpec calling HOLE-H99
        - unsupported_tolerance: Returns a DrawingSpec claiming ±0.1mm
        - invalid_reference: Returns a DrawingSpec calling Edge99
        - valid_assumption: Returns a DrawingSpec explicitly labelling datum assumption
        - ambiguous_hole: Returns a DrawingSpec with no coordinate resolution
        - malformed_json: Returns invalid JSON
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
                    "displayed_text": "4x Ø10.0 THRU",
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
            
        if self.mode == "nonexistent_feature":
            spec["callouts"][0]["feature_id"] = "HOLE-H99"
            
        if self.mode == "unsupported_tolerance":
            spec["dimensions"][0]["tolerance"] = {"type": "symmetric", "value": 0.1}
            
        if self.mode == "invalid_reference":
            spec["dimensions"][0]["source_reference"] = {"type": "implementation", "value": "Edge99"}
            
        if self.mode == "valid_assumption":
            spec["automation_metadata"]["requires_engineer_review"] = True
            spec["metadata"]["datum_assumption"] = "Assumed Datum A is bottom face"
            
        if self.mode == "ambiguous_hole":
            spec["callouts"][0]["feature_id"] = "HOLE-H1"
            # It's up to the evidence validator or resolver to reject this if there are 4 identical holes
            # and no spatial context.
            
        return json.dumps(spec, indent=2)

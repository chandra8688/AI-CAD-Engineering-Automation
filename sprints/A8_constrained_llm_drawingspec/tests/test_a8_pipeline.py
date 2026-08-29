import os
import sys
import json
import unittest

current_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(current_dir, "..", "scripts"))

from llm_provider import MockLLMProvider
from evidence_validator import EvidenceValidator

class TestA8Pipeline(unittest.TestCase):
    def setUp(self):
        self.evidence_path = os.path.abspath(os.path.join(current_dir, "..", "..", "A4_reference_drawing_workflow", "examples", "reference_part_spec.json"))
        self.validator = EvidenceValidator(self.evidence_path)
        
    def test_case_a_correct_request(self):
        llm = MockLLMProvider("valid_output")
        spec_json = llm.generate_drawingspec({}, {})
        res = self.validator.validate(spec_json)
        self.assertEqual(res["status"], "PASS")
        
    def test_case_b_wrong_dimension(self):
        llm = MockLLMProvider("wrong_dimension")
        spec_json = llm.generate_drawingspec({}, {})
        res = self.validator.validate(spec_json)
        self.assertEqual(res["status"], "REJECT")
        self.assertIn("130", res["reason"])
        
    def test_case_c_nonexistent_feature(self):
        llm = MockLLMProvider("nonexistent_feature")
        spec_json = llm.generate_drawingspec({}, {})
        res = self.validator.validate(spec_json)
        self.assertEqual(res["status"], "REJECT")
        self.assertIn("HOLE-H99", res["reason"])
        
    def test_case_d_unsupported_tolerance(self):
        llm = MockLLMProvider("unsupported_tolerance")
        spec_json = llm.generate_drawingspec({}, {})
        res = self.validator.validate(spec_json)
        self.assertEqual(res["status"], "REJECT")
        self.assertIn("Unsupported tolerance", res["reason"])
        
    def test_case_e_invalid_reference(self):
        llm = MockLLMProvider("invalid_reference")
        spec_json = llm.generate_drawingspec({}, {})
        res = self.validator.validate(spec_json)
        self.assertEqual(res["status"], "REJECT")
        self.assertIn("Raw implementation reference used", res["reason"])
        
    def test_case_f_valid_assumption(self):
        llm = MockLLMProvider("valid_assumption")
        spec_json = llm.generate_drawingspec({}, {})
        res = self.validator.validate(spec_json)
        self.assertEqual(res["status"], "PASS")

if __name__ == "__main__":
    unittest.main()

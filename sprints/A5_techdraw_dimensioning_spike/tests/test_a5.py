import os
import sys
import json
import unittest

class TestA5TechDrawDimensioning(unittest.TestCase):
    def setUp(self):
        self.base = os.path.dirname(os.path.abspath(__file__))
        self.examples_dir = os.path.join(self.base, "..", "examples")
        self.outputs_dir = os.path.join(self.base, "..", "outputs")
        self.reports_dir = os.path.join(self.base, "..", "reports")
        
    def test_01_dimension_spec_exists(self):
        p = os.path.join(self.examples_dir, "dimension_test_spec.json")
        self.assertTrue(os.path.exists(p))
        with open(p, "r") as f:
            spec = json.load(f)
        self.assertEqual(len(spec["dimensions"]), 4)
        
    def test_02_fcstd_outputs_exist(self):
        self.assertTrue(os.path.exists(os.path.join(self.outputs_dir, "a5_dimensioned_base.FCStd")))
        self.assertTrue(os.path.exists(os.path.join(self.outputs_dir, "a5_dimensioned_translated.FCStd")))
        self.assertTrue(os.path.exists(os.path.join(self.outputs_dir, "a5_dimensioned_param.FCStd")))
        
    def test_03_validation_results(self):
        p = os.path.join(self.reports_dir, "dimension_validation.json")
        self.assertTrue(os.path.exists(p))
        with open(p, "r") as f:
            val = json.load(f)
            
        self.assertEqual(val["overall_status"], "CONDITIONALLY RELIABLE")
        self.assertEqual(len(val["results"]), 3)
        
        # Check base model dimensions attached
        base_res = val["results"][0]
        self.assertEqual(base_res["experiment"], "Base Model")
        self.assertEqual(base_res["DIM-001"]["status"], "ATTACHED")
        self.assertEqual(base_res["DIM-002"]["status"], "ATTACHED")
        self.assertEqual(base_res["DIM-003"]["status"], "ATTACHED")
        self.assertEqual(base_res["DIM-004"]["status"], "ATTACHED")

        # Check parameter change logic (120 -> 150)
        param_res = val["results"][2]
        self.assertEqual(param_res["experiment"], "Parameter Changed Model")
        self.assertEqual(param_res["DIM-001"]["expected"], 150.0)

if __name__ == "__main__":
    unittest.main()

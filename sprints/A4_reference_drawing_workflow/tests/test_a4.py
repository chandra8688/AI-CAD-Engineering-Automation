import os
import sys
import json
import unittest

class TestA4Workflow(unittest.TestCase):
    def setUp(self):
        self.base = os.path.dirname(os.path.abspath(__file__))
        self.examples_dir = os.path.join(self.base, "..", "examples")
        self.outputs_dir = os.path.join(self.base, "..", "outputs")
        self.reports_dir = os.path.join(self.base, "..", "reports")
        
    def test_01_part_spec_exists(self):
        p = os.path.join(self.examples_dir, "reference_part_spec.json")
        self.assertTrue(os.path.exists(p))
        with open(p, "r") as f:
            spec = json.load(f)
        self.assertEqual(spec["metadata"]["part_name"], "A4_Prototype_Reference_Plate")
        
    def test_02_fcstd_exists(self):
        self.assertTrue(os.path.exists(os.path.join(self.outputs_dir, "reference_drawing.FCStd")))
        
    def test_03_step_exists(self):
        self.assertTrue(os.path.exists(os.path.join(self.outputs_dir, "reference_part.step")))
        
    def test_04_drawing_spec_exists(self):
        p = os.path.join(self.reports_dir, "reference_drawing_spec.json")
        self.assertTrue(os.path.exists(p))
        with open(p, "r") as f:
            spec = json.load(f)
        self.assertIn("dimensions", spec)
        self.assertIn("views", spec)
        self.assertIn("datum_assumptions", spec)
        
    def test_05_validation_results(self):
        p = os.path.join(self.reports_dir, "reference_drawing_validation.json")
        self.assertTrue(os.path.exists(p))
        with open(p, "r") as f:
            val = json.load(f)
        
        for res in val["results"]:
            if res["requirement"] != "Dimensions automated in TechDraw":
                self.assertEqual(res["status"], "PASS", f"Failed requirement: {res['requirement']}")
            else:
                self.assertEqual(res["status"], "NOT_AUTOMATED")
                
    def test_06_fact_vs_assumption_distinction(self):
        p = os.path.join(self.reports_dir, "reference_drawing_spec.json")
        with open(p, "r") as f:
            spec = json.load(f)
            
        dims = spec["dimensions"]
        for d in dims:
            self.assertEqual(d["nature"], "DETERMINISTIC")
            
        datums = spec["datum_assumptions"]
        self.assertTrue(len(datums) > 0)
        for d in datums:
            self.assertEqual(d["nature"], "PROTOTYPE_ENGINEERING_ASSUMPTION")

if __name__ == "__main__":
    unittest.main()

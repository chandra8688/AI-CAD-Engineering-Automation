import os
import sys
import json
import unittest

class TestA3Observations(unittest.TestCase):
    def setUp(self):
        base = os.path.dirname(os.path.abspath(__file__))
        self.reports_dir = os.path.join(base, "..", "reports")
        self.report_path = os.path.join(self.reports_dir, "manufacturing_observation_report.json")
        
        with open(self.report_path, "r") as f:
            self.report = json.load(f)
            
    def test_01_report_structure(self):
        self.assertIn("Part_A_Base.step", self.report)
        self.assertIn("Part_A_Rotated_Z90.step", self.report)
        
    def test_02_bounding_box_extraction(self):
        res = self.report["Part_A_Base.step"]
        part_geo = res["part_geometry"]
        bb = [o for o in part_geo if o["observation_type"] == "OVERALL_BOUNDING_DIMENSION"]
        self.assertEqual(len(bb), 1)
        self.assertIn("x_length", bb[0]["parameters"])
        
    def test_03_planar_grouping_thickness(self):
        res = self.report["Part_A_Base.step"]
        # Box is 100x50x10. We should find a thickness of 10.
        part_geo = res["part_geometry"]
        thick = [o for o in part_geo if o["observation_type"] == "MAJOR_THICKNESS_OBSERVATION"]
        self.assertGreaterEqual(len(thick), 1)
        # Check if 10 is in thicknesses
        found_10 = False
        for t in thick:
            if any(abs(th - 10.0) < 1e-4 for th in t["parameters"]["thicknesses_mm"]):
                found_10 = True
                break
        self.assertTrue(found_10, "Should detect a 10mm thickness between parallel planes")
        
    def test_04_orientation_robustness(self):
        res_base = self.report["Part_A_Base.step"]
        res_rot = self.report["Part_A_Rotated_Z90.step"]
        self.assertEqual(res_base["a2_candidates_processed"], res_rot["a2_candidates_processed"], "Rotation should not change feature count")
        
    def test_05_translation_robustness(self):
        res_base = self.report["Part_A_Base.step"]
        res_trans = self.report["Part_A_Translated.step"]
        self.assertEqual(res_base["a2_candidates_processed"], res_trans["a2_candidates_processed"], "Translation should not change feature count")

if __name__ == "__main__":
    unittest.main()

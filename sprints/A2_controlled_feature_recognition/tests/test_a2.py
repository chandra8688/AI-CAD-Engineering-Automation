import os
import sys
import json
import unittest

class TestA2Recognition(unittest.TestCase):
    def setUp(self):
        base = os.path.dirname(os.path.abspath(__file__))
        self.examples_dir = os.path.join(base, "..", "examples")
        self.reports_dir = os.path.join(base, "..", "reports")
        self.report_path = os.path.join(self.reports_dir, "feature_recognition_report.json")
        self.gt_path = os.path.join(self.examples_dir, "ground_truth.json")
        
        with open(self.report_path, "r") as f:
            self.report = json.load(f)
        with open(self.gt_path, "r") as f:
            self.gt = json.load(f)
            
    def test_01_ground_truth_exists(self):
        self.assertTrue(os.path.exists(self.gt_path))
        
    def test_02_step_models_exist(self):
        for part in ["Part_A.step", "Part_B.step", "Part_C.step"]:
            self.assertTrue(os.path.exists(os.path.join(self.examples_dir, part)))
            
    def test_03_json_report_valid(self):
        self.assertTrue(isinstance(self.report, dict))
        self.assertIn("metadata", self.report)
        self.assertIn("results", self.report)
        
    def test_04_retro_pad_processed(self):
        res = self.report["results"].get("RetroPad_DPad.step")
        self.assertIsNotNone(res)
        self.assertEqual(res["status"], "PASS")
        
    def test_05_part_a_through_holes(self):
        res = self.report["results"].get("Part_A.step")
        self.assertIsNotNone(res)
        feats = res.get("detected_features", [])
        th_count = sum(1 for f in feats if f["feature_type"] == "THROUGH_HOLE_CANDIDATE")
        self.assertEqual(th_count, 2, "Part A should have exactly 2 THROUGH_HOLE_CANDIDATEs")
        
    def test_06_part_b_boss_and_no_hole(self):
        res = self.report["results"].get("Part_B.step")
        self.assertIsNotNone(res)
        feats = res.get("detected_features", [])
        th_count = sum(1 for f in feats if f["feature_type"] == "THROUGH_HOLE_CANDIDATE")
        boss_count = sum(1 for f in feats if f["feature_type"] == "BOSS_CANDIDATE")
        self.assertEqual(th_count, 0, "Part B should NOT detect a through-hole")
        self.assertEqual(boss_count, 1, "Part B should detect 1 BOSS_CANDIDATE")
        
    def test_07_part_c_stepped_region(self):
        res = self.report["results"].get("Part_C.step")
        self.assertIsNotNone(res)
        feats = res.get("detected_features", [])
        step_count = sum(1 for f in feats if f["feature_type"] == "STEPPED_CYLINDRICAL_REGION_CANDIDATE")
        self.assertGreaterEqual(step_count, 1, "Part C should detect a stepped cylindrical region")
        
    def test_08_metrics_consistent(self):
        metrics = self.report["recognition_summary"]["metrics"]
        self.assertEqual(metrics["THROUGH_HOLE_CANDIDATE"]["TP"], 2)
        self.assertEqual(metrics["BOSS_CANDIDATE"]["TP"], 1)
        self.assertEqual(metrics["STEPPED_CYLINDRICAL_REGION_CANDIDATE"]["TP"], 1)
        
    def test_09_feature_traceable(self):
        res = self.report["results"].get("Part_A.step")
        feats = res.get("detected_features", [])
        for f in feats:
            self.assertIn("source_faces", f)
            self.assertGreaterEqual(len(f["source_faces"]), 1)
            self.assertIn("geometric_evidence", f)

if __name__ == "__main__":
    unittest.main()

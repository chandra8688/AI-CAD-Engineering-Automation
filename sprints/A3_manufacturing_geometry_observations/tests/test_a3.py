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
        part_geo = res["part_geometry"]
        thick = [o for o in part_geo if o["observation_type"] == "PARALLEL_PLANE_SEPARATION_OBSERVATION"]
        self.assertGreaterEqual(len(thick), 1)
        found_10 = False
        for t in thick:
            if any(abs(th - 10.0) < 1e-4 for th in t["parameters"]["thicknesses_mm"]):
                found_10 = True
                break
        self.assertTrue(found_10, "Should detect a 10mm thickness between parallel planes")
        
    def test_04_orientation_robustness(self):
        res_base = self.report["Part_A_Base.step"]
        res_rot = self.report["Part_A_Rotated_Z90.step"]
        
        def count_obs(res, ob_type):
            return sum(1 for o in res["part_geometry"] if o["observation_type"] == ob_type)
            
        self.assertEqual(count_obs(res_base, "THROUGH_HOLE_GEOMETRIC_OBSERVATION"), 2)
        self.assertEqual(count_obs(res_rot, "THROUGH_HOLE_GEOMETRIC_OBSERVATION"), 2)
        self.assertEqual(res_base["a2_candidates_processed"], res_rot["a2_candidates_processed"])
        
    def test_05_translation_robustness(self):
        res_base = self.report["Part_A_Base.step"]
        res_trans = self.report["Part_A_Translated.step"]
        self.assertEqual(res_base["a2_candidates_processed"], res_trans["a2_candidates_processed"])
        
    def test_06_numerical_hole_diameters(self):
        res = self.report["Part_A_Base.step"]
        holes = [o for o in res["part_geometry"] if o["observation_type"] == "THROUGH_HOLE_GEOMETRIC_OBSERVATION"]
        self.assertEqual(len(holes), 2)
        diams = sorted([h["parameters"]["diameter_mm"] for h in holes])
        # Part A has c1 (r=5 -> d=10) and c2 (r=8 -> d=16)
        self.assertAlmostEqual(diams[0], 10.0, places=4)
        self.assertAlmostEqual(diams[1], 16.0, places=4)
        
    def test_07_coaxial_and_equal_diameter_groups(self):
        # Part_A has two holes of different diameters, so no EQUAL_DIAMETER_GROUP should exist.
        res_a = self.report["Part_A_Base.step"]
        equal_diams = [o for o in res_a["part_geometry"] if o["observation_type"] == "EQUAL_DIAMETER_GROUP"]
        self.assertEqual(len(equal_diams), 0, "Part A has two different hole diameters, shouldn't have equal group")

        # Part_C is a stepped cylinder, so it should have a COAXIAL_GROUP and a STEPPED_DIAMETER_OBSERVATION
        res_c = self.report["Part_C.step"]
        coax_groups = [o for o in res_c["part_geometry"] if o["observation_type"] == "COAXIAL_GROUP"]
        self.assertEqual(len(coax_groups), 1, "Part C should have exactly 1 coaxial group")
        
        step_obs = [o for o in res_c["part_geometry"] if o["observation_type"] == "STEPPED_DIAMETER_OBSERVATION"]
        self.assertEqual(len(step_obs), 1, "Part C should have 1 STEPPED_DIAMETER_OBSERVATION")
        # Part_C has base cyl (r=20), step1 (r=10), step2 (r=5).
        radii = sorted(step_obs[0]["parameters"]["radii_mm"])
        self.assertAlmostEqual(radii[0], 5.0, places=4)
        self.assertAlmostEqual(radii[1], 10.0, places=4)
        self.assertAlmostEqual(radii[2], 20.0, places=4)

    def test_08_boss_observation(self):
        # Part_B has a boss.
        res = self.report["Part_B.step"]
        bosses = [o for o in res["part_geometry"] if o["observation_type"] == "BOSS_GEOMETRIC_OBSERVATION"]
        self.assertEqual(len(bosses), 1, "Part B should have exactly 1 BOSS_GEOMETRIC_OBSERVATION")
        boss_diam = bosses[0]["parameters"]["diameter_mm"]
        self.assertAlmostEqual(boss_diam, 30.0, places=4) # r=15, d=30
        
if __name__ == "__main__":
    unittest.main()

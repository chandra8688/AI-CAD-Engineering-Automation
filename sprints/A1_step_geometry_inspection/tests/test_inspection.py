import os
import sys
import json
import unittest

class TestA1Inspection(unittest.TestCase):
    def setUp(self):
        base = os.path.dirname(os.path.abspath(__file__))
        self.report_path = os.path.join(base, "..", "reports", "step_geometry_report.json")
        if not os.path.exists(self.report_path):
            self.fail(f"Report not found at {self.report_path}. Run inspect_geometry.py first.")
            
        with open(self.report_path, "r") as f:
            self.report = json.load(f)
            
    def test_01_json_valid(self):
        self.assertTrue(isinstance(self.report, dict))
        
    def test_02_top_level_sections(self):
        expected = ["metadata", "input_file", "FreeCAD_version", "object_summary", "global_geometry",
                    "solids", "faces", "edges", "vertices", "feature_candidates", "relationships", "validation_summary"]
        for section in expected:
            self.assertIn(section, self.report)
            
    def test_03_step_file_exists(self):
        self.assertTrue(os.path.exists(self.report["input_file"]))
        
    def test_04_shape_exists(self):
        summary = self.report["object_summary"]
        self.assertGreater(summary["document_objects"], 0)
        
    def test_05_at_least_one_solid(self):
        self.assertGreaterEqual(self.report["object_summary"]["solids"], 1)
        
    def test_06_global_volume_positive(self):
        self.assertGreater(self.report["global_geometry"]["volume_mm3"], 0)
        
    def test_07_bounding_box_valid(self):
        bb = self.report["global_geometry"]["bounding_box"]
        self.assertGreater(bb["x_length"], 0)
        self.assertGreater(bb["y_length"], 0)
        self.assertGreater(bb["z_length"], 0)
        
    def test_08_face_enumeration(self):
        self.assertEqual(len(self.report["faces"]), self.report["object_summary"]["faces"])
        
    def test_09_edge_enumeration(self):
        self.assertEqual(len(self.report["edges"]), self.report["object_summary"]["edges"])
        
    def test_10_vertex_enumeration(self):
        self.assertEqual(len(self.report["vertices"]), self.report["object_summary"]["vertices"])
        
    def test_11_surface_classification(self):
        faces = self.report["faces"]
        for face in faces:
            self.assertIn("surface_type", face)
            
    def test_12_cylindrical_faces_radius(self):
        for face in self.report["faces"]:
            if face["surface_type"] == "Cylinder":
                self.assertIn("radius_mm", face)

if __name__ == "__main__":
    unittest.main()

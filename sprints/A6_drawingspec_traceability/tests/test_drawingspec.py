import os
import sys
import json
import unittest
import subprocess

class TestDrawingSpec(unittest.TestCase):
    def setUp(self):
        self.base = os.path.dirname(os.path.abspath(__file__))
        self.examples_dir = os.path.join(self.base, "..", "examples")
        self.scripts_dir = os.path.join(self.base, "..", "scripts")
        self.reports_dir = os.path.join(self.base, "..", "reports")
        self.valid_spec = os.path.join(self.examples_dir, "reference_drawing_spec_v2.json")
        
    def test_01_valid_spec_loads(self):
        self.assertTrue(os.path.exists(self.valid_spec))
        with open(self.valid_spec, 'r') as f:
            spec = json.load(f)
        self.assertEqual(spec["metadata"]["spec_version"], "1.0")
        
    def test_02_schema_validates(self):
        script = os.path.join(self.scripts_dir, "validate_schema.py")
        res = subprocess.run([sys.executable, script, self.valid_spec], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, f"Schema validation failed: {res.stdout}")
        
    def test_03_traceability_validates(self):
        script = os.path.join(self.scripts_dir, "validate_traceability.py")
        report = os.path.join(self.reports_dir, "drawingspec_validation.json")
        res = subprocess.run([sys.executable, script, self.valid_spec, report], capture_output=True, text=True)
        self.assertEqual(res.returncode, 0, f"Traceability validation failed: {res.stdout}")
        
    def test_04_invalid_schema_rejected(self):
        # Create an invalid temp spec
        with open(self.valid_spec, 'r') as f:
            spec = json.load(f)
        
        # Corrupt the spec
        del spec["metadata"]
        
        temp_path = os.path.join(self.examples_dir, "temp_invalid.json")
        with open(temp_path, "w") as f:
            json.dump(spec, f)
            
        script = os.path.join(self.scripts_dir, "validate_schema.py")
        res = subprocess.run([sys.executable, script, temp_path], capture_output=True, text=True)
        self.assertNotEqual(res.returncode, 0, "Invalid schema should fail validation")
        self.assertIn("Missing required top-level key: metadata", res.stdout)
        
        os.remove(temp_path)
        
    def test_05_invalid_automation_status_rejected(self):
        with open(self.valid_spec, 'r') as f:
            spec = json.load(f)
            
        spec["dimensions"][0]["automation_status"] = "HALLUCINATED_AI_GUESS"
        
        temp_path = os.path.join(self.examples_dir, "temp_invalid2.json")
        with open(temp_path, "w") as f:
            json.dump(spec, f)
            
        script = os.path.join(self.scripts_dir, "validate_schema.py")
        res = subprocess.run([sys.executable, script, temp_path], capture_output=True, text=True)
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("invalid automation_status", res.stdout)
        
        os.remove(temp_path)
        
    def test_06_unresolved_implementation_reference(self):
        with open(self.valid_spec, 'r') as f:
            spec = json.load(f)
            
        # The pocket length is specifically explicitly marked UNRESOLVED in implementation reference
        pocket_dim = [d for d in spec["dimensions"] if d["dimension_type"] == "pocket_length"][0]
        self.assertEqual(pocket_dim["source_reference"]["implementation_reference"], "UNRESOLVED")
        self.assertEqual(pocket_dim["automation_status"], "NOT_AUTOMATED")
        # Semantic ID still remains intact and preserved for engineering definition
        self.assertEqual(pocket_dim["source_reference"]["semantic"], "POCKET_BOUNDING_X")

if __name__ == "__main__":
    unittest.main()

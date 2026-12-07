import os
import sys
import json
import unittest
import subprocess
import shutil

class TestA7Renderer(unittest.TestCase):
    def setUp(self):
        self.base = os.path.dirname(os.path.abspath(__file__))
        self.examples_dir = os.path.join(self.base, "..", "examples")
        os.makedirs(self.examples_dir, exist_ok=True)
        self.scripts_dir = os.path.join(self.base, "..", "scripts")
        self.outputs_dir = os.path.join(self.base, "..", "outputs")
        self.reports_dir = os.path.join(self.base, "..", "reports")
        
        self.spec_v2 = os.path.abspath(os.path.join(self.base, "..", "..", "A6_drawingspec_traceability", "examples", "reference_drawing_spec_v2.json"))
        self.ref_fcstd = os.path.abspath(os.path.join(self.base, "..", "..", "A4_reference_drawing_workflow", "outputs", "reference_drawing.FCStd"))
        self.param_fcstd = os.path.abspath(os.path.join(self.base, "..", "..", "A5_techdraw_dimensioning_spike", "outputs", "a5_dimensioned_param.FCStd"))
        
        self.renderer_script = os.path.join(self.scripts_dir, "renderer.py")
        
        self.python_exe = sys.executable
        # Try to find FreeCAD python if possible, otherwise use sys.executable
        freepath = r"C:\Users\Chandra Shekar\AppData\Local\Programs\FreeCAD\bin\python.exe"
        if os.path.exists(freepath):
            self.python_exe = freepath
            
    def run_renderer(self, spec_path, in_fcstd, out_fcstd, out_report):
        cmd = [self.python_exe, self.renderer_script, spec_path, in_fcstd, out_fcstd, out_report]
        return subprocess.run(cmd, capture_output=True, text=True)

    def test_01_reference_rendering(self):
        out_fcstd = os.path.join(self.outputs_dir, "a7_rendered_reference.FCStd")
        out_report = os.path.join(self.reports_dir, "render_validation.json")
        
        res = self.run_renderer(self.spec_v2, self.ref_fcstd, out_fcstd, out_report)
        self.assertEqual(res.returncode, 0, f"Renderer failed: {res.stdout}\n{res.stderr}")
        
        self.assertTrue(os.path.exists(out_fcstd))
        self.assertTrue(os.path.exists(out_report))
        
        with open(out_report, 'r') as f:
            val = json.load(f)
            
        results = val["render_validation"]
        
        # Check views
        front = [r for r in results if r["requirement_id"] == "VIEW_FRONT"][0]
        self.assertEqual(front["status"], "PASS")
        
        # Check dimensions
        dim1 = [r for r in results if r["requirement_id"] == "DIM-001"][0]
        # A10: dimensions are bound to projected 2D geometry and measured numerically
        self.assertEqual(dim1["status"], "VERIFIED")
        self.assertAlmostEqual(dim1["measured_value"], 120.0, places=3)
        self.assertIn("implementation_reference", dim1)
        
        # Check safe fail for pockets
        dim4 = [r for r in results if r["requirement_id"] == "DIM-004"][0]
        self.assertEqual(dim4["status"], "UNRESOLVED")
        
    def test_02_negative_test(self):
        # Create a spec that references a non-existent hole
        with open(self.spec_v2, 'r') as f:
            spec = json.load(f)
            
        spec["callouts"].append({
            "callout_id": "CALL-999",
            "feature_id": "HOLE-NONEXISTENT",
            "callout_type": "hole_diameter",
            "nominal_size": 10.0,
            "target_view": "FRONT",
            "displayed_text": "Nonexistent Hole",
            "automation_status": "PROVEN_IN_A5"
        })
        
        temp_spec = os.path.join(self.examples_dir, "temp_negative_spec.json")
        with open(temp_spec, 'w') as f:
            json.dump(spec, f)
            
        out_fcstd = os.path.join(self.outputs_dir, "a7_negative_test.FCStd")
        out_report = os.path.join(self.reports_dir, "negative_render_validation.json")
        
        res = self.run_renderer(temp_spec, self.ref_fcstd, out_fcstd, out_report)
        self.assertEqual(res.returncode, 0)
        
        with open(out_report, 'r') as f:
            val = json.load(f)
            
        results = val["render_validation"]
        call999 = [r for r in results if r["requirement_id"] == "CALL-999"][0]
        self.assertEqual(call999["status"], "UNRESOLVED")
        self.assertEqual(call999["observed"], "Feature ref 'HOLE-NONEXISTENT' unresolved")
        
        os.remove(temp_spec)
        
    def test_03_parameter_change(self):
        # Use the A5 parameterized file where length = 150
        out_fcstd = os.path.join(self.outputs_dir, "a7_param_test.FCStd")
        out_report = os.path.join(self.reports_dir, "param_render_validation.json")
        
        res = self.run_renderer(self.spec_v2, self.param_fcstd, out_fcstd, out_report)
        self.assertEqual(res.returncode, 0)
        
        with open(out_report, 'r') as f:
            val = json.load(f)
            
        # Implementation reference should still be found, even though vertices might have moved
        results = val["render_validation"]
        dim1 = [r for r in results if r["requirement_id"] == "DIM-001"][0]
        # The part is now 150 mm long but the spec still says 120: the renderer must
        # attach the dimension and flag the numeric mismatch instead of passing it.
        self.assertEqual(dim1["status"], "MISMATCH")
        self.assertAlmostEqual(dim1["measured_value"], 150.0, places=3)
        self.assertIn("implementation_reference", dim1)
        self.assertEqual(len(dim1["implementation_reference"]), 2)

if __name__ == "__main__":
    unittest.main()

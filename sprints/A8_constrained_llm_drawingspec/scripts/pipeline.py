import os
import sys
import json
import subprocess

# Add A7 and A8 to path
current_dir = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(current_dir, "..", "..", "A7_deterministic_renderer", "scripts"))

from llm_provider import MockLLMProvider
from evidence_validator import EvidenceValidator
from renderer import DeterministicRenderer

class A8Pipeline:
    def __init__(self, mode="valid_output"):
        self.mode = mode
        self.evidence_path = os.path.abspath(os.path.join(current_dir, "..", "..", "A4_reference_drawing_workflow", "examples", "reference_part_spec.json"))
        self.request_path = os.path.abspath(os.path.join(current_dir, "..", "examples", "engineering_request.json"))
        self.fcstd_in_path = os.path.abspath(os.path.join(current_dir, "..", "..", "A4_reference_drawing_workflow", "outputs", "reference_drawing.FCStd"))
        self.fcstd_out_path = os.path.abspath(os.path.join(current_dir, "..", "outputs", "a8_ai_rendered_reference.FCStd"))
        
        self.json_out_path = os.path.abspath(os.path.join(current_dir, "..", "outputs", "a8_ai_generated_Drawingspec.json"))
        self.validation_out_path = os.path.abspath(os.path.join(current_dir, "..", "reports", "a8_end_to_end_validation.json"))
        
        self.llm = MockLLMProvider(self.mode)
        self.validator = EvidenceValidator(self.evidence_path)
        
    def execute(self):
        print(f"Starting A8 Pipeline in mode: {self.mode}")
        
        # 1. Load contexts
        with open(self.evidence_path, 'r') as f:
            evidence = json.load(f)
        with open(self.request_path, 'r') as f:
            request = json.load(f)
            
        # 2. Invoke LLM
        print("Invoking constrained LLM...")
        spec_json = self.llm.generate_drawingspec(evidence, request)
        
        # 3. Evidence Consistency Validation
        print("Running Deterministic Evidence Validator...")
        val_res = self.validator.validate(spec_json)
        
        if val_res["status"] != "PASS":
            print(f"PIPELINE BLOCKED: AI Proposal Rejected. Reason: {val_res['reason']}")
            return False, val_res
            
        print("AI Proposal Approved by Deterministic Validator.")
        
        # 4. Save Spec
        with open(self.json_out_path, 'w') as f:
            f.write(spec_json)
            
        # 5. Invoke A7 Renderer
        print("Invoking Deterministic FreeCAD Renderer...")
        r = DeterministicRenderer(self.json_out_path, self.fcstd_in_path, self.fcstd_out_path, self.validation_out_path)
        r.execute()
        
        print("PIPELINE SUCCESS: Generated a8_ai_rendered_reference.FCStd")
        return True, {"status": "SUCCESS"}
        
if __name__ == "__main__":
    import sys
    mode = sys.argv[1] if len(sys.argv) > 1 else "valid_output"
    p = A8Pipeline(mode)
    p.execute()

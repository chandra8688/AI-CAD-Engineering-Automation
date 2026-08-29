import json

class EvidenceValidator:
    def __init__(self, evidence_path):
        with open(evidence_path, 'r') as f:
            self.evidence = json.load(f)
            
    def validate(self, spec_json):
        try:
            spec = json.loads(spec_json)
        except Exception:
            return {"status": "REJECT", "reason": "Malformed JSON"}
            
        validation_results = []
        
        # 1. Feature Existence Check
        evidence_holes = self.evidence.get("geometry", {}).get("features", {}).get("holes", [])
        evidence_feature_ids = [f"HOLE-{h['id']}" for h in evidence_holes]
        
        for callout in spec.get("callouts", []):
            fid = callout.get("feature_id")
            if not fid:
                continue
            if fid not in evidence_feature_ids:
                return {"status": "REJECT", "reason": f"Nonexistent feature: {fid}"}
                
        # 2. Dimension Consistency Check
        # We check the overall dimensions against evidence
        expected_len = self.evidence.get("geometry", {}).get("overall", {}).get("length_x")
        expected_width = self.evidence.get("geometry", {}).get("overall", {}).get("width_y")
        expected_thick = self.evidence.get("geometry", {}).get("overall", {}).get("thickness_z")
        
        for dim in spec.get("dimensions", []):
            sem = dim.get("source_reference", {}).get("semantic")
            val = dim.get("expected_value")
            
            if sem == "OVERALL_BOUNDING_DIMENSION_X" and val != expected_len:
                return {"status": "REJECT", "reason": f"Wrong dimension {sem}: {val} != {expected_len}"}
            if sem == "OVERALL_BOUNDING_DIMENSION_Y" and val != expected_width:
                return {"status": "REJECT", "reason": f"Wrong dimension {sem}: {val} != {expected_width}"}
            if sem == "OVERALL_BOUNDING_DIMENSION_Z" and val != expected_thick:
                return {"status": "REJECT", "reason": f"Wrong dimension {sem}: {val} != {expected_thick}"}
                
            # Assumption Guard
            if "tolerance" in dim and dim["tolerance"]:
                # The evidence does not provide tolerances for bounding boxes right now
                if not spec.get("automation_metadata", {}).get("requires_engineer_review"):
                    return {"status": "REJECT", "reason": "Unsupported tolerance claimed without engineer review flag"}
                    
            if dim.get("source_reference", {}).get("type") == "implementation":
                return {"status": "REJECT", "reason": f"Raw implementation reference used in {sem}"}
                
        # 3. Valid Assumption Guard Check
        if spec.get("automation_metadata", {}).get("requires_engineer_review"):
            # If the LLM correctly flags that it made an assumption, this is a PASS
            pass
            
        return {"status": "PASS", "reason": "Evidence consistent"}

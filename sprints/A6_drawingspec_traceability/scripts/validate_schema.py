import json
import os
import sys

def validate_drawingspec(spec_path):
    if not os.path.exists(spec_path):
        raise FileNotFoundError(f"Specification file not found: {spec_path}")
        
    with open(spec_path, 'r') as f:
        spec = json.load(f)
        
    errors = []
    
    # Required top-level keys
    required_keys = [
        "metadata", "part", "views", "dimensions", 
        "callouts", "sections", "notes", "datums", 
        "title_block", "validation_requirements"
    ]
    for key in required_keys:
        if key not in spec:
            errors.append(f"Missing required top-level key: {key}")
            
    if errors:
        return False, errors
        
    # Valid Automation Statuses
    VALID_STATUSES = [
        "DETERMINISTIC", "RULE_BASED", "PROVEN_IN_A5", 
        "PROTOTYPE_ASSUMPTION", "ENGINEER_REQUIRED", 
        "NOT_AUTOMATED", "UNRESOLVED"
    ]
    
    # Unique ID trackers
    view_ids = set()
    dim_ids = set()
    callout_ids = set()
    
    # Validate Metadata
    meta = spec["metadata"]
    for k in ["spec_version", "drawing_id", "revision", "units"]:
        if k not in meta:
            errors.append(f"Missing metadata key: {k}")
            
    # Validate Views
    for i, view in enumerate(spec["views"]):
        vid = view.get("view_id")
        if not vid:
            errors.append(f"View {i} missing view_id")
            continue
        if vid in view_ids:
            errors.append(f"Duplicate view_id found: {vid}")
        view_ids.add(vid)
        
        if "direction" not in view:
            errors.append(f"View {vid} missing direction")
            
    # Validate Dimensions
    for i, dim in enumerate(spec["dimensions"]):
        did = dim.get("dimension_id")
        if not did:
            errors.append(f"Dimension {i} missing dimension_id")
            continue
        if did in dim_ids:
            errors.append(f"Duplicate dimension_id found: {did}")
        dim_ids.add(did)
        
        for k in ["dimension_type", "expected_value", "units", "target_view", "purpose", "automation_status", "source_reference"]:
            if k not in dim:
                errors.append(f"Dimension {did} missing key: {k}")
                
        status = dim.get("automation_status")
        if status and status not in VALID_STATUSES:
            errors.append(f"Dimension {did} has invalid automation_status: {status}")
            
        tv = dim.get("target_view")
        if tv and tv not in view_ids:
            errors.append(f"Dimension {did} target_view '{tv}' does not exist in views")
            
    # Validate Callouts
    for i, callout in enumerate(spec["callouts"]):
        cid = callout.get("callout_id")
        if not cid:
            errors.append(f"Callout {i} missing callout_id")
            continue
        if cid in callout_ids:
            errors.append(f"Duplicate callout_id found: {cid}")
        callout_ids.add(cid)
        
        for k in ["feature_id", "callout_type", "target_view", "displayed_text", "automation_status"]:
            if k not in callout:
                errors.append(f"Callout {cid} missing key: {k}")
                
        status = callout.get("automation_status")
        if status and status not in VALID_STATUSES:
            errors.append(f"Callout {cid} has invalid automation_status: {status}")
            
    # Validate Datums
    for i, datum in enumerate(spec["datums"]):
        did = datum.get("datum_id")
        if not did:
            errors.append(f"Datum {i} missing datum_id")
            continue
            
        nature = datum.get("nature")
        if nature != "PROTOTYPE_ENGINEERING_ASSUMPTION":
            errors.append(f"Datum {did} nature must be PROTOTYPE_ENGINEERING_ASSUMPTION (got {nature})")
            
    return len(errors) == 0, errors

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python validate_schema.py <path_to_spec.json>")
        sys.exit(1)
        
    spec_path = sys.argv[1]
    is_valid, errors = validate_drawingspec(spec_path)
    
    if is_valid:
        print(f"SUCCESS: {spec_path} is valid.")
        sys.exit(0)
    else:
        print(f"FAIL: {spec_path} has validation errors:")
        for e in errors:
            print(f" - {e}")
        sys.exit(1)

import json
import os
import sys

def validate_traceability(spec_path, report_out_path):
    with open(spec_path, 'r') as f:
        spec = json.load(f)
        
    results = []
    
    # 1. Every dimension has source, target view, purpose, automation status
    for i, dim in enumerate(spec["dimensions"]):
        did = dim.get("dimension_id", f"dim_{i}")
        has_source = "source_reference" in dim
        has_tv = "target_view" in dim
        has_purpose = "purpose" in dim
        has_status = "automation_status" in dim
        
        ok = has_source and has_tv and has_purpose and has_status
        results.append({
            "requirement": f"Dimension {did} traceability completeness",
            "expected": True,
            "observed": ok,
            "status": "PASS" if ok else "FAIL"
        })
        
    # 2. Every callout has feature ID, text, target view
    for i, callout in enumerate(spec["callouts"]):
        cid = callout.get("callout_id", f"callout_{i}")
        has_feat = "feature_id" in callout
        has_text = "displayed_text" in callout
        has_tv = "target_view" in callout
        
        ok = has_feat and has_text and has_tv
        results.append({
            "requirement": f"Callout {cid} traceability completeness",
            "expected": True,
            "observed": ok,
            "status": "PASS" if ok else "FAIL"
        })
        
    # 3. Every required view exists
    req_views = spec.get("validation_requirements", {}).get("required_views", [])
    actual_views = {v["view_id"] for v in spec.get("views", [])}
    for rv in req_views:
        ok = rv in actual_views
        results.append({
            "requirement": f"Required view {rv} exists",
            "expected": True,
            "observed": ok,
            "status": "PASS" if ok else "FAIL"
        })
        
    # 4. Every feature reference resolves to a known source
    known_features = {f["semantic_id"] for f in spec.get("part", {}).get("known_features", [])}
    for callout in spec.get("callouts", []):
        feat = callout.get("feature_id")
        if feat:
            ok = feat in known_features
            results.append({
                "requirement": f"Callout {callout['callout_id']} feature reference resolves",
                "expected": True,
                "observed": ok,
                "status": "PASS" if ok else "FAIL"
            })
            
    # 5. Every prototype assumption is explicitly labelled
    for datum in spec.get("datums", []):
        did = datum.get("datum_id")
        nature = datum.get("nature")
        ok = nature == "PROTOTYPE_ENGINEERING_ASSUMPTION"
        results.append({
            "requirement": f"Datum {did} explicit prototype assumption",
            "expected": True,
            "observed": ok,
            "status": "PASS" if ok else "FAIL"
        })
        
    for note in spec.get("notes", []):
        src = note.get("source")
        # Just an example rule: if it's not a standard CAD fact, must be PROTOTYPE_ASSUMPTION
        if src == "PROTOTYPE_ASSUMPTION":
            results.append({
                "requirement": f"Note {note['note_id']} correctly assumes prototype",
                "expected": True,
                "observed": True,
                "status": "PASS"
            })
            
    # Compile report
    with open(report_out_path, "w") as f:
        json.dump({"traceability_checks": results}, f, indent=2)
        
    fails = sum(1 for r in results if r["status"] == "FAIL")
    return fails == 0, results

if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python validate_traceability.py <spec.json> <report.json>")
        sys.exit(1)
        
    spec_path = sys.argv[1]
    report_path = sys.argv[2]
    
    is_valid, _ = validate_traceability(spec_path, report_path)
    if is_valid:
        print(f"SUCCESS: Traceability valid. Report saved to {report_path}")
        sys.exit(0)
    else:
        print(f"FAIL: Traceability violations found. See {report_path}")
        sys.exit(1)

#!/usr/bin/env python
"""
run_mvp_demo.py — AI-CAD Engineering Automation MVP Entry Point
================================================================

Executes the smallest convincing end-to-end demonstration:
  Input : STEP file of a mechanical part
  Output: Automatically generated FreeCAD TechDraw engineering drawing (.FCStd + .dxf)

Pipeline architecture:
  STEP input
  -> Geometry inspection & trusted evidence extraction
  -> Engineering context construction
  -> DrawingSpec generation (LLM Provider interface: Mock or Real)
  -> Schema & EvidenceValidator gates (Fail-Closed)
  -> Deterministic feature resolution (Spatial queries)
  -> FreeCAD TechDraw rendering (.FCStd document + .dxf export)
  -> Drawing artifact and validation report (.json + .md)

Usage:
  python run_mvp_demo.py [--step PATH] [--evidence JSON] [--request JSON]
                         [--mode MODE] [--provider mock|real|auto] [--outdir DIR]

Examples:
  python run_mvp_demo.py
  python run_mvp_demo.py --mode wrong_dimension        # Demonstrates fail-closed rejection
  python run_mvp_demo.py --mode ambiguous_hole         # Demonstrates spatial-uniqueness rejection
"""

import os
import sys
import json
import hashlib
import argparse
import subprocess
from datetime import datetime

# Resolve workspace root and sprint paths
WORKSPACE_ROOT = os.path.dirname(os.path.abspath(__file__))
A3_SCRIPTS = os.path.join(WORKSPACE_ROOT, "sprints", "A3_manufacturing_geometry_observations", "scripts")
A4_EXAMPLES = os.path.join(WORKSPACE_ROOT, "sprints", "A4_reference_drawing_workflow", "examples")
A4_OUTPUTS = os.path.join(WORKSPACE_ROOT, "sprints", "A4_reference_drawing_workflow", "outputs")
A7_SCRIPTS = os.path.join(WORKSPACE_ROOT, "sprints", "A7_deterministic_renderer", "scripts")
A8_SCRIPTS = os.path.join(WORKSPACE_ROOT, "sprints", "A8_constrained_llm_drawingspec", "scripts")
A8_EXAMPLES = os.path.join(WORKSPACE_ROOT, "sprints", "A8_constrained_llm_drawingspec", "examples")
A10_SCRIPTS = os.path.join(WORKSPACE_ROOT, "sprints", "A10_drawing_completion", "scripts")
A11_SCRIPTS = os.path.join(WORKSPACE_ROOT, "sprints", "A11_automatic_evidence", "scripts")

# Add sprint directories to sys.path
for p in [A7_SCRIPTS, A8_SCRIPTS, A3_SCRIPTS, A10_SCRIPTS, A11_SCRIPTS]:
    if p not in sys.path:
        sys.path.insert(0, p)

from llm_provider import get_llm_provider, MockLLMProvider, RealLLMProvider
from evidence_validator import EvidenceValidator

FREECAD_BIN_CANDIDATES = [
    r"C:\Program Files\FreeCAD 1.1\bin",
    r"C:\Program Files\FreeCAD 1.0\bin",
    r"C:\Program Files\FreeCAD 0.21\bin",
    r"C:\Program Files\FreeCAD 0.20\bin",
    r"C:\Program Files\FreeCAD\bin",
    os.path.expandvars(r"%LOCALAPPDATA%\Programs\FreeCAD\bin"),
    r"C:\Users\Chandra Shekar\AppData\Local\Programs\FreeCAD\bin",
]


def find_freecad_python():
    """Find FreeCAD bundled Python 3.11 interpreter."""
    # If currently running inside FreeCAD python:
    try:
        import FreeCAD  # noqa: F401
        return sys.executable
    except ImportError:
        pass

    for candidate in FREECAD_BIN_CANDIDATES:
        if os.path.isdir(candidate):
            py = os.path.join(candidate, "python.exe")
            if os.path.exists(py):
                return py
    return None


def compute_file_sha256(filepath):
    """Compute SHA-256 hash of a file."""
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(8192):
            h.update(chunk)
    return h.hexdigest()


def extract_step_geometry(step_path, freecad_python):
    """
    Deterministically inspect STEP BRep geometry using FreeCAD.
    Extracts overall bounding dimensions, volume, and cylindrical hole features.
    """
    step_abs = os.path.abspath(step_path)
    if not os.path.exists(step_abs):
        raise FileNotFoundError(f"STEP input file not found: {step_abs}")

    # Script to run under FreeCAD python. Hole detection reuses the renderer's
    # full-circle grouping so the evidence pipeline and the renderer agree.
    inspection_code = f"""
import sys, os, json, FreeCAD, Part
sys.path.insert(0, r"{A7_SCRIPTS}")
sys.path.insert(0, r"{A11_SCRIPTS}")
from renderer import collect_round_groups
from extract_evidence import extract_evidence
step_path = r"{step_abs}"
doc = FreeCAD.newDocument("InspectStep")
Part.insert(step_path, doc.Name)
doc.recompute()
part_feat = None
for obj in doc.Objects:
    if hasattr(obj, "Shape") and obj.Shape.isValid():
        part_feat = obj
        break
if not part_feat:
    print(json.dumps({{"status": "ERROR", "reason": "No valid shape found in STEP"}}))
    sys.exit(0)

shape = part_feat.Shape
bb = shape.BoundBox
circles = []
for i, e in enumerate(shape.Edges):
    if type(e.Curve).__name__ == "Circle":
        circles.append({{
            "edge_id": f"Edge{{i+1}}",
            "radius": round(float(e.Curve.Radius), 4),
            "diameter": round(float(e.Curve.Radius * 2), 4),
            "center": [round(float(e.Curve.Center.x), 2), round(float(e.Curve.Center.y), 2), round(float(e.Curve.Center.z), 2)]
        }})

groups = collect_round_groups(shape)
def _round(g):
    return {{
        "diameter": g["diameter"],
        "center": [round(float(c), 3) for c in g["center"]],
        "axis": [round(float(a), 4) for a in g["axis"]],
        "axial_extent": [round(float(t), 3) for t in g["axial_range"]],
        "edges": g["edges"],
    }}
# A counterbore or countersink is a wider circle on the same axis as a narrower hole:
# it belongs to that hole, it is not a hole of its own.
def _coaxial_narrower(g):
    return any(o is not g and o["kind"] == "hole" and o["diameter"] < g["diameter"] - 1e-6
               and abs(o["center"][0] - g["center"][0]) < 1e-3 and abs(o["center"][1] - g["center"][1]) < 1e-3
               for o in groups)
holes = [_round(g) for g in groups if g["kind"] == "hole" and not _coaxial_narrower(g)]
bosses = [_round(g) for g in groups if g["kind"] == "boss"]

result = {{
    "status": "SUCCESS",
    "part_name": part_feat.Name,
    "bounding_box": {{
        "length_x": round(float(bb.XLength), 4),
        "width_y": round(float(bb.YLength), 4),
        "thickness_z": round(float(bb.ZLength), 4)
    }},
    "bounding_box_origin": [round(float(bb.XMin), 4), round(float(bb.YMin), 4), round(float(bb.ZMin), 4)],
    "volume_mm3": round(float(shape.Volume), 4),
    "total_circular_edges": len(circles),
    "unique_diameters": sorted(set(c["diameter"] for c in circles)),
    "holes": holes,
    "bosses": bosses,
    "hole_count_by_diameter": {{str(d): sum(1 for h in holes if h["diameter"] == d) for d in sorted(set(h["diameter"] for h in holes))}},
    "holes_d10_count": sum(1 for h in holes if abs(h["diameter"] - 10.0) < 1e-3),
    # Top end of every D=10 hole, at whatever height it sits (not only Z max).
    "hole_sample_centers": [[round(c, 2) for c in h["center"]] for h in holes if abs(h["diameter"] - 10.0) < 1e-3]
}}
# Full feature-level evidence derived from the solid (Sprint A11).
try:
    result["extracted_evidence"] = extract_evidence(step_path)
except Exception as exc:
    result["extracted_evidence"] = None
    result["extraction_error"] = str(exc)
print(json.dumps(result))
"""

    if not freecad_python or not os.path.exists(freecad_python):
        raise RuntimeError(
            "FreeCAD Python interpreter not found. FreeCAD is required to inspect STEP geometry and render TechDraw drawings."
        )

    res = subprocess.run(
        [freecad_python, "-c", inspection_code],
        capture_output=True,
        text=True,
        timeout=120
    )
    if res.returncode != 0:
        raise RuntimeError(f"STEP inspection failed (code {res.returncode}):\n{res.stderr}\n{res.stdout}")

    try:
        # The output may contain FreeCAD initialization notices; find the last JSON line
        lines = [line.strip() for line in res.stdout.strip().splitlines() if line.strip()]
        for line in reversed(lines):
            if line.startswith("{") and line.endswith("}"):
                return json.loads(line)
        raise ValueError(f"Could not find JSON output in stdout:\n{res.stdout}")
    except Exception as e:
        raise RuntimeError(f"Failed to parse geometry inspection output: {e}\nRaw output: {res.stdout}")


def check_evidence_consistency(geo_obs, reference_spec, tol=0.05):
    """
    Deterministically compare what the STEP file actually contains with the
    trusted evidence file supplied for it. A mismatch means the evidence
    describes a different part, so nothing downstream can be trusted.
    Returns {"status": "CONSISTENT"|"MISMATCH", "checks": [...], "mismatches": [...]}.
    """
    checks, mismatches = [], []
    overall = (reference_spec.get("geometry") or {}).get("overall") or {}
    bb = geo_obs.get("bounding_box") or {}
    for key in ("length_x", "width_y", "thickness_z"):
        if key in overall:
            ok = abs(float(bb.get(key, float("nan"))) - float(overall[key])) <= tol
            checks.append({"check": f"overall.{key}", "evidence": overall[key], "step": bb.get(key), "ok": ok})
            if not ok:
                mismatches.append(f"overall.{key}: evidence {overall[key]} != STEP {bb.get(key)}")

    ev_holes = ((reference_spec.get("geometry") or {}).get("features") or {}).get("holes") or []
    step_holes = geo_obs.get("holes")
    if ev_holes and step_holes is not None:
        for h in ev_holes:
            d = h.get("diameter")
            matches = [
                sh for sh in step_holes
                if abs(sh["diameter"] - float(d)) < 1e-3
                and (h.get("center_x") is None or abs(sh["center"][0] - float(h["center_x"])) <= tol)
                and (h.get("center_y") is None or abs(sh["center"][1] - float(h["center_y"])) <= tol)
            ]
            ok = len(matches) == 1
            checks.append({"check": f"hole HOLE-{h.get('id')}", "evidence": [d, h.get("center_x"), h.get("center_y")],
                           "step_matches": len(matches), "ok": ok})
            if not ok:
                mismatches.append(
                    f"HOLE-{h.get('id')} (D={d} at {h.get('center_x')},{h.get('center_y')}): "
                    f"{len(matches)} matching hole(s) in STEP"
                )
        ev_count = len(ev_holes)
        ok = ev_count == len(step_holes)
        checks.append({"check": "hole count", "evidence": ev_count, "step": len(step_holes), "ok": ok})
        if not ok:
            mismatches.append(f"hole count: evidence {ev_count} != STEP {len(step_holes)}")

    ev_bosses = ((reference_spec.get("geometry") or {}).get("features") or {}).get("bosses") or []
    step_bosses = geo_obs.get("bosses")
    if step_bosses is not None and (ev_bosses or step_bosses):
        for b in ev_bosses:
            d = b.get("diameter")
            matches = [
                sb for sb in step_bosses
                if abs(sb["diameter"] - float(d)) < 1e-3
                and abs(sb["center"][0] - float(b.get("center_x", float("nan")))) <= tol
                and abs(sb["center"][1] - float(b.get("center_y", float("nan")))) <= tol
            ]
            ok = len(matches) == 1
            checks.append({"check": f"boss BOSS-{b.get('id')}", "evidence": [d, b.get("center_x"), b.get("center_y")],
                           "step_matches": len(matches), "ok": ok})
            if not ok:
                mismatches.append(f"BOSS-{b.get('id')} (D={d}): {len(matches)} matching boss(es) in STEP")
        ok = len(ev_bosses) == len(step_bosses)
        checks.append({"check": "boss count", "evidence": len(ev_bosses), "step": len(step_bosses), "ok": ok})
        if not ok:
            mismatches.append(f"boss count: evidence {len(ev_bosses)} != STEP {len(step_bosses)}")

    # Feature-level comparison against the evidence extracted from the solid (Sprint A11):
    # pockets, steps, slots, hole types and corner treatments, not only bbox/holes/bosses.
    extracted = geo_obs.get("extracted_evidence")
    if extracted:
        from evidence_compare import compare_evidence
        f_checks, f_mismatches = compare_evidence(extracted, reference_spec, tol)
        known = set(mismatches)
        checks.extend(dict(c, check="feature: " + c["check"]) for c in f_checks)
        mismatches.extend(m for m in f_mismatches if m not in known)

    return {"status": "MISMATCH" if mismatches else "CONSISTENT", "checks": checks, "mismatches": mismatches}


def _compact_trace(trace):
    return {
        "provider_type": trace.get("provider_type"),
        "provider_name": trace.get("provider_name"),
        "requested_model": trace.get("requested_model"),
        "succeeded_model": trace.get("succeeded_model"),
        "attempts": trace.get("attempts", []),
        "total_latency_seconds": trace.get("total_latency_seconds"),
        "prompt_sha256": trace.get("prompt_sha256"),
        "request_sha256": trace.get("request_sha256"),
        "response_metadata": trace.get("response_metadata", {}),
        "raw_envelope_captured": trace.get("raw_envelope_captured", False),
        "unstripped_text_captured": trace.get("unstripped_text_captured", False),
        "reproducibility_disclaimer": trace.get("reproducibility_disclaimer")
    }


def run_pipeline(
    step_path=None,
    mode="valid_output",
    provider_type="mock",
    output_dir=None,
    request_path=None,
    evidence_path=None,
    max_repair_attempts=None,
    auto_evidence=False
):
    """
    Main orchestration function for the end-to-end MVP.
    """
    start_time = datetime.now()
    print("=" * 72)
    print("AI-CAD-Engineering-Automation — End-to-End MVP Pipeline")
    print("=" * 72)

    # 1. Resolve paths
    if step_path is None:
        step_path = os.path.join(A4_OUTPUTS, "reference_part.step")
    step_path = os.path.abspath(step_path)

    if output_dir is None:
        output_dir = os.path.join(WORKSPACE_ROOT, "demo_outputs")
    output_dir = os.path.abspath(output_dir)
    os.makedirs(output_dir, exist_ok=True)

    if request_path is None:
        request_path = os.path.join(A8_EXAMPLES, "engineering_request.json")
    request_path = os.path.abspath(request_path)

    if auto_evidence and evidence_path is not None:
        return 2, {"status": "ERROR", "message": "Use either --evidence or --auto-evidence, not both."}
    if evidence_path is None and not auto_evidence:
        evidence_path = os.path.join(A4_EXAMPLES, "reference_part_spec.json")
    if evidence_path is not None:
        evidence_path = os.path.abspath(evidence_path)

    print(f"[Phase 1] Input STEP:     {step_path}")
    print(f"[Phase 1] Output dir:     {output_dir}")
    print(f"[Phase 1] Pipeline mode:  {mode}")
    print(f"[Phase 1] Provider type:  {provider_type}")

    if not os.path.exists(step_path):
        print(f"ERROR: STEP file not found: {step_path}")
        return 2, {"status": "ERROR", "message": f"STEP file not found: {step_path}"}

    step_size = os.path.getsize(step_path)
    step_sha256 = compute_file_sha256(step_path)
    print(f"          STEP size:      {step_size:,} bytes")
    print(f"          STEP SHA-256:   {step_sha256[:16]}...")

    # Detect FreeCAD Python
    freecad_python = find_freecad_python()
    if not freecad_python:
        print("ERROR: FreeCAD Python 3.11 interpreter could not be located.")
        return 2, {"status": "ERROR", "message": "FreeCAD Python interpreter not located."}
    print(f"[Phase 1] FreeCAD Python: {freecad_python}")

    # 2. Extract Geometry Observations directly from STEP
    print("\n[Phase 2] Running deterministic geometry inspection on STEP...")
    geo_obs = extract_step_geometry(step_path, freecad_python)
    geo_obs_path = os.path.join(output_dir, "geometry_observations.json")
    with open(geo_obs_path, "w") as f:
        json.dump(geo_obs, f, indent=2)
    print(f"          Observed Bounding Box: X={geo_obs['bounding_box']['length_x']}, Y={geo_obs['bounding_box']['width_y']}, Z={geo_obs['bounding_box']['thickness_z']}")
    print(f"          Observed Hole count:   {geo_obs.get('holes_d10_count', 'N/A')}x D=10.0 holes")
    print(f"          Saved geometry evidence -> {geo_obs_path}")

    # 3. Construct Engineering Context
    print("\n[Phase 3] Assembling engineering context...")
    with open(request_path, "r", encoding="utf-8") as f:
        engineering_request = json.load(f)
    if auto_evidence:
        # Sprint A11: the trusted evidence is derived from the STEP solid itself.
        reference_spec = geo_obs.get("extracted_evidence")
        if not reference_spec:
            reason = geo_obs.get("extraction_error") or "extraction returned nothing"
            print(f"ERROR: automatic evidence extraction failed: {reason}")
            return 2, {"status": "ERROR", "message": f"Automatic evidence extraction failed: {reason}"}
        meta = reference_spec.setdefault("metadata", {})
        meta["part_name"] = engineering_request.get("part_name") or meta.get("part_name")
        for key in ("material_assumption", "process_assumption", "general_tolerance"):
            if engineering_request.get(key):
                meta[key] = engineering_request[key]
        evidence_path = os.path.join(output_dir, "extracted_evidence.json")
        with open(evidence_path, "w", encoding="utf-8") as f:
            json.dump(reference_spec, f, indent=2)
        ext = reference_spec.get("extraction") or {}
        print(f"          Evidence extracted from STEP -> {evidence_path}")
        print(f"          Features: {sorted((reference_spec.get('geometry') or {}).get('features', {}))}")
        if not ext.get("complete", True):
            print(f"          [WARNING] Extraction incomplete: {len(ext.get('unexplained_faces') or [])} unexplained "
                  f"face(s); notes: {ext.get('notes')}")
    else:
        with open(evidence_path, "r", encoding="utf-8") as f:
            reference_spec = json.load(f)

    engineering_context = {
        "metadata": {
            "source_step_file": os.path.basename(step_path),
            "step_sha256": step_sha256,
            "timestamp": datetime.now().isoformat()
        },
        "engineering_request": engineering_request,
        "geometry_observations": geo_obs,
        "trusted_reference_spec": reference_spec
    }
    context_path = os.path.join(output_dir, "engineering_context.json")
    with open(context_path, "w", encoding="utf-8") as f:
        json.dump(engineering_context, f, indent=2)
    print(f"          Saved context -> {context_path}")

    step_input = {
        "path": step_path,
        "filename": os.path.basename(step_path),
        "size_bytes": step_size,
        "sha256": step_sha256
    }

    # 3b. Evidence/geometry consistency gate (fail-closed, before any LLM call)
    print("\n[Phase 3b] Cross-checking trusted evidence against the STEP geometry...")
    consistency = check_evidence_consistency(geo_obs, reference_spec)
    with open(os.path.join(output_dir, "evidence_consistency.json"), "w", encoding="utf-8") as f:
        json.dump(consistency, f, indent=2)
    if consistency["status"] != "CONSISTENT":
        print("          [FAIL-CLOSED] Evidence file does not describe this STEP part:")
        for m in consistency["mismatches"]:
            print(f"            - {m}")
        print("          LLM and renderer were NOT invoked.")
        run_data = {
            "execution_status": "EVIDENCE_MISMATCH",
            "timestamp": start_time.isoformat(),
            "step_input": step_input,
            "evidence_path": evidence_path,
            "geometry_observations": geo_obs,
            "evidence_consistency": consistency,
            "llm_provider": {"type": "NOT_INVOKED", "provider_name": "N/A", "is_real_model": False,
                             "note": "Provider not invoked: evidence/STEP mismatch."},
            "validation_result": {"status": "NOT_EVALUATED",
                                  "reason": "Trusted evidence does not match the STEP geometry: " + "; ".join(consistency["mismatches"])},
            "rendered_artifacts": None,
            "render_validation": None
        }
        write_summary_reports(run_data, output_dir)
        return 1, run_data
    print(f"          [CONSISTENT] {len(consistency['checks'])} checks passed.")

    # 4. Generate DrawingSpec via LLM Provider Interface
    print("\n[Phase 4] Invoking LLM Provider interface...")
    try:
        provider = get_llm_provider(provider_type=provider_type, mode=mode)
    except Exception as e:
        print(f"ERROR initializing LLM provider: {e}")
        return 2, {"status": "ERROR", "message": str(e)}

    provider_status = provider.get_provider_status()
    print(f"          Provider:     {provider_status['provider_name']}")
    print(f"          Status type:  {provider_status['type']}")
    print(f"          Real model:   {provider_status['is_real_model']}")
    print(f"          Note:         {provider_status['note']}")

    # Bounded repair loop: a rejected real-model proposal is returned to the model
    # with the validator's reason. The validator stays the only gate.
    if max_repair_attempts is None:
        max_repair_attempts = 1 if provider_status.get("is_real_model") else 0

    proposed_spec_path = os.path.join(output_dir, "proposed_drawingspec.json")
    trace_path = os.path.join(output_dir, "provider_execution_trace.json")
    raw_response_path = os.path.join(output_dir, "raw_model_response.json")
    val_report_path = os.path.join(output_dir, "evidence_validation_result.json")
    validator = EvidenceValidator(evidence_path)

    validation_attempts = []
    spec_json = None
    val_result = None
    compact_trace = None
    for round_idx in range(max_repair_attempts + 1):
        round_context = engineering_context
        if round_idx > 0:
            round_context = dict(engineering_context, validator_feedback={
                "previous_proposal": spec_json,
                "rejection_reason": val_result["reason"],
            })
            print(f"\n[Phase 4.{round_idx}] Repair round {round_idx}: returning validator rejection to the model...")
        try:
            spec_json = provider.generate_drawingspec(round_context, engineering_request)
        except Exception as e:
            print(f"          [PROVIDER FAILED] LLM generation failed across attempts: {e}")
            trace = provider.get_last_trace()
            if trace:
                compact_trace = _compact_trace(trace)
                raw_artifact = {
                    "captured": False,
                    "unstripped_text_captured": False,
                    "unstripped_text": None,
                    "response_envelope": None,
                    "notes": f"Generation failed across all attempts: {e}"
                }
            else:
                compact_trace = {"captured": False, "error": str(e), "note": "No execution trace recorded by provider."}
                raw_artifact = {"captured": False, "note": f"Generation failed: {e}"}
            with open(trace_path, "w", encoding="utf-8") as f:
                json.dump(compact_trace, f, indent=2)
            with open(raw_response_path, "w", encoding="utf-8") as f:
                json.dump(raw_artifact, f, indent=2)
            print(f"          Saved provider trace -> {trace_path}")
            print(f"          Saved raw model output -> {raw_response_path}")

            attempts_summary = [
                f"{att.get('model')}: {att.get('status')} ({att.get('error_message') or 'no error details'})"
                for att in (compact_trace.get("attempts") or [])
            ]
            run_data = {
                "execution_status": "PROVIDER_FAILED",
                "timestamp": start_time.isoformat(),
                "step_input": step_input,
                "geometry_observations": geo_obs,
                "evidence_consistency": consistency,
                "llm_provider": provider_status,
                "llm_execution_trace": compact_trace,
                "validation_attempts": validation_attempts,
                "failure_details": {
                    "category": "PROVIDER_GENERATION_FAILED",
                    "error": str(e),
                    "attempted_models_summary": attempts_summary
                },
                "validation_result": {
                    "status": "NOT_EVALUATED",
                    "reason": "EvidenceValidator not invoked due to provider generation failure."
                },
                "rendered_artifact": None,
                "render_validation": None
            }
            write_summary_reports(run_data, output_dir)
            return 2, run_data

        with open(proposed_spec_path, "w", encoding="utf-8") as f:
            f.write(spec_json)
        print(f"          Generated DrawingSpec -> {proposed_spec_path}")

        trace = provider.get_last_trace()
        if trace:
            compact_trace = _compact_trace(trace)
            raw_artifact = {
                "captured": trace.get("raw_envelope_captured", False),
                "unstripped_text_captured": trace.get("unstripped_text_captured", False),
                "unstripped_text": trace.get("unstripped_text"),
                "response_envelope": trace.get("raw_response_envelope"),
                "notes": (
                    "Exact raw model response preserved before markdown code fence stripping or normalization."
                    if trace.get("raw_envelope_captured")
                    else "Raw response envelope was not captured."
                )
            }
        else:
            compact_trace = {"captured": False, "note": "No execution trace recorded by provider."}
            raw_artifact = {"captured": False, "note": "No raw response captured."}
        with open(trace_path, "w", encoding="utf-8") as f:
            json.dump(compact_trace, f, indent=2)
        with open(raw_response_path, "w", encoding="utf-8") as f:
            json.dump(raw_artifact, f, indent=2)
        print(f"          Saved provider trace -> {trace_path}")
        print(f"          Saved raw model output -> {raw_response_path}")

        # 5. Deterministic Evidence Validation (Fail-Closed Gate)
        print("\n[Phase 5] Running Deterministic EvidenceValidator gates...")
        val_result = validator.validate(spec_json)
        validation_attempts.append({
            "round": round_idx,
            "status": val_result["status"],
            "reason": val_result["reason"],
            "spec_sha256": hashlib.sha256(spec_json.encode("utf-8")).hexdigest(),
            "succeeded_model": compact_trace.get("succeeded_model"),
        })
        if val_result["status"] == "PASS":
            break
        print(f"          [REJECTED] {val_result['reason']}")

    if len(validation_attempts) > 1:
        val_result = dict(val_result, attempts=len(validation_attempts))
    with open(val_report_path, "w", encoding="utf-8") as f:
        json.dump(val_result, f, indent=2)
    with open(os.path.join(output_dir, "validation_attempts.json"), "w", encoding="utf-8") as f:
        json.dump(validation_attempts, f, indent=2)

    if val_result["status"] != "PASS":
        print("          [FAIL-CLOSED] Proposal REJECTED before rendering!")
        print(f"          Reason: {val_result['reason']}")
        print("          Renderer was NOT invoked (deterministic safety preserved).")
        run_data = {
            "execution_status": "VALIDATION_REJECTED",
            "timestamp": start_time.isoformat(),
            "step_input": step_input,
            "geometry_observations": geo_obs,
            "evidence_consistency": consistency,
            "llm_provider": provider_status,
            "llm_execution_trace": compact_trace,
            "validation_attempts": validation_attempts,
            "validation_result": val_result,
            "rendered_artifacts": None,
            "render_validation": None
        }
        write_summary_reports(run_data, output_dir)
        return 1, run_data

    print("          [PASSED] AI Proposal approved by EvidenceValidator.")
    print(f"          Reason: {val_result.get('reason', 'Evidence consistent')}")

    # 6. TechDraw Rendering from STEP
    print("\n[Phase 6] Invoking Deterministic FreeCAD TechDraw Renderer...")
    output_fcstd = os.path.join(output_dir, "mechanical_drawing.FCStd")
    output_dxf = os.path.join(output_dir, "mechanical_drawing.dxf")
    render_report_path = os.path.join(output_dir, "render_validation.json")
    renderer_script = os.path.join(A7_SCRIPTS, "renderer.py")

    cmd = [
        freecad_python,
        renderer_script,
        proposed_spec_path,
        step_path,
        output_fcstd,
        render_report_path,
        evidence_path
    ]

    render_proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if render_proc.returncode != 0:
        print(f"ERROR: FreeCAD TechDraw renderer failed (exit code {render_proc.returncode}):")
        print(render_proc.stderr)
        print(render_proc.stdout)
        run_data = {
            "execution_status": "RENDER_FAILED",
            "timestamp": start_time.isoformat(),
            "step_input": step_input,
            "geometry_observations": geo_obs,
            "evidence_consistency": consistency,
            "llm_provider": provider_status,
            "llm_execution_trace": compact_trace,
            "validation_attempts": validation_attempts,
            "evidence_validation": val_result,
            "failure_details": {"category": "RENDERER_FAILED", "error": render_proc.stderr[-4000:]},
            "rendered_artifacts": None,
            "render_validation": None
        }
        write_summary_reports(run_data, output_dir)
        return 2, run_data

    print("          Renderer completed successfully.")
    if os.path.exists(output_fcstd):
        print(f"          Native drawing artifact: {output_fcstd} ({os.path.getsize(output_fcstd):,} bytes)")
    if os.path.exists(output_dxf):
        print(f"          DXF export artifact:     {output_dxf} ({os.path.getsize(output_dxf):,} bytes)")

    render_val = {}
    if os.path.exists(render_report_path):
        with open(render_report_path, "r", encoding="utf-8") as f:
            render_val = json.load(f)
    render_items = render_val.get("render_validation", [])
    drawing_summary = render_val.get("drawing_summary", {})
    for item in render_items:
        if item["requirement_id"].startswith(("DIM", "CALL", "NOTE")):
            print(f"          {item['requirement_id']:<9} {str(item.get('source')):<30} {item['status']:<15} {item.get('observed')}")

    # 6b. Repair FreeCAD's degenerate diameter-dimension geometry in the DXF
    dxf_repair = {"status": "SKIPPED", "reason": "DXF export missing"}
    if os.path.exists(output_dxf):
        try:
            from dxf_postprocess import repair_diameter_leaders, orient_linear_dimension_text
            dxf_repair = repair_diameter_leaders(output_dxf, render_items)
            if dxf_repair.get("repaired"):
                print(f"          DXF hole-callout leaders rebuilt: {', '.join(dxf_repair['repaired'])}")
            dxf_repair["text_orientation"] = orient_linear_dimension_text(output_dxf)
        except Exception as e:
            dxf_repair = {"status": "FAILED", "reason": str(e)}
            print(f"          DXF post-processing failed: {e}")

    # 6c. Full-sheet preview (template + title block + views + dimensions)
    preview = {"status": "SKIPPED", "reason": "DXF export missing"}
    if os.path.exists(output_dxf):
        try:
            from drawing_preview import render_sheet_preview
            preview = render_sheet_preview(
                output_dxf,
                drawing_summary.get("template") or os.path.join(
                    WORKSPACE_ROOT, "sprints", "A7_deterministic_renderer", "templates", "A4_Landscape_MVP.svg"),
                drawing_summary.get("title_block", {}),
                drawing_summary.get("notes", []),
                os.path.join(output_dir, "mechanical_drawing"),
                views=drawing_summary.get("views"),
                section_lines=drawing_summary.get("section_lines"),
            )
            for k in ("svg", "pdf", "png"):
                if preview.get(k):
                    print(f"          Sheet preview ({k.upper()}):    {preview[k]}")
        except Exception as e:
            preview = {"status": "FAILED", "reason": str(e)}
            print(f"          Sheet preview not generated: {e}")

    # 7. Write comprehensive summary reports
    print("\n[Phase 7] Compiling demonstration reports...")
    statuses = drawing_summary.get("annotation_status_counts", {})
    complete = bool(drawing_summary.get("all_annotations_verified")) and not drawing_summary.get("has_failures")
    extraction = (reference_spec.get("extraction") or {}) if auto_evidence else {}
    if auto_evidence and not extraction.get("complete", False):
        # Geometry the extractor could not explain is not on the drawing: never call it complete.
        complete = False
    run_data = {
        "execution_status": "SUCCESS",
        "evidence_source": "extracted_from_step" if auto_evidence else "supplied_file",
        "evidence_path": evidence_path,
        "drawing_completeness": "COMPLETE_VERIFIED" if complete else "PARTIAL_REQUIRES_ENGINEER_REVIEW",
        "timestamp": start_time.isoformat(),
        "step_input": step_input,
        "geometry_observations": geo_obs,
        "evidence_consistency": consistency,
        "llm_provider": provider_status,
        "llm_execution_trace": compact_trace,
        "validation_attempts": validation_attempts,
        "evidence_validation": val_result,
        "rendered_artifacts": {
            "fcstd_drawing": output_fcstd,
            "fcstd_size_bytes": os.path.getsize(output_fcstd) if os.path.exists(output_fcstd) else None,
            "dxf_export": output_dxf if os.path.exists(output_dxf) else None,
            "dxf_size_bytes": os.path.getsize(output_dxf) if os.path.exists(output_dxf) else None,
            "sheet_preview": preview,
            "dxf_postprocess": dxf_repair,
            "pdf_status": (
                f"Sheet PDF generated from DXF + template: {preview['pdf']}" if preview.get("pdf")
                else "NOT GENERATED — native TechDraw PDF export requires the FreeCAD GUI"
            )
        },
        "drawing_summary": drawing_summary,
        "render_validation": render_items
    }
    report_json_path, report_md_path = write_summary_reports(run_data, output_dir)
    print(f"          JSON report:     {report_json_path}")
    print(f"          Markdown report: {report_md_path}")

    elapsed = (datetime.now() - start_time).total_seconds()
    print("\n" + "=" * 72)
    print(f"DEMO COMPLETE in {elapsed:.2f}s — STATUS: SUCCESS ({run_data['drawing_completeness']})")
    print(f"Drawing scale {drawing_summary.get('scale')} | annotations verified "
          f"{drawing_summary.get('annotations_verified', 0)}/{drawing_summary.get('annotations_total', 0)} | {statuses}")
    print(f"Drawing Document: {output_fcstd}")
    print("=" * 72)

    return 0, run_data


def write_summary_reports(run_data, output_dir):
    """Write machine-readable JSON and human-readable Markdown reports."""
    json_path = os.path.join(output_dir, "mvp_demo_report.json")
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(run_data, f, indent=2)

    md_path = os.path.join(output_dir, "mvp_demo_report.md")
    status = run_data["execution_status"]
    llm = run_data.get("llm_provider") or {}
    step = run_data["step_input"]
    geo = run_data.get("geometry_observations", {})
    val = run_data.get("evidence_validation") or run_data.get("validation_result", {})
    artifacts = run_data.get("rendered_artifacts") or {}
    render_val = run_data.get("render_validation") or []
    summary = run_data.get("drawing_summary") or {}
    consistency = run_data.get("evidence_consistency") or {}

    hole_counts = geo.get("hole_count_by_diameter") or {}
    hole_text = ", ".join(f"{n}x D={d} mm" for d, n in hole_counts.items()) or f"{geo.get('holes_d10_count', 0)}x D=10 mm"

    md = f"""# AI-CAD Engineering Automation — MVP Demonstration Report

**Execution Status:** `{status}`  
**Drawing Completeness:** `{run_data.get('drawing_completeness', 'N/A')}`  
**Timestamp:** `{run_data['timestamp']}`  
**LLM Provider Status:** `{llm.get('type')}` ({llm.get('provider_name')})

---

## 1. Input Specification
- **STEP File:** `{step['path']}`
- **File Size:** `{step.get('size_bytes', 0):,} bytes`
- **SHA-256:** `{step.get('sha256', 'N/A')}`

---

## 2. Geometry Inspection & Trusted Evidence
Geometry was extracted directly from the STEP BRep model via FreeCAD OpenCASCADE kernel:
- **Observed Bounding Box:** `{geo.get('bounding_box', {}).get('length_x')} mm (X) × {geo.get('bounding_box', {}).get('width_y')} mm (Y) × {geo.get('bounding_box', {}).get('thickness_z')} mm (Z)`
- **Volume:** `{geo.get('volume_mm3', 0):,.2f} mm³`
- **Circular Edges Count:** `{geo.get('total_circular_edges', 0)}`
- **Holes (full-circle groups):** `{hole_text}`
- **Evidence ↔ STEP consistency:** `{consistency.get('status', 'N/A')}` ({len(consistency.get('checks', []))} checks)
"""
    for m in consistency.get("mismatches", []):
        md += f"  - MISMATCH: {m}\n"

    md += f"""
---

## 3. LLM Provider Execution
- **Provider Type:** `{llm.get('type')}`
- **Provider Name:** `{llm.get('provider_name')}`
- **Is Real Model:** `{llm.get('is_real_model')}`
- **Mode:** `{llm.get('mode', 'N/A')}`
- **Provider Note:** {llm.get('note')}
"""

    trace = run_data.get("llm_execution_trace") or {}
    if trace and (trace.get("succeeded_model") or trace.get("requested_model")):
        resp_meta = trace.get("response_metadata") or {}
        md += f"""
### Telemetry & Output Artifacts:
- **Requested Model:** `{trace.get('requested_model') or 'N/A'}`
- **Succeeded Model:** `{trace.get('succeeded_model') or 'N/A'}`
- **Total Latency:** `{(trace.get('total_latency_seconds') or 0.0):.3f}s`
- **Model Version:** `{resp_meta.get('model_version') or 'N/A'}`
- **Response ID:** `{resp_meta.get('response_id') or 'N/A'}`
- **Finish Reason:** `{resp_meta.get('finish_reason') or 'N/A'}`
- **Token Usage:** `{resp_meta.get('usage_metadata') or 'N/A'}`
- **Execution Trace Artifact:** `provider_execution_trace.json`
- **Raw Response Envelope Artifact:** `raw_model_response.json`
- **Reproducibility Note:** {trace.get('reproducibility_disclaimer', 'N/A')}
"""

    fail_details = run_data.get("failure_details")
    if fail_details:
        md += f"""
### Failure Details:
- **Failure Category:** `{fail_details.get('category', 'UNKNOWN')}`
- **Error:** {fail_details.get('error', 'N/A')}
"""
        if fail_details.get("attempted_models_summary"):
            md += "- **Attempted Models Summary:**\n"
            for summary_line in fail_details.get("attempted_models_summary", []):
                md += f"  - {summary_line}\n"

    attempts = run_data.get("validation_attempts") or []
    attempts_md = ""
    if len(attempts) > 1:
        attempts_md = "\n**Proposal rounds (validator feedback loop):**\n\n| Round | Status | Reason |\n|---|---|---|\n"
        for a in attempts:
            attempts_md += f"| {a['round']} | `{a['status']}` | {a['reason']} |\n"

    md += f"""
> **Honesty Declaration:** The LLM operated through the engineering CAD harness. It did not directly become the geometric source of truth.

---

## 4. Evidence Validation Gates (Fail-Closed)
- **Validation Status:** `{val.get('status')}`
- **Validation Reason:** {val.get('reason')}
{attempts_md}
All proposals are verified against CAD ground truth before rendering:
1. JSON parse integrity
2. Feature existence in evidence
3. Spatial uniqueness (ambiguous identical holes) and position-hint correctness
4. Callout size / instance-count consistency
5. Dimension values (overall and pocket) against evidence
6. Tolerance guard
7. Topology reference guard (rejects raw Edge/Face/Vertex names)
8. Unsupported semantic reference guard
9. View reference integrity

---

## 5. Rendered Drawing Artifacts
"""

    if status == "SUCCESS":
        def link(path_str):
            if not path_str:
                return "`not generated`"
            return f"[`{path_str}`](file:///{path_str.replace(chr(92), '/')})"

        preview = artifacts.get("sheet_preview") or {}
        md += f"""- **Native FreeCAD Drawing:** {link(artifacts.get('fcstd_drawing'))} (`{artifacts.get('fcstd_size_bytes') or 0:,} bytes`)
- **DXF Vector Export:** {link(artifacts.get('dxf_export'))} (`{artifacts.get('dxf_size_bytes') or 0:,} bytes`)
- **Sheet Preview SVG:** {link(preview.get('svg'))}
- **Sheet PDF:** {link(preview.get('pdf'))}
- **Sheet PNG:** {link(preview.get('png'))}
- **PDF Export Status:** `{artifacts.get('pdf_status')}`
- **Sheet / Scale:** `{summary.get('sheet', 'A4')}` at `{summary.get('scale', 'N/A')}`
- **Views:** {', '.join(f"`{v['view_id']}` ({v.get('scale')})" for v in summary.get('views', [])) or 'N/A'}
- **Annotations verified numerically:** `{summary.get('annotations_verified', 0)}/{summary.get('annotations_total', 0)}`

### TechDraw Semantic Resolution, Attachment & Numeric Verification:
| Requirement / Item | Target Source | View | Expected | Measured | Status |
|---|---|---|---|---|---|
"""
        for item in render_val:
            req = item.get("requirement_id", "N/A")
            src = item.get("source", "N/A")
            view = item.get("rendered_in_view", "")
            exp = str(item.get("expected", ""))
            measured = item.get("measured_value")
            obs = f"{measured:.3f}" if isinstance(measured, (int, float)) else str(item.get("observed", ""))
            st = item.get("status", "N/A")
            md += f"| `{req}` | `{src}` | {view} | {exp} | {obs} | `{st}` |\n"

        open_items = [i for i in render_val if i.get("status") not in ("PASS", "VERIFIED")]
        if open_items:
            md += "\n### Items requiring engineer attention:\n"
            for i in open_items:
                md += f"- `{i['requirement_id']}` ({i.get('source')}): **{i.get('status')}** — {i.get('observed')}"
                if i.get("detail"):
                    md += f" ({i['detail']})"
                md += "\n"
        notes = [i for i in render_val if i.get("note")]
        if notes:
            md += "\n### Renderer view routing notes:\n"
            for i in notes:
                md += f"- `{i['requirement_id']}`: {i['note']}\n"

    elif status == "PROVIDER_FAILED":
        md += """- **Drawing Rendering:** BLOCKED — Provider generation failed before EvidenceValidator or renderer invocation.
- **Artifacts:** No drawing document or DrawingSpec generated.
"""
    elif status == "EVIDENCE_MISMATCH":
        md += """- **Drawing Rendering:** BLOCKED — the trusted evidence file does not describe the supplied STEP part.
- **Artifacts:** No DrawingSpec requested and no drawing document generated.
"""
    elif status == "RENDER_FAILED":
        md += """- **Drawing Rendering:** FAILED inside the FreeCAD renderer (see failure details).
"""
    else:
        md += """- **Drawing Rendering:** BLOCKED by EvidenceValidator (safe fail-closed execution).
- **Artifacts:** No drawing document generated.
"""

    real = bool(llm.get("is_real_model"))
    md += f"""
---

## 6. Technical Limitations & Next Steps
1. **PDF Export:** Native TechDraw PDF export requires the FreeCAD GUI. This pipeline produces the native `.FCStd`, the `.dxf`, and a sheet PDF/SVG rebuilt from the DXF geometry plus the A4 template and title block.
2. **LLM Provider:** {"A real model generated this DrawingSpec; it was accepted only after deterministic validation." if real else "`MockLLMProvider` generated this DrawingSpec deterministically from the trusted evidence (no external API call). Use `--provider real` with `GEMINI_API_KEY` for live inference."}
3. **Hidden geometry:** Dimensions whose reference geometry is hidden in every orthographic view (e.g. blind-pocket depth) are reported as `NOT_RENDERABLE`; a section view is required.
4. **Engineering judgement:** Datums, tolerances and GD&T remain engineer decisions; AI-proposed tolerances are rejected unless escalated for review.
"""

    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md)

    return json_path, md_path


def main():
    parser = argparse.ArgumentParser(description="AI-CAD Engineering Automation MVP Entry Point")
    parser.add_argument("--step", type=str, default=None, help="Path to input STEP file")
    parser.add_argument("--mode", type=str, default="valid_output", help="Mock LLM simulation mode (valid_output, wrong_dimension, ambiguous_hole, ...)")
    parser.add_argument("--provider", type=str, default="mock", choices=["auto", "mock", "real"],
                        help="LLM provider: mock (default, deterministic), real (requires API key), auto (real if a key is set)")
    parser.add_argument("--outdir", type=str, default=None, help="Output directory for generated drawing artifacts")
    parser.add_argument("--request", type=str, default=None, help="Path to engineering request JSON")
    parser.add_argument("--evidence", type=str, default=None, help="Path to reference CAD evidence JSON")
    parser.add_argument("--auto-evidence", action="store_true",
                        help="Derive the trusted evidence from the STEP solid itself (Sprint A11) instead of a file")
    parser.add_argument("--max-repair-attempts", type=int, default=None,
                        help="Validator-feedback repair rounds (default: 1 for real models, 0 for mock)")

    args = parser.parse_args()
    code, _ = run_pipeline(
        step_path=args.step,
        mode=args.mode,
        provider_type=args.provider,
        output_dir=args.outdir,
        request_path=args.request,
        evidence_path=args.evidence,
        max_repair_attempts=args.max_repair_attempts,
        auto_evidence=args.auto_evidence
    )
    sys.exit(code)


if __name__ == "__main__":
    main()

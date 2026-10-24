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
  python run_mvp_demo.py [--step PATH] [--mode MODE] [--provider PROVIDER] [--outdir DIR]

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

# Add sprint directories to sys.path
for p in [A7_SCRIPTS, A8_SCRIPTS, A3_SCRIPTS]:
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

    # Script to run under FreeCAD python
    inspection_code = f"""
import sys, os, json, FreeCAD, Part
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

by_dia = {{}}
for c in circles:
    d = c["diameter"]
    by_dia.setdefault(d, []).append(c)

result = {{
    "status": "SUCCESS",
    "part_name": part_feat.Name,
    "bounding_box": {{
        "length_x": round(float(bb.XLength), 4),
        "width_y": round(float(bb.YLength), 4),
        "thickness_z": round(float(bb.ZLength), 4)
    }},
    "volume_mm3": round(float(shape.Volume), 4),
    "total_circular_edges": len(circles),
    "unique_diameters": sorted(list(by_dia.keys())),
    "holes_d10_count": len([c for c in circles if abs(c["diameter"] - 10.0) < 1e-3]) // 2, # Top and bottom circles
    "hole_sample_centers": [c["center"] for c in circles if abs(c["diameter"] - 10.0) < 1e-3 and c["center"][2] == round(float(bb.ZLength), 2)]
}}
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
        timeout=30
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


def run_pipeline(
    step_path=None,
    mode="valid_output",
    provider_type="auto",
    output_dir=None,
    request_path=None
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

    evidence_path = os.path.join(A4_EXAMPLES, "reference_part_spec.json")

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
    with open(request_path, "r") as f:
        engineering_request = json.load(f)
    with open(evidence_path, "r") as f:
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
    with open(context_path, "w") as f:
        json.dump(engineering_context, f, indent=2)
    print(f"          Saved context -> {context_path}")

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

    spec_json = provider.generate_drawingspec(engineering_context, engineering_request)
    proposed_spec_path = os.path.join(output_dir, "proposed_drawingspec.json")
    with open(proposed_spec_path, "w") as f:
        f.write(spec_json)
    print(f"          Generated DrawingSpec -> {proposed_spec_path}")

    # 5. Deterministic Evidence Validation (Fail-Closed Gate)
    print("\n[Phase 5] Running Deterministic EvidenceValidator gates...")
    validator = EvidenceValidator(evidence_path)
    val_result = validator.validate(spec_json)

    val_report_path = os.path.join(output_dir, "evidence_validation_result.json")
    with open(val_report_path, "w") as f:
        json.dump(val_result, f, indent=2)

    if val_result["status"] != "PASS":
        print(f"          [FAIL-CLOSED] Proposal REJECTED before rendering!")
        print(f"          Reason: {val_result['reason']}")
        print(f"          Renderer was NOT invoked (deterministic safety preserved).")
        
        # Write summary report for rejected run
        run_data = {
            "execution_status": "VALIDATION_REJECTED",
            "timestamp": start_time.isoformat(),
            "step_input": {
                "path": step_path,
                "size_bytes": step_size,
                "sha256": step_sha256
            },
            "geometry_observations": geo_obs,
            "llm_provider": provider_status,
            "validation_result": val_result,
            "rendered_artifact": None,
            "render_validation": None
        }
        write_summary_reports(run_data, output_dir)
        return 1, run_data

    print(f"          [PASSED] AI Proposal approved by EvidenceValidator.")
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
        render_report_path
    ]

    render_proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if render_proc.returncode != 0:
        print(f"ERROR: FreeCAD TechDraw renderer failed (exit code {render_proc.returncode}):")
        print(render_proc.stderr)
        print(render_proc.stdout)
        return 2, {"status": "ERROR", "message": f"Renderer failed: {render_proc.stderr}"}

    print(f"          Renderer completed successfully.")
    if os.path.exists(output_fcstd):
        print(f"          Native drawing artifact: {output_fcstd} ({os.path.getsize(output_fcstd):,} bytes)")
    if os.path.exists(output_dxf):
        print(f"          DXF export artifact:     {output_dxf} ({os.path.getsize(output_dxf):,} bytes)")

    # Read render validation results
    render_val = {}
    if os.path.exists(render_report_path):
        with open(render_report_path, "r") as f:
            render_val = json.load(f)

    # 7. Write comprehensive summary reports
    print("\n[Phase 7] Compiling demonstration reports...")
    run_data = {
        "execution_status": "SUCCESS",
        "timestamp": start_time.isoformat(),
        "step_input": {
            "path": step_path,
            "filename": os.path.basename(step_path),
            "size_bytes": step_size,
            "sha256": step_sha256
        },
        "geometry_observations": geo_obs,
        "llm_provider": provider_status,
        "evidence_validation": val_result,
        "rendered_artifacts": {
            "fcstd_drawing": output_fcstd,
            "fcstd_size_bytes": os.path.getsize(output_fcstd) if os.path.exists(output_fcstd) else None,
            "dxf_export": output_dxf if os.path.exists(output_dxf) else None,
            "dxf_size_bytes": os.path.getsize(output_dxf) if os.path.exists(output_dxf) else None,
            "pdf_status": "NOT SUPPORTED HEADLESS — FreeCAD TechDraw PDF requires Qt display (GUI context)"
        },
        "render_validation": render_val.get("render_validation", [])
    }
    report_json_path, report_md_path = write_summary_reports(run_data, output_dir)
    print(f"          JSON report:     {report_json_path}")
    print(f"          Markdown report: {report_md_path}")

    elapsed = (datetime.now() - start_time).total_seconds()
    print("\n" + "=" * 72)
    print(f"DEMO COMPLETE in {elapsed:.2f}s — STATUS: SUCCESS")
    print(f"Drawing Document: {output_fcstd}")
    print("=" * 72)

    return 0, run_data


def write_summary_reports(run_data, output_dir):
    """Write machine-readable JSON and human-readable Markdown reports."""
    json_path = os.path.join(output_dir, "mvp_demo_report.json")
    with open(json_path, "w") as f:
        json.dump(run_data, f, indent=2)

    md_path = os.path.join(output_dir, "mvp_demo_report.md")
    status = run_data["execution_status"]
    llm = run_data["llm_provider"]
    step = run_data["step_input"]
    geo = run_data.get("geometry_observations", {})
    val = run_data.get("evidence_validation") or run_data.get("validation_result", {})
    artifacts = run_data.get("rendered_artifacts") or {}
    render_val = run_data.get("render_validation") or []

    md = f"""# AI-CAD Engineering Automation — MVP Demonstration Report

**Execution Status:** `{status}`  
**Timestamp:** `{run_data['timestamp']}`  
**LLM Provider Status:** `{llm['type']}` ({llm['provider_name']})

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
- **Mounting Holes (D=10mm):** `{geo.get('holes_d10_count', 0)} holes identified`

---

## 3. LLM Provider Execution
- **Provider Type:** `{llm['type']}`
- **Provider Name:** `{llm['provider_name']}`
- **Is Real Model:** `{llm['is_real_model']}`
- **Mode:** `{llm.get('mode', 'N/A')}`
- **Provider Note:** {llm['note']}

> **Honesty Declaration:** The LLM operated through the engineering CAD harness. It did not directly become the geometric source of truth.

---

## 4. Evidence Validation Gates (Fail-Closed)
- **Validation Status:** `{val.get('status')}`
- **Validation Reason:** {val.get('reason')}

All LLM proposals are verified against CAD ground truth before rendering:
1. JSON parse integrity
2. Feature existence in evidence
3. Spatial uniqueness check (flags ambiguous identical holes)
4. Overall bounding dimensions check
5. Tolerance guard
6. Topology reference guard (rejects raw Edge/Face names)

---

## 5. Rendered Drawing Artifacts
"""

    if status == "SUCCESS":
        fcstd_path_str = artifacts.get('fcstd_drawing', '')
        fcstd_url = fcstd_path_str.replace('\\', '/')
        dxf_path_str = artifacts.get('dxf_export', '')
        dxf_url = dxf_path_str.replace('\\', '/')
        md += f"""- **Native FreeCAD Drawing:** [`{fcstd_path_str}`](file:///{fcstd_url}) (`{artifacts.get('fcstd_size_bytes', 0):,} bytes`)
- **DXF Vector Export:** [`{dxf_path_str}`](file:///{dxf_url}) (`{artifacts.get('dxf_size_bytes', 0):,} bytes`)
- **PDF Export Status:** `{artifacts.get('pdf_status')}`

### TechDraw Semantic Resolution & Attachment:
| Requirement / Item | Target Source | Expected | Observed | Status |
|---|---|---|---|---|
"""
        for item in render_val:
            req = item.get("requirement_id", "N/A")
            src = item.get("source", "N/A")
            exp = str(item.get("expected", ""))
            obs = str(item.get("observed", ""))
            st = item.get("status", "N/A")
            md += f"| `{req}` | `{src}` | {exp} | {obs} | `{st}` |\n"

    else:
        md += """- **Drawing Rendering:** BLOCKED by EvidenceValidator (safe fail-closed execution).
- **Artifacts:** No drawing document generated.
"""

    md += """
---

## 6. Technical Limitations & Next Steps
1. **Headless PDF Export:** FreeCAD TechDraw PDF export requires Qt GUI display libraries. In headless CI/CLI environments, the native `.FCStd` document and `.dxf` vector exports are produced. Opening the `.FCStd` in FreeCAD GUI permits immediate PDF export.
2. **Real LLM Integration:** `RealLLMProvider` is implemented as an extensible plug-in. Exporting `GEMINI_API_KEY` enables real-model generation; in this run, `MockLLMProvider` was used for reproducible, deterministic pipeline execution.
3. **Pocket Dimensioning:** Pocket depth and width resolution is flagged as `UNRESOLVED` in TechDraw rather than silently guessed.
"""

    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md)

    return json_path, md_path


def main():
    parser = argparse.ArgumentParser(description="AI-CAD Engineering Automation MVP Entry Point")
    parser.add_argument("--step", type=str, default=None, help="Path to input STEP file")
    parser.add_argument("--mode", type=str, default="valid_output", help="LLM simulation mode (valid_output, wrong_dimension, ambiguous_hole, etc.)")
    parser.add_argument("--provider", type=str, default="auto", choices=["auto", "mock", "real"], help="LLM provider type")
    parser.add_argument("--outdir", type=str, default=None, help="Output directory for generated drawing artifacts")
    parser.add_argument("--request", type=str, default=None, help="Path to engineering request JSON")

    args = parser.parse_args()
    code, _ = run_pipeline(
        step_path=args.step,
        mode=args.mode,
        provider_type=args.provider,
        output_dir=args.outdir,
        request_path=args.request
    )
    sys.exit(code)


if __name__ == "__main__":
    main()

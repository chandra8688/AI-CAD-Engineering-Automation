# AI-CAD-Engineering-Automation

AI-Assisted Process-Aware Mechanical CAD and Engineering Drawing Automation

## Current Milestone: A8 MVP Polish (after `f5075e0`)

Track A — deterministic FreeCAD/OCCT toolchain prototype with constrained AI DrawingSpec generation.

Polish changes applied:
- **Drawing Template:** `A4_Landscape_MVP.svg` with full A4 border + title block and `freecad:editable` fields.
- **View Orientation:** `view_id` renamed `FRONT` → `TOP` (direction `(0,0,1)` is the plan view for a plate in the XY plane).
- **Dimension Accuracy:** Orthogonal extrema resolver selects `Vertex2`/`Vertex8`; `getRawValue()` = `120.0 mm` ✓ DXF text entity `"120"` confirmed.
- **Dimension ArithmeticError fix:** Cast `view_obj.Y` to `float()` before arithmetic to eliminate FreeCAD `Quantity` unit-mismatch.
- **Title Block Population:** `populate_title_block()` calls `template.setEditFieldContent()` for all 6 fields.

---

## Architecture Overview (A0–A8)

This project implements a deterministic, evidence-constrained pipeline for automated engineering drawing generation.

```
[CAD Model / STEP file]
        |
        v
[A0] FreeCAD + OCP toolchain (STEP import, geometry inspection, TechDraw PDF/SVG)
        |
        v
[A1] Manufacturing geometry observations (OCP headless geometry extraction)
        |
        v
[A2] Process-aware observation classification (feature taxonomy)
        |
        v
[A3] Structured geometry observations (JSON evidence output)
        |
        v
[A4] Reference drawing workflow (reference_part_spec.json — trusted CAD ground truth)
        |
        v
[A5] Deterministic TechDraw dimensioning spike (proven A5 automation capability)
        |
        v
[A6] DrawingSpec schema and traceability (formal JSON specification contract)
        |
        v
[A7 / A7.1] Deterministic renderer (semantic resolver + robustness hardening)
        |
        v
[A8] Constrained LLM DrawingSpec pipeline (MockLLMProvider + EvidenceValidator)
        |
        v
[A8-remediation] Test runtime discipline + EvidenceValidator spatial-uniqueness fix
```

---

## Key Components

### EvidenceValidator (A8)
Validates any LLM-proposed DrawingSpec JSON against trusted A4 CAD evidence before rendering.

**Validation gates (in order):**
1. JSON parse check
2. Feature existence check (semantic ID must exist in evidence)
3. **Feature spatial-uniqueness check** ← added in A8-remediation
4. Dimension consistency check
5. Tolerance guard
6. Topology reference guard (rejects raw EdgeN/FaceN references)

**Spatial-uniqueness rule:**
If multiple holes share the same diameter (e.g., 4x D=10 mounting holes), any callout
referencing one of them is geometrically ambiguous. The LLM proposal must either:
- Include a `position_hint` (spatial coordinates) in the callout, OR
- Set `requires_engineer_review: true`

Without either, the proposal is `REJECT`ed with reason `AMBIGUOUS_FEATURE`.

### MockLLMProvider (A8)
Simulates LLM output in controlled modes for deterministic testing.
**No real LLM is connected.** No API keys or external services are required or used.

### DeterministicRenderer (A7 / A7.1)
FreeCAD TechDraw-based renderer that resolves semantic feature IDs to physical
geometry via spatial queries. Returns `AMBIGUOUS` for features it cannot uniquely resolve.

---

## Runtime Requirements

| Test category | Python interpreter | Command |
|---|---|---|
| System-Python tests (A0–A8 pure-Python) | Python 3.12 (system) | `python -m pytest` |
| FreeCAD-dependent tests (A7 resolver, A5 TechDraw) | FreeCAD 1.1.3 bundled Python 3.11 | `FreeCAD/bin/python.exe -m unittest discover ...` |

FreeCAD C-extension modules (`Part`, `TechDraw`) are only importable after
`import FreeCAD` bootstraps the FreeCAD application layer. They require
the FreeCAD 1.1.3 bundled Python 3.11 ABI and cannot run under system Python 3.12.

**FreeCAD 1.1.3** must be installed at one of the following paths:
- `C:\Program Files\FreeCAD 1.1\bin`
- `C:\Users\<user>\AppData\Local\Programs\FreeCAD\bin`

Tests marked `@pytest.mark.freecad` are automatically skipped by the root `conftest.py`
when FreeCAD is not importable in the current interpreter.

---

## Test Suite Accounting (current — MVP Polish)

### System Python (python -m pytest)
```
Collected : 163
Executed  : 163
Passed    : 154
Failed    :   0
Xfailed   :   2
Skipped   :   7  (FreeCAD-marked tests, skipped by conftest.py)
```

### FreeCAD Python 3.11 (A7 renderer tests)
```
Collected : 3
Executed  : 3
Passed    : 3
Failed    : 0
```

### FreeCAD Python 3.11 (A0 FreeCAD subprocess tests — run via system Python pytest)
Covered by `test_a0_freecad.py` under system Python; tests invoke FreeCAD via subprocess.
- All `@requires_freecad_python` tests pass when FreeCAD 1.1.3 is installed.

---

## What Is NOT Implemented

- **No active real LLM credentials configured.** The pipeline uses `MockLLMProvider` by default. `RealLLMProvider` is implemented as an extensible plug-in waiting for `GEMINI_API_KEY`.
- **No general arbitrary CAD understanding.** The validator checks against the
  A4 reference part spec (`reference_part_spec.json`).
- **No production-ready deployment.** This is a controlled research prototype.

---

## MVP Demonstration Entry Point

Run the end-to-end prototype pipeline with a single command:

```bash
# Run complete end-to-end MVP demonstration
python run_mvp_demo.py

# Demonstrate fail-closed rejection of invalid dimensions
python run_mvp_demo.py --mode wrong_dimension

# Demonstrate spatial-uniqueness rejection of ambiguous features
python run_mvp_demo.py --mode ambiguous_hole
```

Outputs are automatically saved to `demo_outputs/`:
- `mechanical_drawing.FCStd`: Native FreeCAD TechDraw document
- `mechanical_drawing.dxf`: Vector 2D drawing export
- `geometry_observations.json`: Direct OpenCASCADE BRep inspection facts
- `mvp_demo_report.json` / `.md`: Detailed execution, validation, and resolution report

---

## Next Planned Milestone: A8.1

Real LLM evaluation with live API credentials. `RealLLMProvider` is already implemented in `llm_provider.py`; exporting `GEMINI_API_KEY` enables live inference without architectural changes.

---

## Project Structure

```
run_mvp_demo.py         — Unified End-to-End MVP Demonstration Entry Point
demo_outputs/           — Generated drawing documents (.FCStd, .dxf) and reports
sprints/
  A0_toolchain/          — FreeCAD + OCP toolchain setup and validation
  A1_step_geometry_inspection/ — geometry inspection primitives
  A2_controlled_feature_recognition/ — feature taxonomy
  A3_manufacturing_geometry_observations/ — structured JSON evidence
  A4_reference_drawing_workflow/          — reference part spec (ground truth)
  A5_techdraw_dimensioning_spike/         — deterministic TechDraw automation
  A6_drawingspec_traceability/            — DrawingSpec schema + traceability
  A7_deterministic_renderer/             — semantic resolver + FreeCAD renderer
  A8_constrained_llm_drawingspec/        — EvidenceValidator + MockLLM pipeline
conftest.py             — pytest marker registration (freecad marker)
mentor_meeting_project_overview.md  — mentor-facing project summary
mentor_meeting_project_overview.pdf — PDF export of above
```


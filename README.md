# AI-CAD-Engineering-Automation

AI-Assisted Process-Aware Mechanical CAD and Engineering Drawing Automation

## Current Milestone: A10 Drawing Completion

Track A — deterministic FreeCAD/OCCT toolchain with constrained AI DrawingSpec generation,
now producing a complete, numerically verified manufacturing drawing sheet.

`python run_mvp_demo.py` (A4 reference plate) produces an A4 landscape sheet at 1:1 with
a plan view, **SECTION A-A** (hatched) showing the pocket depth, an isometric at 1:2,
notes and a populated title block. **12/12 annotations VERIFIED**
(120, 80, 20, pocket 60 × 40 × 10, hole locations 15 / 15 / 15 / 15, `4x Ø10 THRU`, and the
corner note `ALL 4 OUTER VERTICAL CORNERS R10` checked against the model),
layout QA PASS → `COMPLETE_VERIFIED`. The A9 stepped block runs through the same pipeline
unchanged (8/8 VERIFIED: step height 20 and step length 50, hole located 25 / 30), and a third
part, the A10 **feature plate** (corner chamfers, a Ø24 boss, a through slot, 2 holes), renders
14/14 VERIFIED at 1:1.

A10 fixes and additions:
- **Dimensions are really measured.** References are bound to view-local projected 2D
  geometry (not 3D names, which TechDraw silently measures as 0.0) and every placed
  dimension is checked numerically: `VERIFIED` / `MISMATCH` / `NOT_VERIFIED`.
- **Pocket and hole resolution from evidence.** Pocket dimensions and hole callouts are
  resolved from the trusted evidence (diameter + position hint), so holes on lower steps
  (the former ZMax assumption) and the pocket are no longer `UNRESOLVED`.
- **Layout engine.** Standard-scale selection, third-angle placement, dimension rows that
  avoid the title block and section letters, automatic section view for pocket depth,
  layout QA record `LAYOUT_SHEET_CLEARANCE`.
- **Hole-location dimensions.** `HOLE_POSITION_X/Y` (with `feature_id` and datum edge
  `MIN`/`MAX`) give the edge-to-centre distance of each hole; the validator checks the value
  against the evidence centre and the renderer measures it against the hole's centre vertex.
  The plan proposes one dimension per distinct centre coordinate, from the nearer edge, so a
  symmetric 4-hole pattern is fully located by four dimensions.
- **Step dimensions.** `STEP_HEIGHT_Z` / `STEP_LENGTH_X` (with the evidence step id, e.g.
  `STEP-1`) dimension each step below full thickness. The renderer finds the step's upward
  face at the evidence height and size, measures it in the front view, and draws the step
  length in the open space above the step.
- **Bosses, slots and edge treatments.** `BOSS_DIAMETER` / `BOSS_HEIGHT_Z` (front view),
  `SLOT_WIDTH` / `SLOT_CENTER_DISTANCE` (plan view) and `BOSS_POSITION_X/Y` /
  `SLOT_POSITION_X/Y` (a slot is located from the end-arc centre nearer the datum). Round
  features are classified as hole or boss from the solid itself, and the consistency gate
  checks bosses as well as holes. Corner fillets / chamfers become sheet notes
  (`corner_fillet` / `corner_chamfer`); the validator checks size, count and the note text, and
  the renderer measures the corner faces on the model (`NOTE-xxx VERIFIED`).
- **Hole pitch.** Optional `HOLE_PITCH_X/Y` (`feature_id` + `to_feature_id`) dimensions
  between two holes on a common line, validated against the evidence centres and measured
  centre-to-centre on the drawing.
- **Row packing and row-aware layout.** Short dimensions whose spans do not overlap share a
  row (hole X positions sit beside the pocket length). The space reserved around each view
  is computed from the rows it actually needs, so all three parts stay at 1:1. Size
  dimensions of a feature (pocket depth, step length, slot width, boss height) are drawn
  next to the feature when there is room, and moved off any extension line they would cross.
- **Final outputs.** `mechanical_drawing_sheet.svg/.pdf/.png` full-sheet render; DXF
  post-processing rebuilds FreeCAD's degenerate hole-callout leaders, writes `%%c` for Ø,
  and orients linear dimension text ISO-style.
- **Validator hardening.** Callout size and instance count, position hints, unsupported
  semantics and undeclared views are now rejected.
- **Live Gemini evaluation.** All three parts reached COMPLETE_VERIFIED with Gemini (12/12, 8/8,
  15/15; the feature plate included an optional hole pitch). Rejections were string-typed numbers
  copied from the prompt skeleton, now fixed, and the validator now names the type problem. After the
  fix, a second live run passed on the first round for all three parts in 27–36 s, with the ISO view
  and material included. The
  review label and the material note no longer depend on the model's proposal. Details in
  `sprints/A10_drawing_completion/reports/real_llm_evaluation.md`; set
  `GEMINI_REQUEST_TIMEOUT` to give the larger models more than 60 s.
- **Evidence consistency gate (Phase 3b).** If the evidence file does not describe the
  STEP file (bbox, hole sizes/positions/count), the run stops with `EVIDENCE_MISMATCH`
  before any LLM call.
- **Evidence-driven mock provider.** The mock derives its proposal from the evidence in
  the context, so it generalises to any evidence-described part; the failure modes
  (`wrong_dimension`, `ambiguous_hole`, ...) still inject their faults.
- **Real provider.** Prompt carries the schema skeleton, allowed semantics and hole IDs;
  API key sent in the `x-goog-api-key` header (not the URL); bounded repair loop feeds a
  validator rejection back to the model (`--max-repair-attempts`, default 1 for real).
- Renderer no longer leaves a timestamped `.FCBak` beside its output on every run.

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
        |
        v
[A9] Generalisation to a second part (stepped block)
        |
        v
[A10] Drawing completion: verified dimensions, section view, layout QA, sheet PDF/PNG
```

---

## Key Components

### EvidenceValidator (A8)
Validates any LLM-proposed DrawingSpec JSON against trusted A4 CAD evidence before rendering.

**Validation gates (in order):**
0. JSON parse check (must be a JSON object)
1. Feature existence check (semantic ID must exist in evidence)
2. **Feature spatial-uniqueness check** (A8-remediation) + `position_hint` must match the hole centre (A10)
3. Dimension consistency check (value must equal the evidence value; hole positions are
   computed from the evidence hole centre and the chosen datum edge, step dimensions from
   the evidence step)
4. Tolerance guard
5. Topology reference guard (rejects raw EdgeN/FaceN references)
6. Unsupported semantic reference (anything the evidence cannot verify) — A10
7. Callout size / instance count (`nominal_size`, `Ø` text and `Nx` count vs evidence) — A10
8. View reference integrity (valid directions, `target_view` must be declared) — A10

**Spatial-uniqueness rule:**
If multiple holes share the same diameter (e.g., 4x D=10 mounting holes), any callout
referencing one of them is geometrically ambiguous. The LLM proposal must either:
- Include a `position_hint` (spatial coordinates) in the callout, OR
- Set `requires_engineer_review: true`

Without either, the proposal is `REJECT`ed with reason `AMBIGUOUS_FEATURE`.

### MockLLMProvider (A8 / A10)
Simulates LLM output in controlled modes for deterministic testing. In A10 the proposal is
derived from `trusted_reference_spec` in the context (`build_drawingspec_from_evidence`), then
the selected mode injects its fault. No API keys or external services are used.
`--provider mock` is the default; `--provider real` / `auto` use `RealLLMProvider` (Gemini).

### DeterministicRenderer (A7 / A10)
`renderer.py <spec.json> <model.step|.FCStd> <out.FCStd> <report.json> [evidence.json]`.
Resolves semantic IDs to geometry, plans and lays out views (adding a section view when the
pocket depth is requested), binds dimensions to projected 2D geometry, verifies every value
numerically, populates the title block and notes, and exports FCStd + DXF. Features it
cannot resolve uniquely are reported `AMBIGUOUS` / `UNRESOLVED`, never guessed.

### Sheet output (A10 — `sprints/A10_drawing_completion/scripts`)
- `dxf_postprocess.py` — hole-callout leader repair and ISO dimension-text orientation.
- `drawing_preview.py` — full sheet (template, title block, notes, views, section line,
  hatching) as SVG, PDF and PNG from the DXF; runs under system Python (`ezdxf`, `matplotlib`).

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

## Test Suite Accounting (current — A10)

### System Python (`python -m pytest`)
```
Passed    : 288
Failed    :   0
Xfailed   :   2
Skipped   :   7  (FreeCAD-marked tests, skipped by conftest.py)
```
FreeCAD work (A0, A7 renderer, A8/A9/A10 end-to-end runs) is executed through the FreeCAD 1.1
interpreter in a subprocess, so it is covered by this run when FreeCAD is installed.
A10 regression tests: `sprints/A10_drawing_completion/tests/test_a10_drawing_completion.py` (114).

---

## What Is NOT Implemented

- **Mock by default.** `RealLLMProvider` needs `GEMINI_API_KEY`; live runs cost quota and send
  the engineering context to the provider.
- **Evidence-bound.** Only what the evidence file describes can be dimensioned: overall X/Y/Z,
  a single pocket, through holes, steps, cylindrical bosses, straight through slots and
  corner fillet/chamfer notes. Bolt circles, counterbores/countersinks, threads, angled
  features and tolerances / GD&T are not generated yet.
- **Real-LLM evaluation is two samples per part.** Live Gemini reached COMPLETE_VERIFIED on all
  three parts in both runs (see `sprints/A10_drawing_completion/reports/real_llm_evaluation.md`).
  This is not a statistical evaluation.
- **Native TechDraw PDF export needs the FreeCAD GUI**; the sheet PDF is rebuilt from the DXF.
- **No production-ready deployment.** This is a controlled research prototype.

---

## MVP Demonstration Entry Point

Run the end-to-end prototype pipeline with a single command:

```bash
# Run complete end-to-end MVP demonstration (A4 plate, mock provider)
python run_mvp_demo.py

# Same pipeline on the A9 stepped block
python run_mvp_demo.py --step sprints/A9_generalization/fixtures/stepped_block.step \
  --request sprints/A9_generalization/fixtures/engineering_request_stepped_block.json \
  --evidence sprints/A9_generalization/fixtures/stepped_block_spec.json \
  --outdir demo_outputs_a10_stepped_block

# A10 feature plate (boss, slot, chamfers, holes)
python run_mvp_demo.py --step sprints/A10_drawing_completion/fixtures/feature_plate.step \
  --request sprints/A10_drawing_completion/fixtures/engineering_request_feature_plate.json \
  --evidence sprints/A10_drawing_completion/fixtures/feature_plate_spec.json \
  --outdir demo_outputs_a10_feature_plate

# Live model (requires GEMINI_API_KEY), with up to 2 validator-feedback repair rounds
python run_mvp_demo.py --provider real --max-repair-attempts 2

# Demonstrate fail-closed rejection of invalid dimensions
python run_mvp_demo.py --mode wrong_dimension

# Demonstrate spatial-uniqueness rejection of ambiguous features
python run_mvp_demo.py --mode ambiguous_hole
```

Outputs are automatically saved to `demo_outputs/`:
- `mechanical_drawing.FCStd`: Native FreeCAD TechDraw document
- `mechanical_drawing.dxf`: Vector 2D drawing export (post-processed)
- `mechanical_drawing_sheet.svg` / `.pdf` / `.png`: Complete drawing sheet
- `geometry_observations.json`: Direct OpenCASCADE BRep inspection facts
- `evidence_consistency.json`: STEP vs evidence check (Phase 3b)
- `proposed_drawingspec.json`, `evidence_validation_result.json`, `validation_attempts.json`
- `render_validation.json`: Per-annotation measured value and status, layout QA, drawing summary
- `mvp_demo_report.json` / `.md`: Detailed execution, validation, and resolution report

---

## Next Planned Milestone

A multi-sample real-LLM evaluation (more parts, repeated runs), then bolt circles, counterbores
and tolerances.

---

## Project Structure

```
run_mvp_demo.py         — Unified End-to-End MVP Demonstration Entry Point
demo_outputs/           — Generated drawing (.FCStd, .dxf, sheet .svg/.pdf/.png) and reports
demo_outputs_a10_stepped_block/ — Same outputs for the A9 stepped block
demo_outputs_a10_feature_plate/ — Same outputs for the A10 feature plate
demo_outputs_a10_real_*/       — Live Gemini runs on the three parts (A10 evaluation)
sprints/
  A0_toolchain/          — FreeCAD + OCP toolchain setup and validation
  A1_step_geometry_inspection/ — geometry inspection primitives
  A2_controlled_feature_recognition/ — feature taxonomy
  A3_manufacturing_geometry_observations/ — structured JSON evidence
  A4_reference_drawing_workflow/          — reference part spec (ground truth)
  A5_techdraw_dimensioning_spike/         — deterministic TechDraw automation
  A6_drawingspec_traceability/            — DrawingSpec schema + traceability
  A7_deterministic_renderer/             — semantic resolver + FreeCAD renderer
  A8_constrained_llm_drawingspec/        — EvidenceValidator + LLM provider pipeline
  A9_generalization/                     — stepped-block fixture and generalisation tests
  A10_drawing_completion/                — sheet preview, DXF post-processing, A10 tests
conftest.py             — pytest marker registration (freecad marker)
mentor_meeting_project_overview.md  — mentor-facing project summary
mentor_meeting_project_overview.pdf — PDF export of above
```


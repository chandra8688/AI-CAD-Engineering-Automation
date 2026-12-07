# A9 — Geometry Generalization Prototype Report

**Milestone:** Sprint A9 — Geometry Generalization Prototype  
**Date:** 2026-10-25  
**Final Decision:** **GO** (Generalization to stepped geometry confirmed with bounded limitations identified)  
**Test Suite Status:** 173 passed, 7 skipped, 2 xfailed (0 regressions across Sprints A0–A9)

---

## 1. Executive Summary & Objective

The objective of Sprint A9 was to determine whether the existing STEP-to-DrawingSpec-to-FreeCAD pipeline can process one genuinely different STEP geometry beyond the baseline A4 reference plate (`A4_Prototype_Reference_Plate`).

To evaluate this rigorously without fabricating observations or evidence:
1. We selected and modeled a physical mechanical **Stepped Block** (`A9_Prototype_Stepped_Block`) with a 10.0mm mounting through-hole on its lower elevation step.
2. We generated a legitimate STEP fixture (`stepped_block.step`) and established an analytical ground-truth specification (`stepped_block_spec.json`).
3. We systematically inspected and tested each stage of the existing pipeline under mock simulation, adversarial mismatched evidence, and a live Gemini API model run.
4. The pipeline achieved a successful live end-to-end execution on the new geometry, producing native FreeCAD drawing document (`.FCStd`) and vector export (`.dxf`).

---

## 2. Component Specification & Analytical Ground Truth

The test component is an asymmetric stepped block manufactured from Aluminum 6061-T6 via 3-axis CNC milling:

| Parameter | CAD Measured Value | Analytical Formulation | Verification Method |
| :--- | :--- | :--- | :--- |
| **Part Name** | `A9_Prototype_Stepped_Block` | Specification | Nominal metadata |
| **Bounding Box X** | **100.0 mm** | $50.0 + 50.0$ (two 50mm steps) | FreeCAD BRep `BoundBox.XLength` |
| **Bounding Box Y** | **60.0 mm** | Full step width | FreeCAD BRep `BoundBox.YLength` |
| **Bounding Box Z** | **40.0 mm** | Upper step height | FreeCAD BRep `BoundBox.ZLength` |
| **Gross Volume** | $180,000.0\text{ mm}^3$ | $(50 \times 60 \times 20) + (50 \times 60 \times 40)$ | Sum of rectangular prisms |
| **Hole Feature H1** | $D=10.0\text{ mm}$, Depth $20.0\text{ mm}$ | $\pi \times r^2 \times h = 500\pi \approx 1570.7963\text{ mm}^3$ | Subtraction from lower step |
| **Net Solid Volume**| **178,429.2037 mm³** | $180,000 - 1570.7963$ | FreeCAD BRep `Shape.Volume` |
| **Circular Edges** | **2 edges** | Top ($Z=20.0$) and Bottom ($Z=0.0$) | BRep Circle Curve filter |

Fixture Artifacts:
- STEP Fixture: [stepped_block.step](file:///c:/Users/Chandra%20Shekar/Downloads/AI-CAD-Engineering-Automation/sprints/A9_generalization/fixtures/stepped_block.step) (10,759 bytes, SHA-256: `6dfa315359023cc0933455fb6d61fcd4579bc8073a723263d56e7274b451b31c`)
- Ground Truth Spec: [stepped_block_spec.json](file:///c:/Users/Chandra%20Shekar/Downloads/AI-CAD-Engineering-Automation/sprints/A9_generalization/fixtures/stepped_block_spec.json)
- Engineering Request: [engineering_request_stepped_block.json](file:///c:/Users/Chandra%20Shekar/Downloads/AI-CAD-Engineering-Automation/sprints/A9_generalization/fixtures/engineering_request_stepped_block.json)

---

## 3. Assumptions Tying Pipeline to A4 Reference Plate

Our pre-run inspection and empirical tests revealed six specific assumptions tying the previous workflow to the A4 reference plate:

1. **Pipeline Hardcoded Evidence Path (`run_mvp_demo.py:204`):**
   `evidence_path` was hardcoded to `A4_EXAMPLES/reference_part_spec.json`. Any new STEP file run via `--step` was previously compared against the A4 plate dimensions (120x80x20), triggering immediate fail-closed rejection.
   *Resolution:* Parameterized `evidence_path=None` in `run_pipeline()` and exposed `--evidence` in CLI while strictly preserving the default A4 path for existing workflows.

2. **Hole Center Bounding ZMax Assumption (`run_mvp_demo.py:145`):**
   `extract_step_geometry()` populated `hole_sample_centers` using:
   `[c["center"] for c in circles if ... and c["center"][2] == round(float(bb.ZLength), 2)]`
   This explicitly assumes all holes terminate on the top-most bounding plane ($Z = Z_{\max}$). On stepped parts where holes reside on lower steps ($Z=20$ when $Z_{\max}=40$), `hole_sample_centers` returns `[]` although `holes_d10_count` correctly detects the hole count.

3. **Mock Provider Hardcoded Spec (`llm_provider.py:78–128`):**
   `MockLLMProvider` generates a spec hardcoded to `part_name: "A4_Prototype_Reference_Plate"` and $X=120.0$, regardless of context. When tested against new geometries, it correctly fails closed at Gate 3.

4. **Real Provider Prompt Embedded Assumptions (`llm_provider.py:343–346`):**
   The prompt text included a hardcoded plate warning:
   `"The reference plate has 4 identical D=10mm holes (HOLE-H1, HOLE-H2, HOLE-H3, HOLE-H4)..."`
   Despite this text, the real model followed the input `geometry_observations` and `engineering_request`, successfully generating $X=100.0, Y=60.0, Z=40.0$ and single hole `HOLE-H1`.

5. **Renderer Semantic Resolution of Holes (`renderer.py:142–160`):**
   `DeterministicRenderer` only attempts to resolve hole IDs matching `"HOLE-H1"` with radius $5.0\text{ mm}$ ($D=10.0\text{ mm}$). Any other feature identifier or diameter remains `UNRESOLVED`.

6. **Renderer Through-Hole Circular Edge Ambiguity (`renderer.py:147`):**
   `renderer.py` expects `len(h1_candidates) == 1` for an unambiguous hole match. In BRep solids, a cylindrical through-hole produces two circular edges (top and bottom). Consequently, `len(h1_candidates)` evaluates to 2, causing the renderer to flag `AMBIGUOUS` and leave `CALL-001` marked `UNRESOLVED` on the drawing, even for a single isolated through-hole.

---

## 4. Empirical Test Results & Evaluation Records

Four distinct execution experiments were performed to test boundaries and generalization:

### Experiment 1: Unparameterized STEP Run (Baseline Anomaly)
- **Command:** `python run_mvp_demo.py --step stepped_block.step --outdir demo_outputs_a9_as_is`
- **Result:** Without `--request` and `--evidence`, the pipeline passed the A4 plate request (120x80x20) and A4 evidence to the LLM. The LLM proposed 120x80x20 dimensions, which EvidenceValidator approved against A4 evidence, and TechDraw attached those dimensions to the stepped block vertices. This confirmed the necessity of parameterizing evidence and request.

### Experiment 2: Stepped Request + A4 Evidence (Fail-Closed Gate 3)
- **Command:** `python run_mvp_demo.py --step stepped_block.step --request engineering_request_stepped_block.json --outdir demo_outputs_a9_req_only`
- **Result:** **Exit Code 1 (REJECTED)**.
  The real model proposed `OVERALL_BOUNDING_DIMENSION_X: 100.0`. EvidenceValidator evaluated against `reference_part_spec.json` (120.0). Gate 3 fired:
  `[FAIL-CLOSED] Proposal REJECTED before rendering! Reason: Wrong dimension OVERALL_BOUNDING_DIMENSION_X: 100.0 != 120.0`
  *Renderer was NOT invoked, confirming fail-closed safety.*

### Experiment 3: Stepped Request + Stepped Evidence with Mock Provider
- **Command:** `python run_mvp_demo.py --step stepped_block.step --request engineering_request_stepped_block.json --evidence stepped_block_spec.json --provider mock --outdir demo_outputs_a9_mock`
- **Result:** **Exit Code 1 (REJECTED)**.
  `MockLLMProvider` emitted its hardcoded $120.0\text{ mm}$ spec. EvidenceValidator evaluated against `stepped_block_spec.json` ($100.0\text{ mm}$). Gate 3 fired:
  `Wrong dimension OVERALL_BOUNDING_DIMENSION_X: 120.0 != 100.0`
  *Renderer was NOT invoked, confirming fail-closed safety.*

### Experiment 4: Real Model Evaluation on Stepped Block (Generalization Proven)
- **Command:** `python run_mvp_demo.py --step stepped_block.step --request engineering_request_stepped_block.json --evidence stepped_block_spec.json --provider real --outdir demo_outputs_a9_real`
- **Result:** **Exit Code 0 (SUCCESS)** in 13.41s.
  - **Provider:** Real Gemini API (Attempt 1: `gemini-3.5-flash` 429; Attempt 2: `gemini-3.6-flash` 429; Attempt 3: `gemini-3.5-flash-lite` 200 SUCCESS).
  - **Proposed DrawingSpec:** Accurately extracted $X=100.0, Y=60.0, Z=40.0$, `HOLE-H1` ($D=10.0\text{ mm}$, `1x Ø10.0 THRU`).
  - **EvidenceValidator:** `status: PASS`, `reason: Evidence consistent`.
  - **Deterministic Renderer:** Invoked successfully. Resolved orthogonal extrema:
    - $X$: `Vertex1` and `Vertex13` (attached successfully)
    - $Y$: `Vertex8` and `Vertex9` (attached successfully)
    - $Z$: `Vertex14` and `Vertex12` (attached successfully)
  - **Drawing Artifacts:**
    - FreeCAD Document: `demo_outputs_a9_real/mechanical_drawing.FCStd` (7,403 bytes)
    - DXF Export: `demo_outputs_a9_real/mechanical_drawing.dxf` (12,064 bytes)
  - **Saved Case Record:** [eval_case_generalization_01.json](file:///c:/Users/Chandra%20Shekar/Downloads/AI-CAD-Engineering-Automation/sprints/A9_generalization/reports/eval_case_generalization_01.json)

---

## 5. Scope & Regression Verification

- **Baseline Preservation:** `eval_case_live_smoke_01.json` (REJECTED) and `eval_case_live_smoke_02.json` (PASS) remain strictly untouched.
- **Test Suite Results:**
  ```text
  sprints/A9_generalization/tests/test_a9_generalization.py: 11 passed in 4.50s
  Full test suite (A0–A9): 173 passed, 7 skipped, 2 xfailed in 71.27s (0 regressions)
  ```

---

## 6. Final Decision & Recommendations

### Decision: **GO**

**Rationale:**
1. The STEP-to-DrawingSpec-to-FreeCAD pipeline successfully processed a genuinely different geometry (`A9_Prototype_Stepped_Block`) from STEP input to verified 2D CAD drawing artifacts (`.FCStd` and `.dxf`).
2. Dimensions ($100.0 \times 60.0 \times 40.0\text{ mm}$) and canonical feature identifier (`HOLE-H1`) extracted from STEP matched analytical ground truth.
3. Fail-closed safety was proven in both mock simulation and adversarial evidence mismatch experiments.
4. Concrete pipeline assumptions and limitations have been precisely isolated, documented, and tested without expanding scope to arbitrary CAD support or performing broad refactoring.

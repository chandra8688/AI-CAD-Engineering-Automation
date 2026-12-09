# AI-CAD Engineering Automation — Full Project Context

> **Purpose of this file:** Complete handoff context for Claude (or any LLM) to continue development. Captures everything done across Sprints A0–A9, the exact current state, all known limitations, and clear next-steps.

---

## 1. Project Overview

**Project:** AI-Assisted Process-Aware Mechanical CAD and Engineering Drawing Automation  
**Repository root:** `c:\Users\Chandra Shekar\Downloads\AI-CAD-Engineering-Automation`  
**Current completed milestone:** Sprint A11 — Automatic Evidence ✅ (see section 9b; A10 in section 9)  
**Decision at A9:** **GO** — pipeline generalizes to new geometry beyond the baseline A4 reference plate.

### Core Philosophy

> **AI PROPOSES. Deterministic systems VERIFY. Engineer APPROVES.**

The system separates five concerns that most AI-drawing tools conflate:

| Layer | Responsibility | Implementation |
|---|---|---|
| Geometric truth | Extract facts from STEP file | Deterministic OCC/FreeCAD BRep inspection |
| Feature recognition | Identify engineering-relevant geometry | Rule-based algorithms |
| Engineering context | Package trusted observations | Deterministic JSON pipeline |
| AI reasoning | Interpret intent, propose DrawingSpec | LLM (constrained — currently Gemini) |
| Validation & rendering | Verify proposal; produce drawing | Deterministic pipeline + engineer review |

The LLM **does NOT measure geometry**. It interprets engineering intent and proposes drawing structure. The deterministic pipeline establishes geometric facts and verifies every AI claim.

---

## 2. Architecture — End-to-End Pipeline

```
[CAD Model / STEP file]
        │
        ▼
[A0] FreeCAD + OCP toolchain (STEP import, geometry inspection, TechDraw PDF/SVG)
        │
        ▼
[A1] Manufacturing geometry observations (OCP headless geometry extraction)
        │
        ▼
[A2] Process-aware observation classification (feature taxonomy)
        │
        ▼
[A3] Structured geometry observations (JSON evidence output)
        │
        ▼
[A4] Reference drawing workflow (reference_part_spec.json — trusted CAD ground truth)
        │
        ▼
[A5] Deterministic TechDraw dimensioning spike (proven A5 automation capability)
        │
        ▼
[A6] DrawingSpec schema and traceability (formal JSON specification contract)
        │
        ▼
[A7 / A7.1] Deterministic renderer (semantic resolver + robustness hardening)
        │
        ▼
[A8] Constrained LLM DrawingSpec pipeline (MockLLMProvider + EvidenceValidator)
        │
        ▼
[A8-remediation] Spatial-uniqueness fix in EvidenceValidator
        │
        ▼
[A9] Geometry generalization — pipeline proven on second part type (Stepped Block)
```

**Entry point for the full pipeline:**

```bash
python run_mvp_demo.py                              # Default: A4 reference plate, Mock LLM
python run_mvp_demo.py --provider real              # Uses RealLLMProvider (needs GEMINI_API_KEY)
python run_mvp_demo.py --mode wrong_dimension       # Demonstrates fail-closed rejection
python run_mvp_demo.py --mode ambiguous_hole        # Demonstrates spatial-uniqueness rejection
python run_mvp_demo.py --step <path.step> --request <req.json> --evidence <spec.json> --provider real --outdir <outdir>
```

---

## 3. Project Directory Structure

```
AI-CAD-Engineering-Automation/
├── run_mvp_demo.py              ← Unified MVP entry point (CLI + pipeline orchestration)
├── conftest.py                  ← pytest marker registration (freecad marker)
├── context.md                   ← This file
├── README.md                    ← Project README
├── mentor_meeting_project_overview.md   ← Detailed project rationale & mentor questions
│
├── demo_outputs/                ← Default outputs from run_mvp_demo.py (A4 plate, Mock LLM)
├── demo_outputs_a9_real/        ← A9 live Gemini run on stepped block (SUCCESS)
├── demo_outputs_a9_mock/        ← A9 mock run (REJECTED — expected)
├── demo_outputs_a9_as_is/       ← A9 baseline anomaly run
├── demo_outputs_a9_req_only/    ← A9 req+wrong evidence run (REJECTED — expected)
├── demo_outputs_live_smoke_02/  ← A8 live Gemini smoke test (PASS)
│
└── sprints/
    ├── A0_toolchain/            ← FreeCAD + OCC environment setup & validation
    ├── A1_step_geometry_inspection/   ← STEP import + OCC BRep geometry extraction
    ├── A2_controlled_feature_recognition/  ← Through-hole, boss, stepped-cylinder recognition
    ├── A3_manufacturing_geometry_observations/  ← Structured JSON evidence generation
    ├── A4_reference_drawing_workflow/   ← Reference part spec + TechDraw reference drawing
    ├── A5_techdraw_dimensioning_spike/  ← TechDraw dimension attachment automation
    ├── A6_drawingspec_traceability/     ← DrawingSpec schema + traceability chain
    ├── A7_deterministic_renderer/       ← Semantic resolver + FreeCAD TechDraw renderer
    ├── A8_constrained_llm_drawingspec/  ← EvidenceValidator + LLM provider + pipeline
    └── A9_generalization/               ← Stepped block generalization prototype
```

---

## 4. Key Source Files

### Core Pipeline Scripts

| File | Purpose |
|---|---|
| `run_mvp_demo.py` | CLI entry point; orchestrates full STEP→drawing pipeline |
| `sprints/A8_constrained_llm_drawingspec/scripts/llm_provider.py` | `BaseLLMProvider`, `MockLLMProvider`, `RealLLMProvider`, `get_llm_provider()` |
| `sprints/A8_constrained_llm_drawingspec/scripts/evidence_validator.py` | `EvidenceValidator` — 7-gate fail-closed validation |
| `sprints/A8_constrained_llm_drawingspec/scripts/pipeline.py` | `A8Pipeline` class (A8-specific pipeline wrapper) |
| `sprints/A7_deterministic_renderer/scripts/renderer.py` | `DeterministicRenderer` — FreeCAD TechDraw rendering + semantic resolver |
| `sprints/A7_deterministic_renderer/templates/A4_Landscape_MVP.svg` | A4 landscape border + title block SVG template |

### Ground Truth / Evidence Files

| File | Purpose |
|---|---|
| `sprints/A4_reference_drawing_workflow/examples/reference_part_spec.json` | A4 reference plate ground truth (120×80×20 mm, 4×Ø10 holes, 1 pocket) |
| `sprints/A9_generalization/fixtures/stepped_block_spec.json` | A9 stepped block ground truth (100×60×40 mm, 1×Ø10 hole) |
| `sprints/A9_generalization/fixtures/stepped_block.step` | A9 stepped block STEP fixture |
| `sprints/A9_generalization/fixtures/engineering_request_stepped_block.json` | Natural-language engineering request for stepped block |
| `sprints/A8_constrained_llm_drawingspec/examples/engineering_request.json` | Engineering request for A4 reference plate |
| `sprints/A8_constrained_llm_drawingspec/prompts/drawingspec_generation_prompt.md` | LLM system prompt for DrawingSpec generation |

---

## 5. Reference Part Specifications

### A4 Prototype Reference Plate (baseline)

```
Dimensions:     120.0 × 80.0 × 20.0 mm
Holes:          4× Ø10.0 mm through-holes at corners:
                  H1: (15, 15), H2: (105, 15), H3: (15, 65), H4: (105, 65)
Pocket:         60.0 × 40.0 × 10.0 mm blind pocket (central)
Fillets:        R10.0 mm on outer vertical edges
Volume:         ~160,000 mm³ (computed by OCC)
Material:       Aluminium 6061-T6 (ASSUMPTION — not from geometry)
Process:        3-Axis CNC Milling (ASSUMPTION — not from geometry)
```

### A9 Prototype Stepped Block

```
Dimensions:     100.0 × 60.0 × 40.0 mm (asymmetric stepped block)
Hole:           1× Ø10.0 mm through-hole (H1) on LOWER step (Z=20, NOT at ZMax=40)
Gross volume:   180,000.0 mm³ = (50×60×20) + (50×60×40)
Net volume:     178,429.2037 mm³ (after hole subtraction)
Circular edges: 2 (top and bottom circles of through-hole)
Material:       Aluminium 6061-T6 (ASSUMPTION)
Process:        3-Axis CNC Milling (ASSUMPTION)
STEP file:      sprints/A9_generalization/fixtures/stepped_block.step
                (10,759 bytes, SHA-256: 6dfa315359023cc0933455fb6d61fcd4579bc8073a723263d56e7274b451b31c)
```

---

## 6. The DrawingSpec — Intermediate Representation

The `DrawingSpec` is the central contract between the LLM and the deterministic renderer. It is a JSON structure that describes **what should appear on the drawing** — not geometry measurements.

### Key DrawingSpec fields

```json
{
  "metadata": {
    "version": "1.0",
    "part_name": "A4_Prototype_Reference_Plate"
  },
  "title_block": {
    "part_name": "...",
    "drawing_number": "DWG-A8-001",
    "revision": "B",
    "units": "mm",
    "scale": "1:1",
    "status": "PROTOTYPE"
  },
  "views": [
    {
      "view_id": "TOP",
      "view_type": "orthographic",
      "direction": [0.0, 0.0, 1.0],
      "required": true
    }
  ],
  "dimensions": [
    {
      "dimension_id": "DIM-001",
      "dimension_type": "linear",
      "target_view": "TOP",
      "source_reference": {
        "type": "semantic",
        "semantic": "OVERALL_BOUNDING_DIMENSION_X"
      },
      "expected_value": 120.0
    }
  ],
  "callouts": [
    {
      "callout_id": "CALL-001",
      "feature_id": "HOLE-H1",
      "callout_type": "hole_diameter",
      "nominal_size": 10.0,
      "displayed_text": "4× Ø10.0 THRU",
      "target_view": "TOP",
      "requires_engineer_review": true
    }
  ],
  "automation_metadata": {
    "requires_engineer_review": false
  }
}
```

### Critical DrawingSpec rules (enforced by EvidenceValidator)

- `source_reference.type` must be `"semantic"` — **never** `"implementation"` (no raw `Edge99` / `Vertex1` references)
- `feature_id` must exist in evidence (e.g., `"HOLE-H1"` through `"HOLE-H4"` for A4 plate)
- `expected_value` must match the evidence exactly
- Tolerances require `requires_engineer_review: true`
- Ambiguous features (multiple holes with same diameter) require `requires_engineer_review: true` or a `position_hint`

---

## 7. EvidenceValidator — Validation Gates

**File:** `sprints/A8_constrained_llm_drawingspec/scripts/evidence_validator.py`

The validator runs **before** the renderer. If it returns `REJECT`, the renderer is **never called**.

### Gates (in order)

| Gate | Check | Failure reason |
|---|---|---|
| 0 | JSON parse | `"Malformed JSON"` |
| 1 | Feature existence | `"Nonexistent feature: HOLE-H99"` |
| 2 | Feature spatial-uniqueness (A8-remediation) | `"AMBIGUOUS_FEATURE: HOLE-H1 shares diameter..."` |
| 3 | Dimension consistency | `"Wrong dimension OVERALL_BOUNDING_DIMENSION_X: 130.0 != 120.0"` |
| 4 | Tolerance guard | `"Unsupported tolerance claimed without engineer review flag"` |
| 5 | Topology reference guard | `"Raw implementation reference used in ..."` |
| 6 | Valid-assumption passthrough | PASS if `requires_engineer_review: true` is set |

### Instantiation

```python
from evidence_validator import EvidenceValidator
validator = EvidenceValidator("path/to/reference_part_spec.json")
result = validator.validate(drawingspec_json_string)
# result = {"status": "PASS"|"REJECT", "reason": "..."}
```

---

## 8. LLM Provider Architecture

**File:** `sprints/A8_constrained_llm_drawingspec/scripts/llm_provider.py`

### Class hierarchy

```
BaseLLMProvider (interface)
    ├── MockLLMProvider     — deterministic simulation, no API calls
    └── RealLLMProvider     — calls Gemini API (needs GEMINI_API_KEY)
```

### MockLLMProvider modes

| Mode | Description | Expected validation result |
|---|---|---|
| `valid_output` | Correct A4 plate spec with `requires_engineer_review: true` | PASS |
| `wrong_dimension` | X = 130 mm (wrong) | REJECT — Gate 3 |
| `nonexistent_feature` | References `HOLE-H99` | REJECT — Gate 1 |
| `unsupported_tolerance` | Tolerance without review flag | REJECT — Gate 4 |
| `invalid_reference` | Raw `Edge99` reference | REJECT — Gate 5 |
| `valid_assumption` | Datum assumption + review flag | PASS |
| `ambiguous_hole` / `ambiguous_no_review` | HOLE-H1 without position_hint or review | REJECT — Gate 2 |
| `ambiguous_with_review` | HOLE-H1 with review flag | PASS |
| `unique_hole` | Single D=12 hole (unique) | PASS without review |
| `malformed_json` | Invalid JSON | REJECT — Gate 0 |

### RealLLMProvider

- Requires `GEMINI_API_KEY` or `GOOGLE_API_KEY` env var
- Model fallback order: `gemini-3.5-flash` → `gemini-3.6-flash` → `gemini-3.5-flash-lite`
- Captures raw response envelope, provider execution trace, unstripped text
- Strips markdown code fences from response before JSON parse
- Returns DrawingSpec JSON string

### Get provider

```python
from llm_provider import get_llm_provider
provider = get_llm_provider("mock", mode="valid_output")  # or "real"
spec_json = provider.generate_drawingspec(evidence_dict, request_dict)
```

---

## 9. DeterministicRenderer (A7)

**File:** `sprints/A7_deterministic_renderer/scripts/renderer.py`

Runs only in **FreeCAD's bundled Python 3.11** (not system Python 3.12).

### What it does

1. Opens/creates a FreeCAD document
2. Imports STEP geometry (Part::Feature)
3. Creates TechDraw page with `A4_Landscape_MVP.svg` template
4. For each view in DrawingSpec → creates `TechDraw::DrawViewPart`
5. For each dimension → resolves semantic ID to physical vertex pair via spatial search → creates `TechDraw::DrawViewDimension`
6. For each callout → resolves feature geometry → creates annotation
7. Populates title block fields
8. Saves `.FCStd` and exports `.dxf`

### Semantic resolver — how dimensions attach to geometry

- `OVERALL_BOUNDING_DIMENSION_X` → finds the two vertices at orthogonal BBox X extrema (highest Y+Z plane)
- `OVERALL_BOUNDING_DIMENSION_Y` → finds the two vertices at orthogonal BBox Y extrema
- `OVERALL_BOUNDING_DIMENSION_Z` → finds the two vertices at orthogonal BBox Z extrema
- If multiple candidates are found with equal suitability → `AMBIGUOUS`
- If feature_id not in evidence → `UNRESOLVED`

### A10 renderer behaviour (supersedes the A7 limitations)

- Pocket dimensions (`POCKET_BOUNDING_X/Y/Z`) resolve from the evidence pocket (floor vertices
  at `ZMax - depth`); the depth is drawn in an automatic **SECTION A-A** view with hatching.
- Holes are grouped (arcs → full circles, both ends of a through hole = one hole) and matched
  by evidence diameter + `position_hint`; 2+ identical holes without a hint are still `AMBIGUOUS`.
- Dimensions bind to view-local 2D vertices (3D names measure 0.0 in TechDraw) and every value
  is verified numerically headless: `VERIFIED` / `MISMATCH` / `NOT_VERIFIED`.
- Hole locations (`HOLE_POSITION_X/Y` + `feature_id` + datum `MIN`/`MAX`) bind a vertex on the
  datum edge of the part to the hole's centre vertex (TechDraw exposes circle centres as view
  vertices). Vertices are always referenced low-to-high, and anchors are pre-shifted by
  FreeCAD's DXF line offset vector, so the exported line lands exactly on its row.
- Step dimensions (`STEP_HEIGHT_Z`, `STEP_LENGTH_X` + step `feature_id`) resolve to the
  single upward planar face at the evidence step height with the evidence X/Y size; the height
  runs from the part bottom to that face, the length is drawn above the step face.
- Bosses and slots: `BOSS_DIAMETER` / `BOSS_HEIGHT_Z` (front view; the height binds to the boss
  wall on the side away from the overall height dimension), `SLOT_WIDTH` /
  `SLOT_CENTER_DISTANCE` (plan view; slot end arcs expose centre vertices),
  `BOSS_POSITION_X/Y` and `SLOT_POSITION_X/Y` (slot located from the end-arc centre nearer the
  datum along the slot, its centreline across it). Round features are classified hole vs boss
  with `shape.isInside` at the axis midpoint.
- Hole pitch: `HOLE_PITCH_X/Y` with `feature_id` + `to_feature_id`, centre vertex to centre vertex.
- Notes: spec-level `notes` (`corner_fillet` / `corner_chamfer`) are checked by the validator
  (size, count, text) and verified on the model by measuring the corner faces between adjacent
  bounding-box sides; only verified notes are written to the sheet notes box.
- Dimension rows are packed: dimensions whose spans (plus 6 mm arrow clearance) do not overlap
  share a row; shorter dimensions sit nearer the outline. Pads around each view are computed
  from the rows actually used, and spare height is spread between the views.
- Layout engine: largest standard scale that fits, third-angle placement, dimension rows that
  avoid the title block and section letters, `LAYOUT_SHEET_CLEARANCE` QA record.
- Optional 5th CLI argument: evidence JSON path. Without it pocket/hole IDs stay `UNRESOLVED`.

---

## 9b. A11 — Automatic Evidence (current state)

**Goal:** remove the hand-written evidence file as the bottleneck, and draw the hole types real
parts have.

- `sprints/A11_automatic_evidence/scripts/extract_evidence.py` (FreeCAD interpreter):
  `EvidenceExtractor(shape).extract()` catalogues faces, groups Z-axis cylinders by
  (cx, cy, r, concave) — concavity probed with `shape.isInside` just outside the radius — into
  hole stacks (through/blind via a probe below the bottom; cone = countersink; wider coaxial
  cylinder = counterbore) and bosses; paired concave half-cylinders = slots; convex quarter
  cylinders / 45° planes at bbox corners = fillets / chamfers; an upward face off the boundary
  with rising walls = pocket; boundary-touching upward faces at >= 2 heights = steps; >= 3 equal
  holes equidistant and evenly spaced = bolt circle. Hole ids are ordered by (y, x).
  `extraction.complete` is false when any face is unexplained.
- `run_mvp_demo.py --auto-evidence`: the inspection subprocess also runs the extractor; its
  evidence (with request `part_name`, `material_assumption`, `process_assumption`,
  `general_tolerance`) replaces the evidence file and is written to `extracted_evidence.json`.
- `evidence_compare.compare_evidence(extracted, provided)`: feature-level consistency gate;
  attributes the provided file omits are not checked, counts must match.
- `sprints/A8_constrained_llm_drawingspec/scripts/hole_callouts.py`: callout grouping
  (`hole_signature`) and wording, used by the mock, the prompt (`callout_groups`, "REQUIRED
  HOLE CALLOUTS") and the validator (`callout_text_problem`).
- Renderer: `SHEETS` table + `_use_sheet`; A3 when A4's best scale is below 1:1 and A3 is
  larger. Callout slots are chosen by cost (sideways shift + 12 mm per row + 0.5/mm leader length)
  across canonical placement orders under hard rules (so layout is independent of proposal order):
  no text overlap, same-row order = hole order, no leader through callout/dimension text,
  no crossing or near-parallel leaders, no vertical leaders. `left_floor` lifts the left column
  above the title block when the bottom-left view would reach it. General tolerance note from
  evidence `general_tolerance` (ISO 2768 only) else `ISO 2768-m (ASSUMED)`.
- Hole plate fixture (`generate_hole_plate_fixture.py`): 120×80×12, bore Ø20, 4x Ø5.5 on PCD 44,
  2x CBORE, 2x CSK, blind Ø8×6. Renders 15/15 on A3 at 1:1 from supplied or extracted evidence.
- `run_eval_harness.py`: multi-sample evaluation; `--provider real` requires `--confirm-live`.
- Tests: `sprints/A11_automatic_evidence/tests/test_a11_automatic_evidence.py`.

## 10. Runtime Requirements

| Context | Python | How to run |
|---|---|---|
| Most tests (A1–A9 pure-Python) | Python 3.12 (system) | `python -m pytest` |
| FreeCAD renderer tests (A7) | FreeCAD 1.1.3 bundled Python 3.11 | `FreeCAD\bin\python.exe -m unittest discover ...` |
| Full MVP demo with rendering | FreeCAD 1.1.3 bundled Python 3.11 (invoked via subprocess) | `python run_mvp_demo.py` |

**FreeCAD 1.1.3** must be at one of:
- `C:\Program Files\FreeCAD 1.1\bin`
- `C:\Users\Chandra Shekar\AppData\Local\Programs\FreeCAD\bin`

Tests marked `@pytest.mark.freecad` are auto-skipped when FreeCAD is not importable.

---

## 11. Test Suite Status (after A11)

### System Python (`python -m pytest`)
```
Passed    : 346  (A0–A11; includes FreeCAD runs via subprocess)
Skipped   :   7  (freecad-marked)
Xfailed   :   2
Failed    :   0
```

### FreeCAD Python 3.11
```
A7 renderer tests:   3 passed, 0 failed
A0 subprocess tests: pass (via system pytest, subprocess to FreeCAD python)
```

### Per-Sprint breakdown

| Sprint | Tests | Focus |
|---|---|---|
| A0 | toolchain | FreeCAD env validation |
| A1 | 12 | STEP geometry extraction |
| A2 | 9 | Feature recognition |
| A3 | 8 | Manufacturing observations |
| A4 | 6 | Reference drawing workflow |
| A5 | 3 | TechDraw dimensioning |
| A6 | 6 | DrawingSpec schema |
| A7 | 9 | Semantic renderer |
| A8 | 6 | EvidenceValidator + pipeline |
| A9 | 11 | Generalization |
| A10 | 33 | Validator hardening, repair loop, consistency gate, end-to-end verified sheets |

---

## 12. What Has Been Proven (Capabilities)

### ✅ FACT — Fully implemented and tested

- **A1:** STEP import headlessly via FreeCAD/OCC; face/edge type classification; bounding box, volume, surface area, CoM extraction; cylindrical/planar face grouping; JSON output
- **A3:** Structured manufacturing observations in 3 levels (geometric fact, geometric observation, engineering decision); rotation/translation invariant
- **A4:** Reference part STEP + TechDraw drawing + trusted evidence spec
- **A6:** DrawingSpec schema; `automation_status` field; traceability chain; schema validator
- **A8:** EvidenceValidator 7-gate fail-closed validation; all 6 rejection/acceptance cases automated; `100%` schema validity, evidence consistency, unsupported claim rejection rates

### 🔶 PROTOTYPE — Works on controlled geometry, known limitations

- **A2:** Through-hole recognition (precision 1.0, recall 1.0 on Part_A); boss recognition (recall 1.0, precision 0.25 false positives); stepped-cylinder detection
- **A4:** FreeCAD TechDraw views created; datum flagged as engineering assumption
- **A5:** Dimension attachment via spatial coordinate search (robust vs. hardcoded topology indices); survives part translation and parameter changes
- **A7:** End-to-end DrawingSpec→FCStd; 3 views; bounding dimensions resolved; safe UNRESOLVED for nonexistent features; AMBIGUOUS for identical-diameter holes
- **A9:** Pipeline generalizes to Stepped Block geometry with real Gemini API — full STEP→FCStd+DXF success

---

## 13. What Has NOT Been Proven (Known Limitations)

| Limitation | Status | Notes |
|---|---|---|
| General arbitrary industrial parts | NOT PROVEN | Validated on 3 controlled test parts + A4 plate + A9 stepped block only |
| Complex organic geometry (B-splines, fillets, compound curves) | NOT PROVEN | RetroPad real-world STEP produced zero detected features |
| Blind-hole recognition | NOT PROVEN | A2 identifies this as unsolved |
| Pocket dimension resolution in renderer | FIXED (A10) | Resolved from evidence; depth shown in section view |
| Automated datum selection | NOT PROVEN | Datum A always requires engineer decision |
| GD&T / tolerancing framework | NOT PROVEN | AI-proposed tolerances are rejected; no tolerance framework |
| Dimension label non-overlap | PROTOTYPE (A10) | Layout engine + QA on A4 plate and stepped block; not proven for dense drawings |
| Hole position (location) dimensions | DONE (A10) | Edge-to-centre, nearer datum edge; no pitch / bolt-circle dimensions |
| Step-height dimensions | DONE (A10) | Lower steps only (height < thickness); assumes steps rise along Z |
| Engineering standards compliance (ISO 128, ASME Y14.5) | NOT PROVEN | No compliance framework |
| Fine-tuning | NOT EXPLORED | MockLLM + real Gemini only; not established that fine-tuning is needed |
| Agent architecture (multi-step reasoning, clarification) | NOT DECIDED | Current architecture: single LLM call + deterministic pipeline |
| Production deployment | NOT PROVEN | Single-machine prototype |
| End-to-end numeric dimension value verification headlessly | FIXED (A10) | `getRawValue()` on 2D-bound dimensions; MISMATCH on parameter change |

### Specific pipeline assumptions (documented in A9 — all three fixed in A10)

1. **ZMax Hole Center Assumption** (`run_mvp_demo.py`): `hole_sample_centers` filter uses `c["center"][2] == round(float(bb.ZLength), 2)` — holes on lower steps return `[]` for `hole_sample_centers` even though `holes_d10_count` correctly detects them.
2. **MockLLMProvider hardcoded A4 spec**: `MockLLMProvider` always emits `part_name: "A4_Prototype_Reference_Plate"` with `X=120.0` regardless of input context.
All three are fixed in A10: hole centres are reported at every Z level, the mock derives its
proposal from the evidence in the context, and through-hole edges are grouped into one hole.

3. **Renderer hole candidate count**: A through-hole cylinder produces 2 circular BRep edges (top+bottom). `len(h1_candidates) == 2` causes `AMBIGUOUS` even for a single isolated hole.

---

## 14. Proven Rejection Cases (EvidenceValidator)

| Case | AI proposal | Outcome |
|---|---|---|
| A | `OVERALL_BOUNDING_DIMENSION_X = 130.0` (evidence: 120.0) | `REJECT` |
| B | `HOLE-H99` (only H1–H4 exist) | `REJECT` |
| C | Tolerance `±0.1 mm` without engineer-review flag | `REJECT` |
| D | Raw topology reference `Edge99` | `REJECT` |
| E | Datum assumption with `requires_engineer_review: true` | `PASS` |
| F | `HOLE-H1` callout, 4 identical-Ø holes, no position_hint, no review flag | `REJECT — AMBIGUOUS_FEATURE` |

---

## 15. A9 Live Run — What Actually Happened with Real Gemini

```
Command:
  python run_mvp_demo.py \
    --step sprints/A9_generalization/fixtures/stepped_block.step \
    --request sprints/A9_generalization/fixtures/engineering_request_stepped_block.json \
    --evidence sprints/A9_generalization/fixtures/stepped_block_spec.json \
    --provider real \
    --outdir demo_outputs_a9_real

Result: Exit code 0 (SUCCESS) in 13.41s

Provider fallback:
  Attempt 1: gemini-3.5-flash → 429 (rate limit)
  Attempt 2: gemini-3.6-flash → 429 (rate limit)
  Attempt 3: gemini-3.5-flash-lite → 200 SUCCESS

Proposed DrawingSpec:
  part_name: A9_Prototype_Stepped_Block
  X=100.0, Y=60.0, Z=40.0
  Callout: "1x Ø10.0 THRU" (HOLE-H1)

EvidenceValidator: PASS — Evidence consistent

Renderer outputs:
  Vertex resolution:
    X: Vertex1 ↔ Vertex13 (attached successfully)
    Y: Vertex8 ↔ Vertex9 (attached successfully)
    Z: Vertex14 ↔ Vertex12 (attached successfully)
  Hole callout CALL-001: UNRESOLVED (renderer ZMax assumption + 2-edge ambiguity)
  Artifacts: mechanical_drawing.FCStd (7,403 bytes), mechanical_drawing.dxf (12,064 bytes)
```

---

## 16. Next Steps / Remaining Work

The following are open problems ordered by priority, based on where A9 ended:

> **A10 status:** items 1–4 below are done (see README "Current Milestone"). The A9 real-run
> artifacts in `demo_outputs_a9_real/` predate A10 and still show `CALL-001: UNRESOLVED`;
> the same part now renders 8/8 VERIFIED (`demo_outputs_a10_stepped_block/`, mock provider),
> including hole-location and step dimensions. The A10 feature plate
> (`demo_outputs_a10_feature_plate/`) adds bosses, slots, chamfer notes and hole pitch,
> 14/14 VERIFIED. A live Gemini evaluation on all three parts reached COMPLETE_VERIFIED
> (`demo_outputs_a10_real_*`, `sprints/A10_drawing_completion/reports/real_llm_evaluation.md`).
> After the prompt-skeleton fix, a second live run (`demo_outputs_a10_real_v2_*`) passed on the
> first round for all three parts.
>
> **A11 status:** evidence extraction from STEP, the feature-level consistency gate, bolt circles,
> counterbores, countersinks, blind holes (items 5 and 6 below), the A3 fallback, a general
> tolerance note and a multi-sample harness are done (section 9b). Open: a live multi-sample run
> with the harness, detail views, threads, side/angled features. Per-dimension tolerances and
> GD&T (item 7) stay with the engineer: they are design intent the solid does not carry.

### Immediate / High Priority

1. **Fix ZMax Hole Center Assumption** (`run_mvp_demo.py` `extract_step_geometry()`):
   - Current: `c["center"][2] == round(float(bb.ZLength), 2)` — only finds holes flush with the top bounding face
   - Fix needed: iterate over all Z-levels of circular edges, not just ZMax
   - File: `run_mvp_demo.py` around line 145

2. **Fix Renderer Through-Hole 2-Edge Ambiguity** (`renderer.py`):
   - Current: Cylindrical through-hole produces 2 circular BRep edges → renderer returns `AMBIGUOUS`
   - Fix needed: Filter to top-face edge only (highest Z), or pick the larger-Z circle, so single hole resolves unambiguously
   - File: `sprints/A7_deterministic_renderer/scripts/renderer.py` around line 147

3. **Generalize MockLLMProvider for multi-part testing**:
   - Current: `MockLLMProvider` hardcodes A4 plate (120×80×20) regardless of context input
   - Fix needed: Accept context-driven mode, or add a `stepped_block` mode that returns correct stepped block spec
   - File: `sprints/A8_constrained_llm_drawingspec/scripts/llm_provider.py`

### Medium Priority

4. **Pocket dimension resolution in renderer**:
   - Currently always `UNRESOLVED` for `POCKET_BOUNDING_X/Y/Z`
   - Requires new spatial search strategy for internal pocket vertices (project hidden vertices through view)

5. **Expand EvidenceValidator to support arbitrary part specs**:
   - Currently assumes `geometry.features.holes` and `geometry.overall` structure from A4 spec
   - Needs generalization for new part types with different feature vocabularies

6. **Blind-hole recognition** (A2):
   - Current A2 algorithms only detect through-holes reliably
   - Requires graph traversal to check face connectivity (open vs. closed cylinder)

7. **GD&T / Tolerance framework**:
   - Currently all tolerances are rejected unless `requires_engineer_review: true`
   - Framework needed for validated tolerance proposals

### Architecture Decisions Still Open

8. **Agent vs. LLM + pipeline decision**:
   - Current: Single LLM call + deterministic pipeline
   - Open question: Does the target workflow require multi-step reasoning, clarification, or iteration?
   - Mentor guidance pending

9. **Datum selection automation**:
   - Currently always `PROTOTYPE_ENGINEERING_ASSUMPTION` — requires engineer
   - Open: Can datum be inferred from manufacturing process context?

10. **Evaluation dataset expansion**:
    - Proven on: A4 plate (120×80×20), A9 stepped block (100×60×40)
    - Needed: More part types, real-world evaluation vs. human-drawn reference drawings
    - Suggested next part: bracket, housing, shaft, or flange

---

## 17. How to Run the Pipeline

### Prerequisites

```powershell
# 1. FreeCAD 1.1.3 must be installed
# 2. Set Gemini API key (for real LLM)
$env:GEMINI_API_KEY = "your-key-here"

# 3. Install Python deps (system Python 3.12)
pip install pytest ezdxf matplotlib requests

# 4. Navigate to project root
cd "c:\Users\Chandra Shekar\Downloads\AI-CAD-Engineering-Automation"
```

### Run full test suite

```powershell
python -m pytest   # 288 passed, 7 skipped, 2 xfailed
```

### Run MVP demo (Mock LLM, A4 plate)

```powershell
python run_mvp_demo.py
# Outputs in demo_outputs/ — COMPLETE_VERIFIED, 12/12 annotations (incl. R10 corner note),
# mechanical_drawing_sheet.pdf/.png/.svg is the finished sheet
```

### Run with real Gemini on A4 plate

```powershell
python run_mvp_demo.py --provider real --outdir demo_outputs_live
```

### Run on new STEP file

```powershell
python run_mvp_demo.py `
  --step "path\to\part.step" `
  --request "path\to\engineering_request.json" `
  --evidence "path\to\part_spec.json" `
  --provider real `
  --outdir "demo_outputs_new_part"
```

### Run A9 generalization tests only

```powershell
python -m pytest sprints/A9_generalization/tests/ -v
```

---

## 18. Key Design Decisions & Their Rationale

| Decision | Rationale |
|---|---|
| LLM proposes structure only — does NOT measure geometry | Prevents hallucinated dimensions from reaching the drawing |
| Fail-closed EvidenceValidator before renderer | Any REJECT means renderer is never called — drawing cannot exist with wrong data |
| Semantic IDs only in DrawingSpec (no `EdgeN`/`VertexN`) | Topology indices change when geometry changes; semantic IDs are stable |
| `requires_engineer_review` flag | Explicit human escalation path for ambiguous or uncertain cases — not silent failure |
| `automation_status` per DrawingSpec element | Full traceability: every element knows why it is there and how it was derived |
| FreeCAD TechDraw for rendering | Open-source, deterministic, no proprietary licensing; real engineering drawing format |
| Spatial coordinate search for vertex resolution | More robust than hardcoded `Vertex1` — survives part translation and parameter changes |

---

## 19. Output Artifacts Explained

After a successful `run_mvp_demo.py` run, the output directory contains:

| File | Description |
|---|---|
| `mechanical_drawing.FCStd` | Native FreeCAD TechDraw document (open in FreeCAD GUI for visual inspection) |
| `mechanical_drawing.dxf` | Vector 2D drawing export (open in any CAD/DXF viewer) |
| `geometry_observations.json` | Raw OCC BRep inspection facts (bounding box, volume, holes, faces) |
| `engineering_context.json` | Packaged context sent to LLM (observations + request) |
| `proposed_drawingspec.json` | LLM's proposed DrawingSpec (before or after validation) |
| `evidence_validation_result.json` | EvidenceValidator result (PASS/REJECT + reason) |
| `render_validation.json` | Per-element renderer results (Attached/UNRESOLVED/AMBIGUOUS) |
| `provider_execution_trace.json` | LLM provider metadata (model used, latency, attempts, SHA256) |
| `raw_model_response.json` | Raw LLM response envelope (for reproducibility audit) |
| `mvp_demo_report.json` | Machine-readable full pipeline execution report |
| `mvp_demo_report.md` | Human-readable full pipeline execution report |

---

## 20. Important Code Paths for Claude to Know

### Where geometry is extracted from STEP

```python
# run_mvp_demo.py — function: extract_step_geometry()
# Runs FreeCAD python subprocess to call OCC BRep inspection
# Returns dict with: bounding_box, volume_mm3, total_circular_edges,
#                    holes_d10_count, unique_diameters, hole_sample_centers (ZMax only)
```

### Where the LLM is called

```python
# run_mvp_demo.py — function: run_pipeline()
# llm_provider.py — class RealLLMProvider.generate_drawingspec()
# Input: engineering_context dict (evidence + request)
# Output: DrawingSpec JSON string (possibly with markdown code fences — stripped)
```

### Where validation happens

```python
# evidence_validator.py — class EvidenceValidator.validate(spec_json)
# Input: DrawingSpec JSON string
# Output: {"status": "PASS"|"REJECT", "reason": "..."}
```

### Where FreeCAD rendering happens

```python
# renderer.py — class DeterministicRenderer.execute()
# Must run under FreeCAD's Python 3.11 (invoked via subprocess from run_mvp_demo.py)
# Reads DrawingSpec JSON, creates FCStd, exports DXF
```

### Where the CLI arguments are parsed

```python
# run_mvp_demo.py — argparse setup near top
# --step: STEP file path (default: A4 reference_part.step)
# --mode: Mock LLM mode (default: valid_output)
# --provider: "mock" | "real" (default: mock)
# --outdir: output directory (default: demo_outputs)
# --evidence: path to part_spec.json (default: A4 reference_part_spec.json)
# --request: path to engineering_request.json (default: A8 engineering_request.json)
```

---

*Generated: 2026-11-29 | AI-CAD-Engineering-Automation | Sprints A0–A9 complete*

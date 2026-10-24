# AI-CAD Engineering Automation — End-to-End MVP Demonstration

**Milestone:** MVP Completion (Resumed from `4af45bf`)  
**Objective:** End-to-end CAD drawing generation: STEP file in -> FreeCAD TechDraw engineering drawing out.  
**Execution Timestamp:** 2026-10-25T03:33:24  
**Status:** COMPLETE & VERIFIED

---

## 1. Problem Demonstrated

Automating the generation of manufacturing engineering drawings from 3D mechanical CAD models (STEP format) without letting an LLM hallucinate geometry or bypass deterministic engineering rules.

The pipeline proves that:
1. Geometry is inspected and extracted directly from the STEP BRep model.
2. The LLM acts as an **engineering intent interpreter** operating strictly through a CAD harness.
3. **Deterministic EvidenceValidator** enforces fail-closed gates before any rendering occurs.
4. Ambiguous geometry (e.g., identical holes) is flagged for engineer review rather than guessed.
5. The FreeCAD OpenCASCADE kernel renders native TechDraw drawings with attached dimensions.

---

## 2. Input STEP Model

- **Model:** Controlled machined reference plate
- **Path:** [`sprints/A4_reference_drawing_workflow/outputs/reference_part.step`](file:///C:/Users/Chandra%20Shekar/Downloads/AI-CAD-Engineering-Automation/sprints/A4_reference_drawing_workflow/outputs/reference_part.step)
- **Size:** 23,134 bytes
- **SHA-256:** `5c2983d12a84b6c2edbeab0e960bfde982cf6bdb65c1da8bcb35683b3aed3b1f`
- **Extracted Geometry Facts (OpenCASCADE):**
  - Bounding Box: $120.0 \times 80.0 \times 20.0\text{ mm}$
  - Volume: $160,000.00\text{ mm}^3$
  - Features: 4 through holes ($\varnothing 10.0\text{ mm}$ at $(15, 15), (105, 15), (15, 65), (105, 65)$)

---

## 3. Architecture & Data Flow

```
[STEP File: reference_part.step]
        |
        v
[Phase 1 & 2: FreeCAD OpenCASCADE Inspection]
  -> Extracts bounding box (120x80x20) & 4x D=10 holes
  -> Saves geometry_observations.json
        |
        v
[Phase 3: Engineering Context Assembly]
  -> Combines engineering_request.json + geometry observations + reference spec
  -> Saves engineering_context.json
        |
        v
[Phase 4: LLM Provider Interface]
  -> Generates formal A6 DrawingSpec JSON
  -> Status: MOCK (MockLLMProvider) / Extensible to REAL (RealLLMProvider)
        |
        v
[Phase 5: EvidenceValidator (Fail-Closed Gates)]
  -> Gate 0: JSON parse integrity
  -> Gate 1: Feature existence
  -> Gate 2: Spatial uniqueness (checks identical diameter siblings)
  -> Gate 3: Overall dimensions check
  -> Gate 4: Tolerance guard
  -> Gate 5: Topology reference guard
  -> Rejects invalid/ambiguous proposals BEFORE rendering
        |
        v
[Phase 6: FreeCAD TechDraw Deterministic Renderer]
  -> Imports STEP model into FreeCAD TechDraw
  -> Bounding box extrema resolution -> Attaches linear dimensions
  -> Cylindrical filter -> Attaches callouts / flags ambiguity
  -> Populates title block
  -> Exports native .FCStd and vector .dxf
        |
        v
[Phase 7: Demo Artifacts & Report Generation]
  -> Saves mechanical_drawing.FCStd, mechanical_drawing.dxf, mvp_demo_report.json, mvp_demo_report.md
```

---

## 4. Generated Artifacts & Exact Paths

All artifacts are preserved in the dedicated [`demo_outputs/`](file:///C:/Users/Chandra%20Shekar/Downloads/AI-CAD-Engineering-Automation/demo_outputs) directory:

| Artifact | Format | Exact File Path |
|---|---|---|
| **Native FreeCAD Drawing** | `.FCStd` | [`demo_outputs/mechanical_drawing.FCStd`](file:///C:/Users/Chandra%20Shekar/Downloads/AI-CAD-Engineering-Automation/demo_outputs/mechanical_drawing.FCStd) |
| **DXF Vector Export** | `.dxf` | [`demo_outputs/mechanical_drawing.dxf`](file:///C:/Users/Chandra%20Shekar/Downloads/AI-CAD-Engineering-Automation/demo_outputs/mechanical_drawing.dxf) |
| **Geometry Evidence** | `.json` | [`demo_outputs/geometry_observations.json`](file:///C:/Users/Chandra%20Shekar/Downloads/AI-CAD-Engineering-Automation/demo_outputs/geometry_observations.json) |
| **Engineering Context** | `.json` | [`demo_outputs/engineering_context.json`](file:///C:/Users/Chandra%20Shekar/Downloads/AI-CAD-Engineering-Automation/demo_outputs/engineering_context.json) |
| **Proposed DrawingSpec** | `.json` | [`demo_outputs/proposed_drawingspec.json`](file:///C:/Users/Chandra%20Shekar/Downloads/AI-CAD-Engineering-Automation/demo_outputs/proposed_drawingspec.json) |
| **Validation Report** | `.json` | [`demo_outputs/evidence_validation_result.json`](file:///C:/Users/Chandra%20Shekar/Downloads/AI-CAD-Engineering-Automation/demo_outputs/evidence_validation_result.json) |
| **Render Validation** | `.json` | [`demo_outputs/render_validation.json`](file:///C:/Users/Chandra%20Shekar/Downloads/AI-CAD-Engineering-Automation/demo_outputs/render_validation.json) |
| **Summary Demo Report** | `.md` | [`demo_outputs/mvp_demo_report.md`](file:///C:/Users/Chandra%20Shekar/Downloads/AI-CAD-Engineering-Automation/demo_outputs/mvp_demo_report.md) |

---

## 5. LLM Provider Status: Honest Accounting

- **Current Status:** `MOCK` (`MockLLMProvider` mode `valid_output`).
- **Real Model Access:** No external API keys (`GEMINI_API_KEY` / `GOOGLE_API_KEY`) were detected in the environment.
- **Provider Architecture:** `sprints/A8_constrained_llm_drawingspec/scripts/llm_provider.py` defines `BaseLLMProvider`, `MockLLMProvider`, and `RealLLMProvider`.
- **Pre-requisite for Real Model:** To switch from Mock to Real model inference, export `GEMINI_API_KEY` in the environment and run `python run_mvp_demo.py --provider real`. No code changes or architecture redesign are needed.
- **Masquerading Guard:** Attempting to run `--provider real` without an API key immediately fails with an honest error; it never returns mock output masquerading as real inference.

---

## 6. Evidence Validation Behavior

The EvidenceValidator protects the rendering engine against AI hallucinations:

| Scenario / Mode | LLM Proposal | EvidenceValidator Gate | Renderer Invoked? | Outcome |
|---|---|---|---|---|
| `valid_output` | Dimensions = 120, review flag set for 4x D=10 holes | All gates pass | **Yes** | Drawing successfully generated |
| `wrong_dimension` | Dimension X = 130 (expected 120) | Gate 3 (Dimension Check) | **No (Blocked)** | Exit code 1; fail-closed safety preserved |
| `ambiguous_hole` | Callout HOLE-H1 without review flag | Gate 2 (Spatial Uniqueness) | **No (Blocked)** | Exit code 1; rejects ambiguous feature |
| `nonexistent_feature` | Callout HOLE-H99 | Gate 1 (Feature Existence) | **No (Blocked)** | Exit code 1; rejects phantom feature |
| `unsupported_tolerance` | Tolerances ±0.1 without review flag | Gate 4 (Tolerance Guard) | **No (Blocked)** | Exit code 1; rejects unsupported claims |

---

## 7. Test Suite Verification

- **System Python (`python -m pytest`):**
  - Collected: 163
  - Passed: 154
  - Skipped: 7 (FreeCAD-marked tests, skipped cleanly by `conftest.py`)
  - Xfailed: 2
  - Failed: 0
- **FreeCAD Python 3.11 (`python -m unittest`):**
  - A7 Deterministic Renderer tests: 9 passed, 0 failed
  - A5 TechDraw Dimensioning tests: passed
  - MVP Demo regression tests (`test_a8_mvp_demo.py`): 7 passed, 0 failed

---

## 8. Limitations & Next Steps

1. **TechDraw Headless PDF Export:** FreeCAD 1.1 TechDraw requires a Qt display context to render PDF vector output. Headless CLI environments output native `.FCStd` and vector `.dxf`. The `.FCStd` can be opened in the FreeCAD GUI for interactive inspection and one-click PDF export.
2. **Real LLM Integration:** Ready for execution as soon as a `GEMINI_API_KEY` is provided.
3. **General CAD Geometry:** Currently validated on controlled prismatic/machined parts (reference part). Arbitrary freeform organic shapes require contour slicing and expanded feature taxonomy.

# AI-CAD Engineering Automation — End-to-End MVP Demonstration

**Milestone:** MVP Polish (checkpoint after `f5075e0`)
**Objective:** End-to-end CAD drawing generation: STEP file in -> FreeCAD TechDraw engineering drawing out.
**Execution Timestamp:** 2026-10-25
**Status:** COMPLETE & VERIFIED

---

## 1. Problem Demonstrated

Automating the generation of manufacturing engineering drawings from 3D mechanical CAD models (STEP format) without letting an LLM hallucinate geometry or bypass deterministic engineering rules.

The pipeline proves that:
1. Geometry is inspected and extracted directly from the STEP BRep model.
2. The LLM acts as an **engineering intent interpreter** operating strictly through a CAD harness.
3. **Deterministic EvidenceValidator** enforces fail-closed gates before any rendering occurs.
4. Ambiguous geometry (e.g., identical holes) is flagged for engineer review rather than guessed.
5. The FreeCAD OpenCASCADE kernel renders native TechDraw drawings with:
   - A **proper A4 Landscape border + title block** (A4_Landscape_MVP.svg) with editable fields.
   - A correct **TOP** view (direction `(0, 0, 1)` looking down on the XY face of the plate).
   - A **120.0 mm** overall-X dimension bound to orthogonally collinear vertex pairs (`Vertex2` / `Vertex8`).
   - A populated title block: part name, drawing number, revision, units, scale, and status.

---

## 2. Input STEP Model

- **Model:** Controlled machined reference plate
- **Path:** `sprints/A4_reference_drawing_workflow/outputs/reference_part.step`
- **Size:** 23,134 bytes
- **SHA-256:** `5c2983d12a84b6c2edbeab0e960bfde982cf6bdb65c1da8bcb35683b3aed3b1f`
- **Extracted Geometry Facts (OpenCASCADE):**
  - Bounding Box: 120.0 x 80.0 x 20.0 mm
  - Volume: 160,000.00 mm^3
  - Features: 4 through holes (D=10.0 mm)

---

## 3. Generated Drawing Contents (FCStd Structural Summary)

| Object | Type | Details |
|---|---|---|
| reference_part | Part::Feature | STEP imported via OpenCASCADE |
| Page | TechDraw::DrawPage | A4 Landscape page |
| Template | TechDraw::DrawSVGTemplate | A4_Landscape_MVP.svg (border + title block) |
| View_TOP | TechDraw::DrawViewPart | Direction (0.0, 0.0, 1.0), Label View_TOP, Caption TOP VIEW, Scale 1.0 |
| DIM_001 | TechDraw::DrawViewDimension | Type DistanceX, Vertex2/Vertex8 (Z=20, Y=10), getRawValue() = 120.0 |

**Title Block editable field values:**

| Field | Value |
|---|---|
| part_name | A4_Prototype_Reference_Plate |
| drawing_number | DWG-A8-001 |
| revision | B |
| units | mm |
| scale | 1:1 |
| status | PROTOTYPE |

**Visual Inspection Note:** FreeCAD GUI visual inspection was NOT performed headlessly. The .FCStd must be opened in the FreeCAD GUI for visual confirmation. The structural contents, vertex coordinates, getRawValue(), and DXF text entity "120" have been verified programmatically.

---

## 4. LLM Provider Status: Honest Accounting

- **Current Status:** MOCK (MockLLMProvider mode valid_output).
- **Real Model Access:** No external API keys (GEMINI_API_KEY / GOOGLE_API_KEY) detected.
- **Pre-requisite for Real Model:** Export GEMINI_API_KEY and run `python run_mvp_demo.py --provider real`.
- **Masquerading Guard:** Requesting real provider without API key fails immediately with an honest error.

---

## 5. Evidence Validation Behavior

| Scenario / Mode | LLM Proposal | Gate Fired | Renderer Invoked? | Outcome |
|---|---|---|---|---|
| valid_output | Dimensions = 120, review flag set | All gates pass | Yes | Drawing generated |
| wrong_dimension | Dimension X = 130 | Gate 3 Dimension Check | No (Blocked) | Exit code 1 |
| ambiguous_hole | HOLE-H1 without review flag | Gate 2 Spatial Uniqueness | No (Blocked) | Exit code 1 |
| nonexistent_feature | HOLE-H99 | Gate 1 Feature Existence | No (Blocked) | Exit code 1 |
| unsupported_tolerance | Tolerance +-0.1 no review | Gate 4 Tolerance Guard | No (Blocked) | Exit code 1 |

---

## 6. Test Suite Verification

- python -m pytest: 154 passed, 7 skipped, 2 xfailed, **0 failed**
- FreeCAD python -m unittest (A7 test_renderer.py): 3 passed, 0 failed
- python -m unittest test_a8_mvp_demo.py: 7 passed, 0 failed

---

## 7. Polish Changes vs. Previous Checkpoint (f5075e0)

| Change | Description |
|---|---|
| Drawing Template | Added A4_Landscape_MVP.svg: full A4 border + title block with freecad:editable fields |
| View Orientation | Renamed FRONT to TOP: direction (0,0,1) is the plan view for a plate in XY plane |
| Dimension Accuracy | safe_orthogonal_extrema_resolve() pairs Vertex2/Vertex8 (Z=20, Y=10) -> 120.0 mm exact |
| Dimension Y offset | Cast view_obj.Y to float() to avoid FreeCAD Quantity unit-mismatch ArithmeticError |
| Title Block Population | populate_title_block() calls template.setEditFieldContent() for all 6 editable fields |

---

## 8. Limitations & Next Steps

1. **TechDraw Headless PDF Export:** Requires Qt display context. Headless outputs .FCStd + .dxf. Open .FCStd in FreeCAD GUI for PDF export.
2. **Real LLM Integration:** Ready as soon as GEMINI_API_KEY is provided.
3. **Callout Attachment:** CALL-001 (HOLE-H1) is UNRESOLVED in TechDraw geometry. EvidenceValidator correctly passes it with requires_engineer_review=True; recorded but not spatially attached.
4. **General CAD Geometry:** Validated on controlled prismatic/machined parts. Freeform shapes require expanded feature taxonomy.

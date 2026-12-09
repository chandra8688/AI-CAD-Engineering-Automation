# AI-CAD Engineering Automation — MVP Demonstration Report

**Execution Status:** `SUCCESS`  
**Drawing Completeness:** `COMPLETE_VERIFIED`  
**Timestamp:** `2026-12-07T21:08:46.625119`  
**LLM Provider Status:** `MOCK` (MockLLMProvider)

---

## 1. Input Specification
- **STEP File:** `C:\Users\Chandra Shekar\Downloads\AI-CAD-Engineering-Automation\sprints\A11_automatic_evidence\fixtures\hole_plate.step`
- **File Size:** `26,976 bytes`
- **SHA-256:** `e524378af7fb896a13376874438fdff6f7f70275901bcde070080078aa7fba0d`

---

## 2. Geometry Inspection & Trusted Evidence
Geometry was extracted directly from the STEP BRep model via FreeCAD OpenCASCADE kernel:
- **Observed Bounding Box:** `120.0 mm (X) × 80.0 mm (Y) × 12.0 mm (Z)`
- **Volume:** `107,899.21 mm³`
- **Circular Edges Count:** `26`
- **Holes (full-circle groups):** `2x D=4.5 mm, 4x D=5.5 mm, 2x D=6.6 mm, 1x D=8.0 mm, 1x D=20.0 mm`
- **Evidence ↔ STEP consistency:** `CONSISTENT` (56 checks)

---

## 3. LLM Provider Execution
- **Provider Type:** `MOCK`
- **Provider Name:** `MockLLMProvider`
- **Is Real Model:** `False`
- **Mode:** `valid_output`
- **Provider Note:** Deterministic simulation for pipeline validation. No external API calls made.

### Telemetry & Output Artifacts:
- **Requested Model:** `N/A`
- **Succeeded Model:** `mock`
- **Total Latency:** `0.000s`
- **Model Version:** `mock-simulation`
- **Response ID:** `N/A`
- **Finish Reason:** `STOP`
- **Token Usage:** `N/A`
- **Execution Trace Artifact:** `provider_execution_trace.json`
- **Raw Response Envelope Artifact:** `raw_model_response.json`
- **Reproducibility Note:** Deterministic simulation mode. No external API calls made.

> **Honesty Declaration:** The LLM operated through the engineering CAD harness. It did not directly become the geometric source of truth.

---

## 4. Evidence Validation Gates (Fail-Closed)
- **Validation Status:** `PASS`
- **Validation Reason:** Evidence consistent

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
- **Native FreeCAD Drawing:** [`C:\Users\Chandra Shekar\Downloads\AI-CAD-Engineering-Automation\demo_outputs_a11_hole_plate_auto\mechanical_drawing.FCStd`](file:///C:/Users/Chandra Shekar/Downloads/AI-CAD-Engineering-Automation/demo_outputs_a11_hole_plate_auto/mechanical_drawing.FCStd) (`18,389 bytes`)
- **DXF Vector Export:** [`C:\Users\Chandra Shekar\Downloads\AI-CAD-Engineering-Automation\demo_outputs_a11_hole_plate_auto\mechanical_drawing.dxf`](file:///C:/Users/Chandra Shekar/Downloads/AI-CAD-Engineering-Automation/demo_outputs_a11_hole_plate_auto/mechanical_drawing.dxf) (`67,707 bytes`)
- **Sheet Preview SVG:** [`C:\Users\Chandra Shekar\Downloads\AI-CAD-Engineering-Automation\demo_outputs_a11_hole_plate_auto\mechanical_drawing_sheet.svg`](file:///C:/Users/Chandra Shekar/Downloads/AI-CAD-Engineering-Automation/demo_outputs_a11_hole_plate_auto/mechanical_drawing_sheet.svg)
- **Sheet PDF:** [`C:\Users\Chandra Shekar\Downloads\AI-CAD-Engineering-Automation\demo_outputs_a11_hole_plate_auto\mechanical_drawing_sheet.pdf`](file:///C:/Users/Chandra Shekar/Downloads/AI-CAD-Engineering-Automation/demo_outputs_a11_hole_plate_auto/mechanical_drawing_sheet.pdf)
- **Sheet PNG:** [`C:\Users\Chandra Shekar\Downloads\AI-CAD-Engineering-Automation\demo_outputs_a11_hole_plate_auto\mechanical_drawing_sheet.png`](file:///C:/Users/Chandra Shekar/Downloads/AI-CAD-Engineering-Automation/demo_outputs_a11_hole_plate_auto/mechanical_drawing_sheet.png)
- **PDF Export Status:** `Sheet PDF generated from DXF + template: C:\Users\Chandra Shekar\Downloads\AI-CAD-Engineering-Automation\demo_outputs_a11_hole_plate_auto\mechanical_drawing_sheet.pdf`
- **Sheet / Scale:** `A3 landscape (420 x 297 mm)` at `1:1`
- **Views:** `TOP` (1:1), `FRONT` (1:1), `ISO` (1:1)
- **Annotations verified numerically:** `15/15`

### TechDraw Semantic Resolution, Attachment & Numeric Verification:
| Requirement / Item | Target Source | View | Expected | Measured | Status |
|---|---|---|---|---|---|
| `VIEW_TOP` | `A6 DrawingSpec` |  | Direction (0.0, 0.0, 1.0) | View created with direction Vector (0.0, 0.0, 1.0) | `PASS` |
| `VIEW_FRONT` | `A6 DrawingSpec` |  | Direction (0.0, -1.0, 0.0) | View created with direction Vector (0.0, -1.0, 0.0) | `PASS` |
| `VIEW_ISO` | `A6 DrawingSpec` |  | Direction (1.0, -1.0, 1.0) | View created with direction Vector (1.0, -1.0, 1.0) | `PASS` |
| `DIM-001` | `OVERALL_BOUNDING_DIMENSION_X` | TOP | 120.0 | 120.000 | `VERIFIED` |
| `DIM-002` | `OVERALL_BOUNDING_DIMENSION_Y` | TOP | 80.0 | 80.000 | `VERIFIED` |
| `DIM-003` | `OVERALL_BOUNDING_DIMENSION_Z` | FRONT | 12.0 | 12.000 | `VERIFIED` |
| `DIM-004` | `HOLE_POSITION_X` | TOP | 40.0 | 40.000 | `VERIFIED` |
| `DIM-005` | `HOLE_POSITION_X` | TOP | 35.0 | 35.000 | `VERIFIED` |
| `DIM-006` | `HOLE_POSITION_X` | TOP | 20.0 | 20.000 | `VERIFIED` |
| `DIM-007` | `HOLE_POSITION_X` | TOP | 15.0 | 15.000 | `VERIFIED` |
| `DIM-008` | `HOLE_POSITION_Y` | TOP | 15.0 | 15.000 | `VERIFIED` |
| `DIM-009` | `HOLE_POSITION_Y` | TOP | 40.0 | 40.000 | `VERIFIED` |
| `DIM-010` | `HOLE_POSITION_Y` | TOP | 15.0 | 15.000 | `VERIFIED` |
| `CALL-001` | `HOLE-H2` | TOP | 2x Ø4.5 THRU, CSK Ø9.0 x 90° | 4.500 | `VERIFIED` |
| `CALL-002` | `HOLE-H3` | TOP | 4x Ø5.5 THRU EQ SP ON Ø44.0 PCD | 5.500 | `VERIFIED` |
| `CALL-003` | `HOLE-H1` | TOP | 2x Ø6.6 THRU, CBORE Ø11.0 x 6.5 DEEP | 6.600 | `VERIFIED` |
| `CALL-004` | `HOLE-H7` | TOP | 1x Ø8.0 x 6.0 DEEP | 8.000 | `VERIFIED` |
| `CALL-005` | `HOLE-H5` | TOP | 1x Ø20.0 THRU | 20.000 | `VERIFIED` |
| `LAYOUT_SHEET_CLEARANCE` | `Renderer layout QA` |  | All views and annotation text inside frame, clear of title block | All clear | `PASS` |
| `TB_revision` | `DrawingSpec` |  | Present | A | `PASS` |
| `TB_drawing_number` | `DrawingSpec` |  | Present | DWG-A11-001 | `PASS` |
| `TB_part_name` | `DrawingSpec` |  | Present | A11_Prototype_Hole_Plate | `PASS` |

---

## 6. Technical Limitations & Next Steps
1. **PDF Export:** Native TechDraw PDF export requires the FreeCAD GUI. This pipeline produces the native `.FCStd`, the `.dxf`, and a sheet PDF/SVG rebuilt from the DXF geometry plus the A4 template and title block.
2. **LLM Provider:** `MockLLMProvider` generated this DrawingSpec deterministically from the trusted evidence (no external API call). Use `--provider real` with `GEMINI_API_KEY` for live inference.
3. **Hidden geometry:** Dimensions whose reference geometry is hidden in every orthographic view (e.g. blind-pocket depth) are reported as `NOT_RENDERABLE`; a section view is required.
4. **Engineering judgement:** Datums, tolerances and GD&T remain engineer decisions; AI-proposed tolerances are rejected unless escalated for review.

# AI-CAD Engineering Automation — MVP Demonstration Report

**Execution Status:** `SUCCESS`  
**Drawing Completeness:** `COMPLETE_VERIFIED`  
**Timestamp:** `2026-12-07T13:04:04.392923`  
**LLM Provider Status:** `REAL` (RealLLMProvider (gemini))

---

## 1. Input Specification
- **STEP File:** `C:\Users\Chandra Shekar\Downloads\AI-CAD-Engineering-Automation\sprints\A9_generalization\fixtures\stepped_block.step`
- **File Size:** `10,759 bytes`
- **SHA-256:** `6dfa315359023cc0933455fb6d61fcd4579bc8073a723263d56e7274b451b31c`

---

## 2. Geometry Inspection & Trusted Evidence
Geometry was extracted directly from the STEP BRep model via FreeCAD OpenCASCADE kernel:
- **Observed Bounding Box:** `100.0 mm (X) × 60.0 mm (Y) × 40.0 mm (Z)`
- **Volume:** `178,429.20 mm³`
- **Circular Edges Count:** `2`
- **Holes (full-circle groups):** `1x D=10.0 mm`
- **Evidence ↔ STEP consistency:** `CONSISTENT` (5 checks)

---

## 3. LLM Provider Execution
- **Provider Type:** `REAL`
- **Provider Name:** `RealLLMProvider (gemini)`
- **Is Real Model:** `True`
- **Mode:** `N/A`
- **Provider Note:** Configured via GEMINI_API_KEY

### Telemetry & Output Artifacts:
- **Requested Model:** `gemini-3.5-flash`
- **Succeeded Model:** `gemini-3.5-flash`
- **Total Latency:** `22.927s`
- **Model Version:** `gemini-3.6-flash`
- **Response ID:** `b2EWa43kAqe5g8UP_rWWkAE`
- **Finish Reason:** `STOP`
- **Token Usage:** `{'promptTokenCount': 4045, 'candidatesTokenCount': 1327, 'totalTokenCount': 8167, 'promptTokensDetails': [{'modality': 'TEXT', 'tokenCount': 4045}], 'thoughtsTokenCount': 2795, 'serviceTier': 'standard'}`
- **Execution Trace Artifact:** `provider_execution_trace.json`
- **Raw Response Envelope Artifact:** `raw_model_response.json`
- **Reproducibility Note:** Saved trace and hashes provide execution provenance but do not guarantee bitwise reproducibility across API versions or non-deterministic sampling.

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
- **Native FreeCAD Drawing:** [`C:\Users\Chandra Shekar\Downloads\AI-CAD-Engineering-Automation\demo_outputs_a10_real_v2_stepped_block\mechanical_drawing.FCStd`](file:///C:/Users/Chandra Shekar/Downloads/AI-CAD-Engineering-Automation/demo_outputs_a10_real_v2_stepped_block/mechanical_drawing.FCStd) (`11,901 bytes`)
- **DXF Vector Export:** [`C:\Users\Chandra Shekar\Downloads\AI-CAD-Engineering-Automation\demo_outputs_a10_real_v2_stepped_block\mechanical_drawing.dxf`](file:///C:/Users/Chandra Shekar/Downloads/AI-CAD-Engineering-Automation/demo_outputs_a10_real_v2_stepped_block/mechanical_drawing.dxf) (`46,970 bytes`)
- **Sheet Preview SVG:** [`C:\Users\Chandra Shekar\Downloads\AI-CAD-Engineering-Automation\demo_outputs_a10_real_v2_stepped_block\mechanical_drawing_sheet.svg`](file:///C:/Users/Chandra Shekar/Downloads/AI-CAD-Engineering-Automation/demo_outputs_a10_real_v2_stepped_block/mechanical_drawing_sheet.svg)
- **Sheet PDF:** [`C:\Users\Chandra Shekar\Downloads\AI-CAD-Engineering-Automation\demo_outputs_a10_real_v2_stepped_block\mechanical_drawing_sheet.pdf`](file:///C:/Users/Chandra Shekar/Downloads/AI-CAD-Engineering-Automation/demo_outputs_a10_real_v2_stepped_block/mechanical_drawing_sheet.pdf)
- **Sheet PNG:** [`C:\Users\Chandra Shekar\Downloads\AI-CAD-Engineering-Automation\demo_outputs_a10_real_v2_stepped_block\mechanical_drawing_sheet.png`](file:///C:/Users/Chandra Shekar/Downloads/AI-CAD-Engineering-Automation/demo_outputs_a10_real_v2_stepped_block/mechanical_drawing_sheet.png)
- **PDF Export Status:** `Sheet PDF generated from DXF + template: C:\Users\Chandra Shekar\Downloads\AI-CAD-Engineering-Automation\demo_outputs_a10_real_v2_stepped_block\mechanical_drawing_sheet.pdf`
- **Sheet / Scale:** `A4 landscape (297 x 210 mm)` at `1:1`
- **Views:** `TOP` (1:1), `FRONT` (1:1), `ISO` (1:1)
- **Annotations verified numerically:** `8/8`

### TechDraw Semantic Resolution, Attachment & Numeric Verification:
| Requirement / Item | Target Source | View | Expected | Measured | Status |
|---|---|---|---|---|---|
| `VIEW_TOP` | `A6 DrawingSpec` |  | Direction (0.0, 0.0, 1.0) | View created with direction Vector (0.0, 0.0, 1.0) | `PASS` |
| `VIEW_FRONT` | `A6 DrawingSpec` |  | Direction (0.0, -1.0, 0.0) | View created with direction Vector (0.0, -1.0, 0.0) | `PASS` |
| `VIEW_ISO` | `A6 DrawingSpec` |  | Direction (1.0, -1.0, 1.0) | View created with direction Vector (1.0, -1.0, 1.0) | `PASS` |
| `DIM-001` | `OVERALL_BOUNDING_DIMENSION_X` | TOP | 100.0 | 100.000 | `VERIFIED` |
| `DIM-002` | `OVERALL_BOUNDING_DIMENSION_Y` | TOP | 60.0 | 60.000 | `VERIFIED` |
| `DIM-003` | `OVERALL_BOUNDING_DIMENSION_Z` | FRONT | 40.0 | 40.000 | `VERIFIED` |
| `DIM-004` | `HOLE_POSITION_X` | TOP | 25.0 | 25.000 | `VERIFIED` |
| `DIM-005` | `HOLE_POSITION_Y` | TOP | 30.0 | 30.000 | `VERIFIED` |
| `DIM-006` | `STEP_LENGTH_X` | TOP | 50.0 | 50.000 | `VERIFIED` |
| `DIM-007` | `STEP_HEIGHT_Z` | FRONT | 20.0 | 20.000 | `VERIFIED` |
| `CALL-001` | `HOLE-H1` | TOP | 1x Ø10.0 THRU | 10.000 | `VERIFIED` |
| `LAYOUT_SHEET_CLEARANCE` | `Renderer layout QA` |  | All views and annotation text inside frame, clear of title block | All clear | `PASS` |
| `TB_revision` | `DrawingSpec` |  | Present | A | `PASS` |
| `TB_drawing_number` | `DrawingSpec` |  | Present | DWG-A9-001 | `PASS` |
| `TB_part_name` | `DrawingSpec` |  | Present | A9_Prototype_Stepped_Block | `PASS` |

---

## 6. Technical Limitations & Next Steps
1. **PDF Export:** Native TechDraw PDF export requires the FreeCAD GUI. This pipeline produces the native `.FCStd`, the `.dxf`, and a sheet PDF/SVG rebuilt from the DXF geometry plus the A4 template and title block.
2. **LLM Provider:** A real model generated this DrawingSpec; it was accepted only after deterministic validation.
3. **Hidden geometry:** Dimensions whose reference geometry is hidden in every orthographic view (e.g. blind-pocket depth) are reported as `NOT_RENDERABLE`; a section view is required.
4. **Engineering judgement:** Datums, tolerances and GD&T remain engineer decisions; AI-proposed tolerances are rejected unless escalated for review.

# AI-CAD Engineering Automation — MVP Demonstration Report

**Execution Status:** `SUCCESS`  
**Drawing Completeness:** `COMPLETE_VERIFIED`  
**Timestamp:** `2026-12-07T11:06:26.486580`  
**LLM Provider Status:** `REAL` (RealLLMProvider (gemini))

---

## 1. Input Specification
- **STEP File:** `C:\Users\Chandra Shekar\Downloads\AI-CAD-Engineering-Automation\sprints\A4_reference_drawing_workflow\outputs\reference_part.step`
- **File Size:** `23,134 bytes`
- **SHA-256:** `5c2983d12a84b6c2edbeab0e960bfde982cf6bdb65c1da8bcb35683b3aed3b1f`

---

## 2. Geometry Inspection & Trusted Evidence
Geometry was extracted directly from the STEP BRep model via FreeCAD OpenCASCADE kernel:
- **Observed Bounding Box:** `120.0 mm (X) × 80.0 mm (Y) × 20.0 mm (Z)`
- **Volume:** `160,000.00 mm³`
- **Circular Edges Count:** `16`
- **Holes (full-circle groups):** `4x D=10.0 mm`
- **Evidence ↔ STEP consistency:** `CONSISTENT` (8 checks)

---

## 3. LLM Provider Execution
- **Provider Type:** `REAL`
- **Provider Name:** `RealLLMProvider (gemini)`
- **Is Real Model:** `True`
- **Mode:** `N/A`
- **Provider Note:** Configured via GEMINI_API_KEY

### Telemetry & Output Artifacts:
- **Requested Model:** `gemini-3.5-flash`
- **Succeeded Model:** `gemini-3.5-flash-lite`
- **Total Latency:** `124.707s`
- **Model Version:** `gemini-3.5-flash-lite`
- **Response ID:** `T0cWa-z2OZemg8UP55_ugAQ`
- **Finish Reason:** `STOP`
- **Token Usage:** `{'promptTokenCount': 4936, 'candidatesTokenCount': 1516, 'totalTokenCount': 6452, 'promptTokensDetails': [{'modality': 'TEXT', 'tokenCount': 4936}], 'serviceTier': 'standard'}`
- **Execution Trace Artifact:** `provider_execution_trace.json`
- **Raw Response Envelope Artifact:** `raw_model_response.json`
- **Reproducibility Note:** Saved trace and hashes provide execution provenance but do not guarantee bitwise reproducibility across API versions or non-deterministic sampling.

> **Honesty Declaration:** The LLM operated through the engineering CAD harness. It did not directly become the geometric source of truth.

---

## 4. Evidence Validation Gates (Fail-Closed)
- **Validation Status:** `PASS`
- **Validation Reason:** Evidence consistent

**Proposal rounds (validator feedback loop):**

| Round | Status | Reason |
|---|---|---|
| 0 | `REJECT` | POSITION_HINT_INVALID: position_hint for HOLE-H1 must provide numeric center_x and center_y |
| 1 | `REJECT` | Wrong dimension OVERALL_BOUNDING_DIMENSION_X: 120.0 != 120.0 |
| 2 | `PASS` | Evidence consistent |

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
- **Native FreeCAD Drawing:** [`C:\Users\Chandra Shekar\Downloads\AI-CAD-Engineering-Automation\demo_outputs_a10_real_a4\mechanical_drawing.FCStd`](file:///C:/Users/Chandra Shekar/Downloads/AI-CAD-Engineering-Automation/demo_outputs_a10_real_a4/mechanical_drawing.FCStd) (`16,573 bytes`)
- **DXF Vector Export:** [`C:\Users\Chandra Shekar\Downloads\AI-CAD-Engineering-Automation\demo_outputs_a10_real_a4\mechanical_drawing.dxf`](file:///C:/Users/Chandra Shekar/Downloads/AI-CAD-Engineering-Automation/demo_outputs_a10_real_a4/mechanical_drawing.dxf) (`51,577 bytes`)
- **Sheet Preview SVG:** [`C:\Users\Chandra Shekar\Downloads\AI-CAD-Engineering-Automation\demo_outputs_a10_real_a4\mechanical_drawing_sheet.svg`](file:///C:/Users/Chandra Shekar/Downloads/AI-CAD-Engineering-Automation/demo_outputs_a10_real_a4/mechanical_drawing_sheet.svg)
- **Sheet PDF:** [`C:\Users\Chandra Shekar\Downloads\AI-CAD-Engineering-Automation\demo_outputs_a10_real_a4\mechanical_drawing_sheet.pdf`](file:///C:/Users/Chandra Shekar/Downloads/AI-CAD-Engineering-Automation/demo_outputs_a10_real_a4/mechanical_drawing_sheet.pdf)
- **Sheet PNG:** [`C:\Users\Chandra Shekar\Downloads\AI-CAD-Engineering-Automation\demo_outputs_a10_real_a4\mechanical_drawing_sheet.png`](file:///C:/Users/Chandra Shekar/Downloads/AI-CAD-Engineering-Automation/demo_outputs_a10_real_a4/mechanical_drawing_sheet.png)
- **PDF Export Status:** `Sheet PDF generated from DXF + template: C:\Users\Chandra Shekar\Downloads\AI-CAD-Engineering-Automation\demo_outputs_a10_real_a4\mechanical_drawing_sheet.pdf`
- **Sheet / Scale:** `A4 landscape (297 x 210 mm)` at `1:1`
- **Views:** `TOP` (1:1), `FRONT` (1:1)
- **Annotations verified numerically:** `12/12`

### TechDraw Semantic Resolution, Attachment & Numeric Verification:
| Requirement / Item | Target Source | View | Expected | Measured | Status |
|---|---|---|---|---|---|
| `VIEW_TOP` | `A6 DrawingSpec` |  | Direction (0.0, 0.0, 1.0) | View created with direction Vector (0.0, 0.0, 1.0) | `PASS` |
| `VIEW_FRONT` | `A6 DrawingSpec` |  | Direction (0.0, -1.0, 0.0) | View created with direction Vector (0.0, -1.0, 0.0) as SECTION A-A through (60.0, 40.0, 15.0) | `PASS` |
| `DIM-001` | `OVERALL_BOUNDING_DIMENSION_X` | TOP | 120.0 | 120.000 | `VERIFIED` |
| `DIM-002` | `OVERALL_BOUNDING_DIMENSION_Y` | TOP | 80.0 | 80.000 | `VERIFIED` |
| `DIM-003` | `OVERALL_BOUNDING_DIMENSION_Z` | FRONT | 20.0 | 20.000 | `VERIFIED` |
| `DIM-004` | `POCKET_BOUNDING_X` | TOP | 60.0 | 60.000 | `VERIFIED` |
| `DIM-005` | `POCKET_BOUNDING_Y` | TOP | 40.0 | 40.000 | `VERIFIED` |
| `DIM-006` | `POCKET_BOUNDING_Z` | FRONT | 10.0 | 10.000 | `VERIFIED` |
| `DIM-007` | `HOLE_POSITION_X` | TOP | 15.0 | 15.000 | `VERIFIED` |
| `DIM-008` | `HOLE_POSITION_X` | TOP | 15.0 | 15.000 | `VERIFIED` |
| `DIM-009` | `HOLE_POSITION_Y` | TOP | 15.0 | 15.000 | `VERIFIED` |
| `DIM-010` | `HOLE_POSITION_Y` | TOP | 15.0 | 15.000 | `VERIFIED` |
| `CALL-001` | `HOLE-H1` | TOP | 4x Ø10.0 THRU | 10.000 | `VERIFIED` |
| `LAYOUT_SHEET_CLEARANCE` | `Renderer layout QA` |  | All views and annotation text inside frame, clear of title block | All clear | `PASS` |
| `NOTE` | `corner_fillet` |  | 10.0 | 10.000 | `VERIFIED` |
| `TB_revision` | `DrawingSpec` |  | Present | B | `PASS` |
| `TB_drawing_number` | `DrawingSpec` |  | Present | DWG-A8-001 | `PASS` |
| `TB_part_name` | `DrawingSpec` |  | Present | A4_Prototype_Reference_Plate | `PASS` |

---

## 6. Technical Limitations & Next Steps
1. **PDF Export:** Native TechDraw PDF export requires the FreeCAD GUI. This pipeline produces the native `.FCStd`, the `.dxf`, and a sheet PDF/SVG rebuilt from the DXF geometry plus the A4 template and title block.
2. **LLM Provider:** A real model generated this DrawingSpec; it was accepted only after deterministic validation.
3. **Hidden geometry:** Dimensions whose reference geometry is hidden in every orthographic view (e.g. blind-pocket depth) are reported as `NOT_RENDERABLE`; a section view is required.
4. **Engineering judgement:** Datums, tolerances and GD&T remain engineer decisions; AI-proposed tolerances are rejected unless escalated for review.

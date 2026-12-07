# AI-CAD Engineering Automation — MVP Demonstration Report

**Execution Status:** `SUCCESS`  
**Timestamp:** `2026-10-25T15:13:14.289771`  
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
- **Mounting Holes (D=10mm):** `4 holes identified`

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
- **Total Latency:** `11.544s`
- **Model Version:** `gemini-3.5-flash-lite`
- **Response ID:** `O8_dasC-EsCM694PpOubiAc`
- **Finish Reason:** `STOP`
- **Token Usage:** `{'promptTokenCount': 3030, 'candidatesTokenCount': 1062, 'totalTokenCount': 4092, 'promptTokensDetails': [{'modality': 'TEXT', 'tokenCount': 3030}], 'serviceTier': 'standard'}`
- **Execution Trace Artifact:** `provider_execution_trace.json`
- **Raw Response Envelope Artifact:** `raw_model_response.json`
- **Reproducibility Note:** Saved trace and hashes provide execution provenance but do not guarantee bitwise reproducibility across API versions or non-deterministic sampling.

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
- **Native FreeCAD Drawing:** [`C:\Users\Chandra Shekar\Downloads\AI-CAD-Engineering-Automation\demo_outputs_live_smoke_02\mechanical_drawing.FCStd`](file:///C:/Users/Chandra Shekar/Downloads/AI-CAD-Engineering-Automation/demo_outputs_live_smoke_02/mechanical_drawing.FCStd) (`8,697 bytes`)
- **DXF Vector Export:** [`C:\Users\Chandra Shekar\Downloads\AI-CAD-Engineering-Automation\demo_outputs_live_smoke_02\mechanical_drawing.dxf`](file:///C:/Users/Chandra Shekar/Downloads/AI-CAD-Engineering-Automation/demo_outputs_live_smoke_02/mechanical_drawing.dxf) (`28,799 bytes`)
- **PDF Export Status:** `NOT SUPPORTED HEADLESS — FreeCAD TechDraw PDF requires Qt display (GUI context)`

### TechDraw Semantic Resolution & Attachment:
| Requirement / Item | Target Source | Expected | Observed | Status |
|---|---|---|---|---|
| `VIEW_VIEW_FRONT` | `A6 DrawingSpec` | Direction (0.0, 0.0, -1.0) | View created with direction Vector (0.0, 0.0, -1.0) | `PASS` |
| `VIEW_VIEW_BOTTOM` | `A6 DrawingSpec` | Direction (0.0, 1.0, 0.0) | View created with direction Vector (0.0, 1.0, 0.0) | `PASS` |
| `VIEW_VIEW_ISO` | `A6 DrawingSpec` | Direction (1.0, 1.0, 1.0) | View created with direction Vector (1.0, 1.0, 1.0) | `PASS` |
| `DIM-001` | `OVERALL_BOUNDING_DIMENSION_X` | 120.0 | Attached successfully | `NOT_VERIFIED` |
| `DIM-002` | `OVERALL_BOUNDING_DIMENSION_Y` | 80.0 | Attached successfully | `NOT_VERIFIED` |
| `DIM-003` | `OVERALL_BOUNDING_DIMENSION_Z` | 20.0 | Attached successfully | `NOT_VERIFIED` |
| `DIM-004` | `POCKET_LENGTH_X` | 60.0 | Semantic ref 'POCKET_LENGTH_X' unresolved | `UNRESOLVED` |
| `DIM-005` | `POCKET_WIDTH_Y` | 40.0 | Semantic ref 'POCKET_WIDTH_Y' unresolved | `UNRESOLVED` |
| `DIM-006` | `POCKET_DEPTH_Z` | 10.0 | Semantic ref 'POCKET_DEPTH_Z' unresolved | `UNRESOLVED` |
| `CALL-001` | `HOLE-H1` | 4x Ø10.0 THRU | Feature ref 'HOLE-H1' unresolved | `UNRESOLVED` |
| `TB_revision` | `DrawingSpec` | Present | B | `PASS` |
| `TB_drawing_number` | `DrawingSpec` | Present | DWG-A8-001 | `PASS` |
| `TB_part_name` | `DrawingSpec` | Present | A4_Prototype_Reference_Plate | `PASS` |

---

## 6. Technical Limitations & Next Steps
1. **Headless PDF Export:** FreeCAD TechDraw PDF export requires Qt GUI display libraries. In headless CI/CLI environments, the native `.FCStd` document and `.dxf` vector exports are produced. Opening the `.FCStd` in FreeCAD GUI permits immediate PDF export.
2. **Real LLM Integration:** `RealLLMProvider` is implemented as an extensible plug-in. Exporting `GEMINI_API_KEY` enables real-model generation; in this run, `MockLLMProvider` was used for reproducible, deterministic pipeline execution.
3. **Pocket Dimensioning:** Pocket depth and width resolution is flagged as `UNRESOLVED` in TechDraw rather than silently guessed.

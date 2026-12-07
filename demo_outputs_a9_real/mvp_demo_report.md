# AI-CAD Engineering Automation — MVP Demonstration Report

**Execution Status:** `SUCCESS`  
**Timestamp:** `2026-10-25T15:30:15.169916`  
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
- **Mounting Holes (D=10mm):** `1 holes identified`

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
- **Total Latency:** `9.602s`
- **Model Version:** `gemini-3.5-flash-lite`
- **Response ID:** `NtPdasKCLMaI694PyIugyQY`
- **Finish Reason:** `STOP`
- **Token Usage:** `{'promptTokenCount': 2733, 'candidatesTokenCount': 665, 'totalTokenCount': 3398, 'promptTokensDetails': [{'modality': 'TEXT', 'tokenCount': 2733}], 'serviceTier': 'standard'}`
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
- **Native FreeCAD Drawing:** [`C:\Users\Chandra Shekar\Downloads\AI-CAD-Engineering-Automation\demo_outputs_a9_real\mechanical_drawing.FCStd`](file:///C:/Users/Chandra Shekar/Downloads/AI-CAD-Engineering-Automation/demo_outputs_a9_real/mechanical_drawing.FCStd) (`7,403 bytes`)
- **DXF Vector Export:** [`C:\Users\Chandra Shekar\Downloads\AI-CAD-Engineering-Automation\demo_outputs_a9_real\mechanical_drawing.dxf`](file:///C:/Users/Chandra Shekar/Downloads/AI-CAD-Engineering-Automation/demo_outputs_a9_real/mechanical_drawing.dxf) (`12,064 bytes`)
- **PDF Export Status:** `NOT SUPPORTED HEADLESS — FreeCAD TechDraw PDF requires Qt display (GUI context)`

### TechDraw Semantic Resolution & Attachment:
| Requirement / Item | Target Source | Expected | Observed | Status |
|---|---|---|---|---|
| `VIEW_TOP` | `A6 DrawingSpec` | Direction (0.0, 0.0, 1.0) | View created with direction Vector (0.0, 0.0, 1.0) | `PASS` |
| `DIM-001` | `OVERALL_BOUNDING_DIMENSION_X` | 100.0 | Attached successfully | `NOT_VERIFIED` |
| `DIM-002` | `OVERALL_BOUNDING_DIMENSION_Y` | 60.0 | Attached successfully | `NOT_VERIFIED` |
| `DIM-003` | `OVERALL_BOUNDING_DIMENSION_Z` | 40.0 | Attached successfully | `NOT_VERIFIED` |
| `CALL-001` | `HOLE-H1` | 1x Ø10.0 THRU | Feature ref 'HOLE-H1' unresolved | `UNRESOLVED` |
| `TB_revision` | `DrawingSpec` | Present | A | `PASS` |
| `TB_drawing_number` | `DrawingSpec` | Present | DWG-A9-001 | `PASS` |
| `TB_part_name` | `DrawingSpec` | Present | A9_Prototype_Stepped_Block | `PASS` |

---

## 6. Technical Limitations & Next Steps
1. **Headless PDF Export:** FreeCAD TechDraw PDF export requires Qt GUI display libraries. In headless CI/CLI environments, the native `.FCStd` document and `.dxf` vector exports are produced. Opening the `.FCStd` in FreeCAD GUI permits immediate PDF export.
2. **Real LLM Integration:** `RealLLMProvider` is implemented as an extensible plug-in. Exporting `GEMINI_API_KEY` enables real-model generation; in this run, `MockLLMProvider` was used for reproducible, deterministic pipeline execution.
3. **Pocket Dimensioning:** Pocket depth and width resolution is flagged as `UNRESOLVED` in TechDraw rather than silently guessed.

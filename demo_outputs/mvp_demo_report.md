# AI-CAD Engineering Automation — MVP Demonstration Report

**Execution Status:** `SUCCESS`  
**Timestamp:** `2026-10-25T03:37:07.338905`  
**LLM Provider Status:** `MOCK` (MockLLMProvider)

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
- **Provider Type:** `MOCK`
- **Provider Name:** `MockLLMProvider`
- **Is Real Model:** `False`
- **Mode:** `valid_output`
- **Provider Note:** Deterministic simulation for pipeline validation. No external API calls made.

> **Honesty Declaration:** The LLM operated through the engineering CAD harness. It did not directly become the geometric source of truth.

---

## 4. Evidence Validation Gates (Fail-Closed)
- **Validation Status:** `PASS`
- **Validation Reason:** Evidence consistent

All LLM proposals are verified against CAD ground truth before rendering:
1. JSON parse integrity
2. Feature existence in evidence
3. Spatial uniqueness check (flags ambiguous identical holes)
4. Overall bounding dimensions check
5. Tolerance guard
6. Topology reference guard (rejects raw Edge/Face names)

---

## 5. Rendered Drawing Artifacts
- **Native FreeCAD Drawing:** [`C:\Users\Chandra Shekar\Downloads\AI-CAD-Engineering-Automation\demo_outputs\mechanical_drawing.FCStd`](file:///C:/Users/Chandra Shekar/Downloads/AI-CAD-Engineering-Automation/demo_outputs/mechanical_drawing.FCStd) (`6,015 bytes`)
- **DXF Vector Export:** [`C:\Users\Chandra Shekar\Downloads\AI-CAD-Engineering-Automation\demo_outputs\mechanical_drawing.dxf`](file:///C:/Users/Chandra Shekar/Downloads/AI-CAD-Engineering-Automation/demo_outputs/mechanical_drawing.dxf) (`9,970 bytes`)
- **PDF Export Status:** `NOT SUPPORTED HEADLESS — FreeCAD TechDraw PDF requires Qt display (GUI context)`

### TechDraw Semantic Resolution & Attachment:
| Requirement / Item | Target Source | Expected | Observed | Status |
|---|---|---|---|---|
| `VIEW_FRONT` | `A6 DrawingSpec` | Direction (0.0, 0.0, 1.0) | View created with direction Vector (0.0, 0.0, 1.0) | `PASS` |
| `DIM-001` | `OVERALL_BOUNDING_DIMENSION_X` | 120.0 | Attached successfully | `NOT_VERIFIED` |
| `CALL-001` | `HOLE-H1` | 4x Ø10.0 THRU | Feature ref 'HOLE-H1' unresolved | `UNRESOLVED` |
| `TB_revision` | `DrawingSpec` | Present | B | `PASS` |
| `TB_drawing_number` | `DrawingSpec` | Present | DWG-A8-001 | `PASS` |
| `TB_part_name` | `DrawingSpec` | Present | A4_Prototype_Reference_Plate | `PASS` |

---

## 6. Technical Limitations & Next Steps
1. **Headless PDF Export:** FreeCAD TechDraw PDF export requires Qt GUI display libraries. In headless CI/CLI environments, the native `.FCStd` document and `.dxf` vector exports are produced. Opening the `.FCStd` in FreeCAD GUI permits immediate PDF export.
2. **Real LLM Integration:** `RealLLMProvider` is implemented as an extensible plug-in. Exporting `GEMINI_API_KEY` enables real-model generation; in this run, `MockLLMProvider` was used for reproducible, deterministic pipeline execution.
3. **Pocket Dimensioning:** Pocket depth and width resolution is flagged as `UNRESOLVED` in TechDraw rather than silently guessed.

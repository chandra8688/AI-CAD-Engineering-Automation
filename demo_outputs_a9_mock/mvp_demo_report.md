# AI-CAD Engineering Automation — MVP Demonstration Report

**Execution Status:** `VALIDATION_REJECTED`  
**Timestamp:** `2026-10-25T15:30:05.291155`  
**LLM Provider Status:** `MOCK` (MockLLMProvider)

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
- **Drawing Rendering:** BLOCKED by EvidenceValidator (safe fail-closed execution).
- **Artifacts:** No drawing document generated.

---

## 6. Technical Limitations & Next Steps
1. **Headless PDF Export:** FreeCAD TechDraw PDF export requires Qt GUI display libraries. In headless CI/CLI environments, the native `.FCStd` document and `.dxf` vector exports are produced. Opening the `.FCStd` in FreeCAD GUI permits immediate PDF export.
2. **Real LLM Integration:** `RealLLMProvider` is implemented as an extensible plug-in. Exporting `GEMINI_API_KEY` enables real-model generation; in this run, `MockLLMProvider` was used for reproducible, deterministic pipeline execution.
3. **Pocket Dimensioning:** Pocket depth and width resolution is flagged as `UNRESOLVED` in TechDraw rather than silently guessed.

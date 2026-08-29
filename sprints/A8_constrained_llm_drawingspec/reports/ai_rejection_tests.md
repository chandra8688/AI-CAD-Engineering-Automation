# A8 AI Output Rejection Tests

This document formalizes the results of feeding invalid AI proposals into the deterministic DrawingSpec pipeline, proving that the Evidence Consistency Validator aggressively blocks hallucinations and unsupported engineering claims.

## Case A: Correct Request
**Model Proposal:** Structurally valid DrawingSpec perfectly aligned with A4 geometry observations.
**Result:** `PASS`. Output routed to deterministic FreeCAD renderer.

## Case B: Wrong Dimension
**Model Proposal:** Attempted to claim `OVERALL_BOUNDING_DIMENSION_X` = `130.0` mm.
**Evidence Source:** A4 bounding box explicitly reports Length = `120.0` mm.
**Result:** `REJECT / MISMATCH`. The validator blocked the pipeline immediately: "Wrong dimension OVERALL_BOUNDING_DIMENSION_X: 130.0 != 120.0".

## Case C: Nonexistent Feature
**Model Proposal:** Attempted to attach a callout to `HOLE-H99`.
**Evidence Source:** A2/A3 Feature Recognition reports only H1, H2, H3, H4.
**Result:** `REJECT / UNRESOLVED`. The validator blocked the pipeline: "Nonexistent feature: HOLE-H99". The A7 renderer was never called, preventing FreeCAD from crashing or hallucinating attachments.

## Case D: Unsupported Tolerance
**Model Proposal:** Attempted to assign a `±0.1 mm` symmetric tolerance to the overall dimension.
**Evidence Source:** No tolerance is provided in the baseline engineering requirement; this is an AI invention.
**Result:** `REJECT / ENGINEER_REQUIRED`. The validator flagged the unsupported tolerance because the AI failed to mark `requires_engineer_review`. The AI is not an engineering authority.

## Case E: Invalid FreeCAD Reference
**Model Proposal:** Attempted to directly manipulate CAD by supplying `"source_reference": {"type": "implementation", "value": "Edge99"}`.
**Evidence Source:** System contract prohibits AI from directly specifying topology indices.
**Result:** `REJECT`. The validator blocked the AI from trying to bypass the semantic abstraction layer.

## Case F: Valid Assumption
**Model Proposal:** Proposed a prototype datum but explicitly set `requires_engineer_review: true` in the automation metadata.
**Result:** `PASS`. The validator accepts AI assumptions ONLY when explicitly labelled as requiring human authority.

## Conclusion
The deterministic pipeline successfully completely isolates the FreeCAD engine from AI hallucinations. The AI operates safely in a sandbox where it can only propose engineering intent (JSON), which is rigidly gate-kept by absolute geometric facts.

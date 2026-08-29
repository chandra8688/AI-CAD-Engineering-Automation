# Sprint A6: DrawingSpec & Traceability Design Report

## 1. Why DrawingSpec Exists
DrawingSpec is the formal intermediate representation (IR) connecting the engineering intent extracted from CAD geometry to the final visual rendering on an engineering drawing. It answers "WHAT SHOULD APPEAR ON THE DRAWING?" without polluting the engineering logic with "HOW DID FREECAD IMPLEMENT IT?" 
This decoupling ensures that if the topological ordering of the STEP file changes, or if we swap out the renderer entirely, the engineering intent remains perfectly intact and verifiable.

## 2. Schema Structure
The DrawingSpec is a strict JSON object with mandatory top-level keys:
- `metadata`: Document identity and versioning.
- `part`: Link to the physical part and semantic features.
- `views`: Explicit mapping of named orthographic/isometric projections and their intended direction vectors.
- `dimensions`: All intended dimensions.
- `callouts`: Annotations for holes/threads/surface finishes.
- `sections` & `notes`: Cut planes and text blocks.
- `datums`: Formal geometric datum selections (explicitly tracked as assumptions unless validated).
- `title_block`: Extracted metadata for the sheet.
- `validation_requirements`: Explicit list of IDs that MUST be successfully resolved in the final rendered drawing.

## 3. Semantic Identity vs Implementation Reference
- **Semantic Identity**: `HOLE-H1` or `OVERALL_BOUNDING_DIMENSION_X`. This identity is stable. It describes the physical engineering intent.
- **Implementation Reference**: `Vertex1` or `Edge14`. This identity is fragile. It is generated deterministically by the rendering engine at runtime, and DrawingSpec only stores it as an ephemeral mapping under `source_reference.implementation_reference` when bridging to TechDraw. It is explicitly NOT the long-term identity of the feature.

## 4. Traceability
Every single element has machine-readable traceability:
`Dimension (DIM-004)` → `Semantic Feature (POCKET_BOUNDING_X)` → `Automation Status (NOT_AUTOMATED)` → `Implementation (UNRESOLVED)`.
This unbroken chain ensures an engineer can trace exactly why a dimension exists and whether an AI/algorithm hallucinated it or derived it from a verified A3 Geometric Observation.

## 5. Automation-Status Classification
Every drawing element must explicitly declare its automation capability:
- `DETERMINISTIC`
- `RULE_BASED`
- `PROVEN_IN_A5`
- `PROTOTYPE_ASSUMPTION`
- `ENGINEER_REQUIRED`
- `NOT_AUTOMATED`
- `UNRESOLVED`

## 6. Engineering Assumptions
Any piece of data that cannot be mathematically proven by the STEP file geometry (such as designating the bottom face as Datum A for CNC milling) must be explicitly flagged with `PROTOTYPE_ENGINEERING_ASSUMPTION`. This protects the system from hallucinating ISO standards compliance.

## 7. Relation to Sprints A1-A5
- **A1/A2/A3**: Feed verified geometry observations into the `part.known_features` field.
- **A4**: Provided the initial human-driven layout and baseline logic.
- **A5**: Provided the `PROVEN_IN_A5` boundaries for what the automated FreeCAD renderer can and cannot achieve robustly.

## 8. Answers to Critical Checks
1. **Can DrawingSpec be used without knowing FreeCAD implementation details?** 
   **YES**. The schema natively isolates FreeCAD topological names inside an optional `implementation_reference` block, leaving the main identity completely agnostic.
2. **Can a future renderer map semantic feature IDs to current FreeCAD geometry references?**
   **YES**. The renderer uses the semantic ID to look up the 3D bounding box coordinates / feature extraction properties from A3, then performs a dynamic spatial search at runtime to find the new TechDraw EdgeN/VertexN.
3. **Can a future LLM generate/modify DrawingSpec without directly touching FreeCAD APIs?**
   **YES**. The LLM only needs to produce standard JSON matching this strict schema, dealing purely in engineering concepts.
4. **Can A7 validate a drawing against DrawingSpec?**
   **YES**. The `validation_requirements` block defines exactly which dimensions and views must exist in the final output.
5. **Can an engineer review the specification independently of the renderer?**
   **YES**. The JSON is heavily structured and human-readable, tracking exactly what is deterministic and what requires human review.

## 9. Limitations
- We cannot currently define complex cross-sections natively in semantic terms that the TechDraw engine can perfectly interpret without human alignment parameters.
- Text placement/overlap is not handled by the semantic spec; it remains a renderer layout problem.

## 10. A7 Implications
Sprint A7 (the Drawing Generator) will take this `DrawingSpec` as input, initialize a FreeCAD scene, load the STEP, execute the dynamic spatial search to populate the `implementation_reference` maps, render the page, and output the final validated FCStd drawing alongside an explicit validation compliance matrix.

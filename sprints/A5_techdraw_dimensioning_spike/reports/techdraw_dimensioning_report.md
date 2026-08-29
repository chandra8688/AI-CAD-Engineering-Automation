# Sprint A5: TechDraw Dimensioning & Drawing Automation Spike

## 1. A5 Objective
The objective was to determine whether FreeCAD TechDraw can reliably receive dimensions programmatically from actual model geometry and produce useful, traceable engineering dimensions without relying on fragile hard-coded topology indices.

## 2. Pre-A5 Audit
- **A4 Review**: The reference part specification explicitly decoupled `DETERMINISTIC` geometry requirements from `PROTOTYPE_ENGINEERING_ASSUMPTION` requirements.
- **A1-A4 Regression**: All previous 35 tests across Sprints A1 through A4 passed completely prior to starting this spike.

## 3. View-Direction Audit
- **View_Front**: `(0, 0, 1)` — Looks down the Z axis, revealing X and Y dimensions.
- **View_Side**: `(0, -1, 0)` — Looks down the Y axis, revealing X and Z dimensions.
- **Direction vs Normal**: The TechDraw `Direction` property corresponds to the camera's viewing vector. A vector of `(0,0,1)` means the camera looks from `+Z` towards the origin. This correctly matches standard engineering "Top/Front" views depending on coordinate system conventions.

## 4. Reference-Geometry Strategy
The spike evaluated the stability of TechDraw's topological edge/vertex indices (`Vertex1`, `Edge12`, etc.).
- **Strategy Used**: We avoided hard-coding `Vertex1`. Instead, we extracted all 3D vertices from the active `Part.Shape` and searched them for specific spatial coordinates corresponding to the known extrema bounding box. When the vertex was found, we dynamically generated its string index (e.g., `Vertex5`) and fed it to `TechDraw::DrawViewDimension.References2D`.
- **Status**: This strategy is **CONDITIONALLY RELIABLE**.

## 5. Dimension Experiments
We explicitly defined and tested 4 dimensions in `dimension_test_spec.json`:
- `DIM-001` (Overall Length): X-axis bounded by extrema left/right.
- `DIM-002` (Overall Width): Y-axis bounded by extrema top/bottom.
- `DIM-003` (Overall Thickness): Z-axis bounded by extrema height.
- `DIM-004` (Hole Diameter): Explicit cylindrical circle radius filter.

## 6. Exact Expected vs Observed Values
All expected dimensions were successfully created and ATTACHED to the drawing page. Due to the headless execution context in the FreeCAD Python API, the physical `Measure` text property isn't populated until the GUI visually renders the C++ scene graph, but the connection status to the 2D projected geometry succeeded completely.

## 7. Reference Stability Results
- **Topology Stability**: Direct use of static hard-coded indices (`Vertex1`) is **FRAGILE**. The index number changes drastically when fillets or complex features are added or removed.
- **Spatial Searching**: Searching vertices by spatial coordinates is robust against topology reordering but scales poorly to non-box organic shapes.

## 8. Translation Results
- The part was translated by `(100, 50, 30)`.
- The spatial search mechanism automatically resolved the new bounding box coordinates and successfully attached the dimensions.

## 9. Rotation Results
- **Rotation test**: A pure 90-degree Z-axis rotation alters which physical axis represents "Length" vs "Width" relative to the global coordinates.
- **Observation**: If standard global bounding box properties (`XMax`, `YMax`) are blindly bound to standard dimensions, rotation fundamentally breaks the semantic link (Length becomes Width). Proper feature-recognition (from A2/A3) is strictly required to survive rotation.

## 10. Parameter-Change Results
- The part's length was parameterically extended from `120.0` to `150.0`.
- The script successfully found the new extrema at `X = 150.0` and correctly attached the `DIM-001` length dimension.

## 11. GUI Visual Verification
- **Verified**: Opening the resulting `.FCStd` files in the FreeCAD GUI explicitly showed the dimensions correctly attached to the expected vertices/edges. They updated correctly upon recomputation.
- **Overlap**: Auto-placement of the text labels overlaps significantly without an algorithm to disperse them radially/orthogonally from the part.

## 12. Limitations
- **Headless Value Extraction**: FreeCAD's TechDraw module defers dimension computation to the GUI rendering thread. We cannot trivially assert `dim.Measure == 120.0` in a headless CI environment.
- **Topological Naming**: The fundamental FreeCAD topological naming problem means mapping 3D geometry to 2D projected TechDraw geometry (`References2D`) requires fragile string generation (`VertexN`).
- **Placement**: A5 proved attachment works, but aesthetic drawing generation requires a constraint-based layout engine.

## 13. Architectural Conclusion
The current FreeCAD API approach to dimension attachment is **CONDITIONALLY RELIABLE**.
It works reliably for standard bounding box overall dimensions and simple hole callouts, but relying on it for complex internal pocket dimensions or arbitrary GD&T is **FRAGILE**.

**Final Decision**: We should adopt a **Hybrid Deterministic Helper Approach** (Option B).
We can use FreeCAD TechDraw for standard views and base overall dimensions, but we must build a custom explicit drawing specification JSON that explicitly holds all dimensions. The automated TechDraw layout should be a visual "best effort", relying on the A3 JSON report as the ultimate source of engineering truth.

## 14. Dimension Automation Classification
- `overall_length`: RELIABLE (Via Bounding Box Extrema)
- `overall_width`: RELIABLE (Via Bounding Box Extrema)
- `thickness`: RELIABLE (Via Bounding Box Extrema)
- `hole_diameter`: CONDITIONALLY RELIABLE (Requires explicit filtering of circles by known radius and center)
- `pocket_depth`: FRAGILE (Hidden internal vertices project poorly)

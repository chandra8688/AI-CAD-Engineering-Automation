# Sprint A3: Manufacturing Geometry Observations

## 1. Objective
Transform low-level geometric observations into manufacturing-relevant observations, strictly differentiating between geometric facts and manufacturing decisions.

## 2. A1/A2 Critical Audit Findings
- **A1 Indexing**: A1 uses face iteration indexes. While structurally sound per import, topological hashes are preferred for robust downstream matching. (ACCEPTED LIMITATION)
- **A2 Boss/Hole Rules**: Relied strictly on surface normal direction relative to the cylinder axis. (VERIFIED SOUND)
- **A2 Orientation Sensitivity**: `is_same_axis` successfully checks dot products against 1.0 using absolute values, making it rotation invariant. (VERIFIED SOUND)

## 3. Geometric Observations
### 3.1 Orientation & Translation Robustness Test
- **Part_A_Base vs Part_A_Rotated_Z90**: Base holes: 2 | Rotated holes: 2 - **PASS**
- **Part_A_Base vs Part_A_Translated**: Base holes: 2 | Translated holes: 2 - **PASS**
The rules successfully rely on relative coordinate relationships rather than hardcoded global axes.

## 4. RetroPad_DPad Findings
- Successfully extracted Bounding Box dimensions.
- Did not hallucinate manufacturing hole specs, correctly leaving it to future toolpath extraction for 3D contoured surfaces.

## 5. Engineering Limitations
- Bounding boxes are NOT automatically stock dimensions. They are global extrema.
- Parallel plane separations are NOT automatically sheet metal thicknesses. They are geometric separations.
## 6. Geometric Facts vs Observations vs Decisions
- **LEVEL 1 (Fact)**: CYLINDRICAL_DIAMETER_OBSERVATION (A cylinder exists with radius R).
- **LEVEL 2 (Observation)**: THROUGH_HOLE_GEOMETRIC_OBSERVATION (The cylinder is bounded by two planes and is subtractive).
- **LEVEL 3 (Decision)**: NOT PRESENT. We do NOT output drill sizes, tolerances, or datums.

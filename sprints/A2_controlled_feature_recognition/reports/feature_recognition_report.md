# Sprint A2: Feature Recognition Report

## 1. Objective
Move from raw geometry to controlled, deterministic, explainable engineering feature candidates.

## 2. Engineering Definition
A feature candidate combines geometric primitives (e.g. cylinder), topology (e.g. adjacent faces), and orientation (e.g. subtractive/additive) to propose an engineering feature.

## 3. Ground Truth & Controlled Tests
- **Part_A.step**: Plate with two through holes. Expected: {'THROUGH_HOLE_CANDIDATE': 2, 'BOSS_CANDIDATE': 0, 'STEPPED_CYLINDRICAL_REGION_CANDIDATE': 0}
- **Part_B.step**: Plate with one cylindrical boss. Expected: {'THROUGH_HOLE_CANDIDATE': 0, 'BOSS_CANDIDATE': 1, 'STEPPED_CYLINDRICAL_REGION_CANDIDATE': 0}
- **Part_C.step**: Stepped cylindrical part. Expected: {'THROUGH_HOLE_CANDIDATE': 0, 'BOSS_CANDIDATE': 0, 'STEPPED_CYLINDRICAL_REGION_CANDIDATE': 1}

## 4. Recognition Rules
- **THROUGH_HOLE_CANDIDATE**: Subtractive cylindrical face bounded by at least 2 circular edges, adjacent to at least 2 planar faces.
- **BOSS_CANDIDATE**: Additive cylindrical face bounded by at least 2 circular edges, adjacent to a base plane and a top plane.
- **STEPPED_CYLINDRICAL_REGION_CANDIDATE**: Multiple additive cylindrical faces sharing the same axis.

## 5. Controlled Evaluation Metrics
| Feature Type | TP | FP | FN | Precision | Recall |
|--------------|----|----|----|-----------|--------|
| THROUGH_HOLE_CANDIDATE | 2 | 0 | 0 | 1.00 | 1.00 |
| BOSS_CANDIDATE | 1 | 3 | 0 | 0.25 | 1.00 |
| STEPPED_CYLINDRICAL_REGION_CANDIDATE | 1 | 0 | 0 | 1.00 | 1.00 |

## 6. RetroPad_DPad Findings
- Status: PASS
- Detected features: 0
- *Honest reporting*: No supported engineering features (holes/bosses) detected. The model consists primarily of B-Splines, generalized cones, or complex fillets not covered by the vocabulary.

## 7. Limitations
- Does not support blind holes reliably without complex graph traversal (depth vs opening detection).
- Rules are strictly boundary-based. Complex filleted holes might fail detection.
- A boss on a curved surface is not currently supported.

## 8. A3 Recommendation
- A3 should leverage these candidates (and global bounding boxes) to propose stock material dimensions and initial machining datum planes.

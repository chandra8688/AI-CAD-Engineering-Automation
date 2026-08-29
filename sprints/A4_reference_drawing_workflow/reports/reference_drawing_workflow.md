# Sprint A4: Reference Engineering Drawing Workflow

## 1. Part Description
- **Name**: A4_Prototype_Reference_Plate
- **Material**: Aluminum 6061-T6
- **Process**: 3-Axis CNC Milling
- **Geometry**: 120x80x20mm rectangular plate with a 60x40x10mm blind pocket, 4x Ø10mm through holes, and filleted corners.

## 2. Chosen Views
- **VIEW_FRONT** (Primary): Reveal primary profile, pocket, and hole positions (Nature: DETERMINISTIC)
- **VIEW_BOTTOM** (Secondary): Reveal thickness and blind pocket depth (Nature: DETERMINISTIC)
- **VIEW_ISO** (Isometric): Quick human visualization of the part (Nature: PROTOTYPE ASSUMPTION)

## 3. Dimensions
| ID | Type | Value | Target View | Purpose | Nature |
|----|------|-------|-------------|---------|--------|
| DIM-001 | overall_length | 120.0 | VIEW_FRONT | Overall stock bounding | DETERMINISTIC |
| DIM-002 | overall_width | 80.0 | VIEW_FRONT | Overall stock bounding | DETERMINISTIC |
| DIM-003 | overall_thickness | 20.0 | VIEW_BOTTOM | Overall stock thickness | DETERMINISTIC |
| DIM-004 | pocket_length | 60.0 | VIEW_FRONT | Pocket bounding | DETERMINISTIC |
| DIM-005 | pocket_width | 40.0 | VIEW_FRONT | Pocket bounding | DETERMINISTIC |
| DIM-006 | pocket_depth | 10.0 | VIEW_BOTTOM | Pocket blind depth | DETERMINISTIC |

## 4. Hole Callouts
- **CALLOUT-H1**: 4x Ã˜10.0 THRU (View: VIEW_FRONT) - PROTOTYPE ASSUMPTION

## 5. Datum Assumptions
- **DATUM-A**: Bottom face (Z=0) - Primary resting plane for milling
> **PROTOTYPE ENGINEERING ASSUMPTION**: The step geometry alone does not prove this is Datum A. We assume it is the primary resting plane for milling.

## 6. Automation Candidates (For A5)
- **HIGH**: Automatic standard view generation (Front, Top, Iso).
- **HIGH**: Automatic extraction of overall bounding dimensions.
- **HIGH**: Automatic extraction of hole parameters.
- **MEDIUM**: Dimension placement in TechDraw (hard due to topological naming in headless mode).
- **LOW**: Datum selection (requires engineering judgment or ML heuristics, not deterministic).

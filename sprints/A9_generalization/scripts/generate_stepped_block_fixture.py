#!/usr/bin/env python
"""
generate_stepped_block_fixture.py — Sprint A9 Geometry Generalization Fixture Generator
========================================================================================

Generates a genuine, distinct mechanical component for generalization testing:
- Component: Stepped Block with single mounting through-hole
- Part Name: A9_Prototype_Stepped_Block
- Dimensions:
    Overall bounding box: 100.0 mm (X) x 60.0 mm (Y) x 40.0 mm (Z)
    Lower step: X in [0, 50], Y in [0, 60], Z in [0, 20]
    Upper step: X in [50, 100], Y in [0, 60], Z in [0, 40]
    Through hole H1: Diameter 10.0 mm, Center (X=25.0, Y=30.0), Through lower step thickness (Z=0..20)
- Calculated Solid Properties:
    Gross volume: (50*60*20) + (50*60*40) = 60,000 + 120,000 = 180,000 mm³
    Hole cylinder volume: pi * (5.0)^2 * 20.0 = 500*pi ≈ 1570.7963 mm³
    Net volume: 180,000 - 1570.7963 = 178,429.2037 mm³
"""

import os
import sys
import json
import math

FREECAD_BIN_CANDIDATES = [
    r"C:\Program Files\FreeCAD 1.1\bin",
    r"C:\Program Files\FreeCAD 1.0\bin",
    r"C:\Program Files\FreeCAD 0.21\bin",
    r"C:\Program Files\FreeCAD 0.20\bin",
    r"C:\Program Files\FreeCAD\bin",
    os.path.expandvars(r"%LOCALAPPDATA%\Programs\FreeCAD\bin"),
]

def setup_freecad():
    try:
        import FreeCAD
        return True
    except ImportError:
        pass
    for cand in FREECAD_BIN_CANDIDATES:
        if os.path.isdir(cand) and cand not in sys.path:
            sys.path.insert(0, cand)
            try:
                import FreeCAD
                return True
            except ImportError:
                pass
    return False

def generate_stepped_block_fixture():
    if not setup_freecad():
        print("ERROR: FreeCAD Python environment could not be initialized.")
        sys.exit(1)

    import FreeCAD
    import Part

    script_dir = os.path.dirname(os.path.abspath(__file__))
    a9_root = os.path.dirname(script_dir)
    fixtures_dir = os.path.join(a9_root, "fixtures")
    os.makedirs(fixtures_dir, exist_ok=True)

    step_output_path = os.path.join(fixtures_dir, "stepped_block.step")
    spec_output_path = os.path.join(fixtures_dir, "stepped_block_spec.json")
    req_output_path = os.path.join(fixtures_dir, "engineering_request_stepped_block.json")

    doc = FreeCAD.newDocument("A9_Stepped_Block")

    # 1. Geometry modeling
    # Lower step: 50 x 60 x 20 mm
    box_lower = Part.makeBox(50.0, 60.0, 20.0)
    # Upper step: 50 x 60 x 40 mm, offset by X=50
    box_upper = Part.makeBox(50.0, 60.0, 40.0)
    box_upper.translate(FreeCAD.Vector(50.0, 0.0, 0.0))

    stepped_solid = box_lower.fuse(box_upper)

    # Through hole H1: Diameter 10.0 (Radius 5.0), Height 20.0, at X=25.0, Y=30.0
    hole_cyl = Part.makeCylinder(5.0, 20.0)
    hole_cyl.translate(FreeCAD.Vector(25.0, 30.0, 0.0))

    part_shape = stepped_solid.cut(hole_cyl)
    part_shape = part_shape.removeSplitter()

    if not part_shape.isValid():
        print("ERROR: Constructed Part shape is invalid!")
        sys.exit(1)

    part_feat = doc.addObject("Part::Feature", "A9_Prototype_Stepped_Block")
    part_feat.Shape = part_shape
    doc.recompute()

    # 2. Compute ground-truth topological and geometric measurements
    bb = part_shape.BoundBox
    circles = []
    for i, e in enumerate(part_shape.Edges):
        if type(e.Curve).__name__ == "Circle":
            circles.append({
                "edge_id": f"Edge{i+1}",
                "radius": round(float(e.Curve.Radius), 4),
                "diameter": round(float(e.Curve.Radius * 2), 4),
                "center": [
                    round(float(e.Curve.Center.x), 2),
                    round(float(e.Curve.Center.y), 2),
                    round(float(e.Curve.Center.z), 2)
                ]
            })

    measured = {
        "part_name": "A9_Prototype_Stepped_Block",
        "bounding_box": {
            "length_x": round(float(bb.XLength), 4),
            "width_y": round(float(bb.YLength), 4),
            "thickness_z": round(float(bb.ZLength), 4)
        },
        "volume_mm3": round(float(part_shape.Volume), 4),
        "solids_count": len(part_shape.Solids),
        "faces_count": len(part_shape.Faces),
        "edges_count": len(part_shape.Edges),
        "vertices_count": len(part_shape.Vertexes),
        "circular_edges_count": len(circles),
        "circular_edges": circles
    }

    # 3. Export STEP fixture
    Part.export([part_feat], step_output_path)
    print(f"Exported STEP fixture -> {step_output_path} ({os.path.getsize(step_output_path):,} bytes)")

    # 4. Create ground-truth spec matching A4 reference_part_spec.json schema
    ground_truth_spec = {
        "metadata": {
            "part_name": "A9_Prototype_Stepped_Block",
            "material_assumption": "Aluminum 6061-T6",
            "process_assumption": "3-Axis CNC Milling",
            "description": "Stepped block with single through-hole for generalization testing (Sprint A9)."
        },
        "geometry": {
            "overall": {
                "length_x": measured["bounding_box"]["length_x"],
                "width_y": measured["bounding_box"]["width_y"],
                "thickness_z": measured["bounding_box"]["thickness_z"]
            },
            "features": {
                "steps": [
                    {
                        "step_id": "STEP-1",
                        "type": "lower_step",
                        "length_x": 50.0,
                        "width_y": 60.0,
                        "height_z": 20.0
                    },
                    {
                        "step_id": "STEP-2",
                        "type": "upper_step",
                        "length_x": 50.0,
                        "width_y": 60.0,
                        "height_z": 40.0
                    }
                ],
                "holes": [
                    {
                        "id": "H1",
                        "type": "through_hole",
                        "diameter": 10.0,
                        "center_x": 25.0,
                        "center_y": 30.0,
                        "depth_z": 20.0
                    }
                ]
            }
        },
        "drawing_requirements": {
            "views": [
                {
                    "id": "VIEW_TOP",
                    "projection": "Primary",
                    "direction": [0.0, 0.0, 1.0],
                    "purpose": "Reveal stepped profile and hole position",
                    "nature": "DETERMINISTIC"
                }
            ],
            "dimensions": [
                {
                    "id": "DIM-001",
                    "type": "overall_length",
                    "value": measured["bounding_box"]["length_x"],
                    "view": "VIEW_TOP",
                    "semantic": "OVERALL_BOUNDING_DIMENSION_X",
                    "nature": "DETERMINISTIC"
                },
                {
                    "id": "DIM-002",
                    "type": "overall_width",
                    "value": measured["bounding_box"]["width_y"],
                    "view": "VIEW_TOP",
                    "semantic": "OVERALL_BOUNDING_DIMENSION_Y",
                    "nature": "DETERMINISTIC"
                },
                {
                    "id": "DIM-003",
                    "type": "overall_thickness",
                    "value": measured["bounding_box"]["thickness_z"],
                    "view": "VIEW_TOP",
                    "semantic": "OVERALL_BOUNDING_DIMENSION_Z",
                    "nature": "DETERMINISTIC"
                }
            ],
            "hole_callouts": [
                {
                    "id": "CALL-001",
                    "feature_id": "HOLE-H1",
                    "targets": ["H1"],
                    "representation": "1x Ø10.0 THRU",
                    "view": "VIEW_TOP",
                    "purpose": "Define mounting hole",
                    "nature": "PROTOTYPE ASSUMPTION"
                }
            ]
        },
        "cad_measured_ground_truth": measured
    }

    with open(spec_output_path, "w", encoding="utf-8") as f:
        json.dump(ground_truth_spec, f, indent=2)
    print(f"Saved ground truth specification -> {spec_output_path}")

    # 5. Create engineering request for this stepped block
    engineering_request = {
        "request_id": "REQ-A9-001",
        "part_name": "A9_Prototype_Stepped_Block",
        "intent": "Create a manufacturing drawing for the stepped block component. Include the primary orthographic views, overall bounding dimensions (length 100mm, width 60mm, thickness 40mm), mounting hole callout for HOLE-H1 (diameter 10mm), and prototype title block. Use standard metric dimensions.",
        "drawing_number": "DWG-A9-001",
        "revision": "A"
    }

    with open(req_output_path, "w", encoding="utf-8") as f:
        json.dump(engineering_request, f, indent=2)
    print(f"Saved engineering request -> {req_output_path}")

if __name__ == "__main__":
    generate_stepped_block_fixture()

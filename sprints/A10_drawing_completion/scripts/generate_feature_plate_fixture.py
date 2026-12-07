#!/usr/bin/env python
"""
generate_feature_plate_fixture.py — Sprint A10 feature-coverage fixture
=======================================================================

Builds a third controlled part that exercises feature types the A4 plate and the
A9 stepped block do not have:

  Part name : A10_Prototype_Feature_Plate
  Plate     : 100 (X) x 60 (Y) x 10 (Z) mm, origin at the minimum corner
  Chamfers  : 4 x 45 deg on the 4 vertical outer corner edges
  Boss      : cylindrical, D=24, 10 mm high on the top face, centre (70, 30)
              -> overall height 20 mm
  Slot      : through, along X, arc centres (18, 30) and (34, 30), width 8
              (full-radius ends R4; overall 14..38 x 26..34)
  Holes     : 2x D=6 through the plate at (70, 10) and (70, 50)

Sized so the fully dimensioned drawing fits an A4 sheet at 1:1.

Writes into ../fixtures/: feature_plate.step, feature_plate_spec.json (trusted
evidence) and engineering_request_feature_plate.json. Run with the FreeCAD 1.1
interpreter (or any Python that can import FreeCAD).
"""

import json
import os
import sys

FREECAD_BIN_CANDIDATES = [
    r"C:\Program Files\FreeCAD 1.1\bin",
    r"C:\Program Files\FreeCAD 1.0\bin",
    r"C:\Program Files\FreeCAD\bin",
    os.path.expandvars(r"%LOCALAPPDATA%\Programs\FreeCAD\bin"),
]

PLATE = (100.0, 60.0, 10.0)
CHAMFER = 4.0
BOSS = {"center": (70.0, 30.0), "diameter": 24.0, "height": 10.0}
SLOT = {"centers": ((18.0, 30.0), (34.0, 30.0)), "width": 8.0}
HOLES = [("H1", 70.0, 10.0), ("H2", 70.0, 50.0)]
HOLE_D = 6.0


def setup_freecad():
    try:
        import FreeCAD  # noqa: F401
        return True
    except ImportError:
        pass
    for cand in FREECAD_BIN_CANDIDATES:
        if os.path.isdir(cand) and cand not in sys.path:
            sys.path.insert(0, cand)
            try:
                import FreeCAD  # noqa: F401
                return True
            except ImportError:
                pass
    return False


def build_shape():
    import FreeCAD
    import Part
    V = FreeCAD.Vector
    lx, wy, tz = PLATE
    plate = Part.makeBox(lx, wy, tz)
    vertical = [e for e in plate.Edges
                if abs(e.Vertexes[0].Point.x - e.Vertexes[1].Point.x) < 1e-9
                and abs(e.Vertexes[0].Point.y - e.Vertexes[1].Point.y) < 1e-9]
    plate = plate.makeChamfer(CHAMFER, vertical)

    cx, cy = BOSS["center"]
    boss = Part.makeCylinder(BOSS["diameter"] / 2.0, BOSS["height"], V(cx, cy, tz))
    solid = plate.fuse(boss)

    (x1, y1), (x2, _) = SLOT["centers"]
    r = SLOT["width"] / 2.0
    slot = Part.makeBox(x2 - x1, 2 * r, tz + 2.0, V(x1, y1 - r, -1.0))
    slot = slot.fuse(Part.makeCylinder(r, tz + 2.0, V(x1, y1, -1.0)))
    slot = slot.fuse(Part.makeCylinder(r, tz + 2.0, V(x2, y1, -1.0)))
    solid = solid.cut(slot)

    for _, hx, hy in HOLES:
        solid = solid.cut(Part.makeCylinder(HOLE_D / 2.0, tz + 2.0, V(hx, hy, -1.0)))
    return solid.removeSplitter()


def evidence():
    lx, wy, tz = PLATE
    (x1, y1), (x2, _) = SLOT["centers"]
    return {
        "metadata": {
            "part_name": "A10_Prototype_Feature_Plate",
            "material_assumption": "Aluminum 6061-T6",
            "process_assumption": "3-Axis CNC Milling",
            "description": "Plate with corner chamfers, a cylindrical boss, a through slot and two holes (Sprint A10).",
        },
        "geometry": {
            "overall": {"length_x": lx, "width_y": wy, "thickness_z": tz + BOSS["height"]},
            "features": {
                "corner_chamfers": {"type": "chamfer", "size": CHAMFER, "count": 4,
                                    "edges": "4 outer vertical edges"},
                "bosses": [{"id": "B1", "type": "cylindrical_boss", "diameter": BOSS["diameter"],
                            "height_z": BOSS["height"], "base_z": tz,
                            "center_x": BOSS["center"][0], "center_y": BOSS["center"][1]}],
                "slots": [{"id": "S1", "type": "through_slot", "axis": "X", "width": SLOT["width"],
                           "center_distance": x2 - x1, "center_x": (x1 + x2) / 2.0, "center_y": y1,
                           "end_center_x": [x1, x2]}],
                "holes": [{"id": hid, "type": "through_hole", "diameter": HOLE_D,
                           "center_x": hx, "center_y": hy, "depth_z": tz} for hid, hx, hy in HOLES],
            },
        },
    }


def request():
    return {
        "request_id": "REQ-A10-001",
        "part_name": "A10_Prototype_Feature_Plate",
        "intent": ("Create a manufacturing drawing for the feature plate: orthographic views, overall "
                   "dimensions, boss size/height/position, slot size and position, hole callout and "
                   "positions, and the corner chamfer."),
        "drawing_number": "DWG-A10-001",
        "revision": "A",
    }


def main():
    if not setup_freecad():
        print("ERROR: FreeCAD could not be imported")
        sys.exit(1)
    import FreeCAD
    import Part

    out = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "fixtures")
    os.makedirs(out, exist_ok=True)
    shape = build_shape()
    if not shape.isValid():
        raise RuntimeError("Generated feature plate is not a valid solid")
    doc = FreeCAD.newDocument("A10_Feature_Plate")
    obj = doc.addObject("Part::Feature", "FeaturePlate")
    obj.Shape = shape
    doc.recompute()
    Part.export([obj], os.path.join(out, "feature_plate.step"))
    with open(os.path.join(out, "feature_plate_spec.json"), "w", encoding="utf-8") as f:
        json.dump(evidence(), f, indent=2)
    with open(os.path.join(out, "engineering_request_feature_plate.json"), "w", encoding="utf-8") as f:
        json.dump(request(), f, indent=2)
    bb = shape.BoundBox
    print(f"SUCCESS: feature plate {bb.XLength} x {bb.YLength} x {bb.ZLength}, volume {shape.Volume:.3f}")


if __name__ == "__main__":
    main()

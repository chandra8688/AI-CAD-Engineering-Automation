#!/usr/bin/env python
"""
generate_hole_plate_fixture.py — Sprint A11 hole-type fixture
=============================================================

A fourth controlled part covering hole types the earlier parts do not have:

  Part name : A11_Prototype_Hole_Plate
  Plate     : 120 (X) x 80 (Y) x 12 (Z) mm, origin at the minimum corner
  Bore      : D20 through at (40, 40)
  Bolt circle: 4x D5.5 through, equally spaced on PCD 44 around the bore
  Counterbore: 2x D6.6 through, CBORE D11 x 6.5 deep, at (85, 15) and (85, 65)
  Countersink: 2x D4.5 through, CSK D9 x 90 deg, at (105, 15) and (105, 65)
  Blind hole : 1x D8 x 6 deep (flat bottom) at (100, 40)

Writes into ../fixtures/: hole_plate.step, hole_plate_spec.json (hand-written
evidence, used to check the extractor) and engineering_request_hole_plate.json.
Run with the FreeCAD 1.1 interpreter.
"""

import json
import math
import os
import sys

FREECAD_BIN_CANDIDATES = [
    r"C:\Program Files\FreeCAD 1.1\bin",
    r"C:\Program Files\FreeCAD 1.0\bin",
    r"C:\Program Files\FreeCAD\bin",
    os.path.expandvars(r"%LOCALAPPDATA%\Programs\FreeCAD\bin"),
]

PLATE = (120.0, 80.0, 12.0)
BORE = {"center": (40.0, 40.0), "diameter": 20.0}
BOLT = {"center": (40.0, 40.0), "pcd": 44.0, "count": 4, "diameter": 5.5, "start_deg": 0.0}
CBORE = {"centers": [(85.0, 15.0), (85.0, 65.0)], "diameter": 6.6, "cb_diameter": 11.0, "cb_depth": 6.5}
CSK = {"centers": [(105.0, 15.0), (105.0, 65.0)], "diameter": 4.5, "csk_diameter": 9.0, "angle": 90.0}
BLIND = {"center": (100.0, 40.0), "diameter": 8.0, "depth": 6.0}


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


def bolt_centres():
    cx, cy = BOLT["center"]
    r = BOLT["pcd"] / 2.0
    out = []
    for k in range(BOLT["count"]):
        a = math.radians(BOLT["start_deg"] + 360.0 * k / BOLT["count"])
        out.append((round(cx + r * math.cos(a), 6), round(cy + r * math.sin(a), 6)))
    return out


def build_shape():
    import FreeCAD
    import Part
    V = FreeCAD.Vector
    lx, wy, tz = PLATE
    solid = Part.makeBox(lx, wy, tz)

    def drill(x, y, d):
        return Part.makeCylinder(d / 2.0, tz + 2.0, V(x, y, -1.0))

    cuts = [drill(*BORE["center"], BORE["diameter"])]
    cuts += [drill(x, y, BOLT["diameter"]) for x, y in bolt_centres()]
    for x, y in CBORE["centers"]:
        cuts.append(drill(x, y, CBORE["diameter"]))
        cuts.append(Part.makeCylinder(CBORE["cb_diameter"] / 2.0, CBORE["cb_depth"] + 1.0,
                                      V(x, y, tz - CBORE["cb_depth"])))
    for x, y in CSK["centers"]:
        cuts.append(drill(x, y, CSK["diameter"]))
        r0, r1 = CSK["diameter"] / 2.0, CSK["csk_diameter"] / 2.0
        h = (r1 - r0) / math.tan(math.radians(CSK["angle"] / 2.0))
        # Cone from the hole radius up to 1 mm above the top face (radius r1 exactly at the top face).
        cuts.append(Part.makeCone(r0, r1 + 1.0 * math.tan(math.radians(CSK["angle"] / 2.0)), h + 1.0, V(x, y, tz - h)))
    bx, by = BLIND["center"]
    cuts.append(Part.makeCylinder(BLIND["diameter"] / 2.0, BLIND["depth"] + 1.0, V(bx, by, tz - BLIND["depth"])))
    for c in cuts:
        solid = solid.cut(c)
    return solid.removeSplitter()


def evidence():
    lx, wy, tz = PLATE
    holes = []
    def add(kind, x, y, d, **extra):
        holes.append(dict({"type": kind, "diameter": d, "center_x": x, "center_y": y}, **extra))
    add("through_hole", *BORE["center"], BORE["diameter"], depth_z=tz)
    for x, y in bolt_centres():
        add("through_hole", x, y, BOLT["diameter"], depth_z=tz)
    for x, y in CBORE["centers"]:
        add("through_hole", x, y, CBORE["diameter"], depth_z=tz,
            counterbore_diameter=CBORE["cb_diameter"], counterbore_depth=CBORE["cb_depth"])
    for x, y in CSK["centers"]:
        add("through_hole", x, y, CSK["diameter"], depth_z=tz,
            countersink_diameter=CSK["csk_diameter"], countersink_angle=CSK["angle"])
    add("blind_hole", *BLIND["center"], BLIND["diameter"], depth_z=BLIND["depth"])
    holes.sort(key=lambda h: (h["center_y"], h["center_x"]))
    for i, h in enumerate(holes, start=1):
        h["id"] = f"H{i}"
    bolt_ids = [h["id"] for h in holes if abs(h["diameter"] - BOLT["diameter"]) < 1e-9]
    return {
        "metadata": {
            "part_name": "A11_Prototype_Hole_Plate",
            "material_assumption": "Steel S235",
            "general_tolerance": "ISO 2768-m",
            "process_assumption": "3-Axis CNC Milling",
            "description": "Plate with a bore, a bolt circle, counterbored, countersunk and blind holes (Sprint A11).",
        },
        "geometry": {
            "overall": {"length_x": lx, "width_y": wy, "thickness_z": tz},
            "features": {
                "holes": [{"id": h.pop("id"), **h} for h in holes],
                "bolt_circles": [{"id": "BC1", "type": "bolt_circle", "diameter": BOLT["pcd"],
                                  "center_x": BOLT["center"][0], "center_y": BOLT["center"][1],
                                  "count": BOLT["count"], "hole_diameter": BOLT["diameter"],
                                  "hole_ids": bolt_ids}],
            },
        },
    }


def request():
    return {
        "request_id": "REQ-A11-001",
        "part_name": "A11_Prototype_Hole_Plate",
        "intent": ("Create a manufacturing drawing for the hole plate: views, overall dimensions, hole "
                   "callouts including counterbores, countersinks, the blind hole and the bolt circle, "
                   "and hole locations."),
        "drawing_number": "DWG-A11-001",
        "revision": "A",
        "material_assumption": "Steel S235",
        "general_tolerance": "ISO 2768-m",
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
        raise RuntimeError("Generated hole plate is not a valid solid")
    doc = FreeCAD.newDocument("A11_Hole_Plate")
    obj = doc.addObject("Part::Feature", "HolePlate")
    obj.Shape = shape
    doc.recompute()
    Part.export([obj], os.path.join(out, "hole_plate.step"))
    with open(os.path.join(out, "hole_plate_spec.json"), "w", encoding="utf-8") as f:
        json.dump(evidence(), f, indent=2)
    with open(os.path.join(out, "engineering_request_hole_plate.json"), "w", encoding="utf-8") as f:
        json.dump(request(), f, indent=2)
    bb = shape.BoundBox
    print(f"SUCCESS: hole plate {bb.XLength} x {bb.YLength} x {bb.ZLength}, volume {shape.Volume:.3f}")


if __name__ == "__main__":
    main()

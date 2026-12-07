#!/usr/bin/env python
"""
extract_evidence.py — Sprint A11: trusted evidence extracted from the STEP file
===============================================================================

Until A11 every part needed a hand-written evidence file (overall size, holes,
pockets, steps, bosses, slots, edge treatments). This module derives that same
evidence document deterministically from the solid itself, so a part nobody
has described can go through the pipeline.

Scope: prismatic, axis-aligned parts machined from the top (+Z), the class the
renderer supports. Recognised:

  overall size           bounding box (+ origin when not at 0,0,0)
  holes                  Z-axis round voids: through / blind, with optional
                         counterbore or countersink; ids H1.. ordered by (y, x)
  bolt circles           >= 3 identical holes equally spaced on a circle
  bosses                 Z-axis round material above a face
  through slots          two concave half-cylinders joined by straight walls
  pockets                upward floor below the top, enclosed by rising walls
  steps                  boundary-touching upward faces at >= 2 heights
  corner fillets/chamfers on the outer vertical edges

Anything it cannot explain (non-axis-aligned or unrecognised curved faces) is
listed under extraction.unexplained_faces, so an incomplete drawing is never
presented as complete.

Run with the FreeCAD 1.1 interpreter:
    python.exe extract_evidence.py part.step [--request request.json] [--out evidence.json]
"""

import hashlib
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

TOL = 1e-3          # mm: coincidence tolerance for coordinates
ANG_TOL = 1e-4      # radians
PROBE = 0.05        # mm: offset for inside/outside probes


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


def _r(x, nd=4):
    v = round(float(x), nd)
    return 0.0 if v == 0 else v


def _surface_kind(face):
    return type(face.Surface).__name__


def _is_z_axis(axis):
    return abs(abs(axis.z) - 1.0) < 1e-6


class EvidenceExtractor:
    def __init__(self, shape):
        import FreeCAD
        self.V = FreeCAD.Vector
        self.shape = shape
        self.bb = shape.BoundBox
        self.used = set()           # indices of faces explained by a recognised feature
        self.notes = []

    # -------------------------------------------------------------- probes
    def inside(self, x, y, z):
        try:
            return bool(self.shape.isInside(self.V(x, y, z), 1e-7, False))
        except Exception:
            return False

    def _touches_boundary(self, fb):
        bb = self.bb
        return (abs(fb.XMin - bb.XMin) < TOL or abs(fb.XMax - bb.XMax) < TOL
                or abs(fb.YMin - bb.YMin) < TOL or abs(fb.YMax - bb.YMax) < TOL)

    # ------------------------------------------------------- face catalogue
    def catalogue(self):
        """Classify faces: Z-axis cylinders (grouped per axis+radius), Z-axis cones, planes."""
        cyl, cones, planes = {}, [], []
        for i, f in enumerate(self.shape.Faces):
            kind = _surface_kind(f)
            fb = f.BoundBox
            if kind == "Cylinder" and _is_z_axis(f.Surface.Axis):
                c, r = f.Surface.Center, float(f.Surface.Radius)
                u0, u1, v0, v1 = f.ParameterRange
                um, vm = (u0 + u1) / 2.0, (v0 + v1) / 2.0
                p = f.valueAt(um, vm)
                radial = self.V(p.x - c.x, p.y - c.y, 0.0)
                if radial.Length < 1e-9:
                    continue
                radial.normalize()
                # Material just outside the cylinder radius -> a concave (hole-like) surface.
                concave = self.inside(p.x + radial.x * PROBE, p.y + radial.y * PROBE, p.z)
                key = (round(c.x, 3), round(c.y, 3), round(r, 4), concave)
                g = cyl.setdefault(key, {"cx": c.x, "cy": c.y, "r": r, "concave": concave, "span": 0.0,
                                         "zmin": fb.ZMin, "zmax": fb.ZMax, "faces": [], "mids": []})
                g["span"] += abs(u1 - u0)
                g["zmin"], g["zmax"] = min(g["zmin"], fb.ZMin), max(g["zmax"], fb.ZMax)
                g["faces"].append(i)
                g["mids"].append(math.atan2(radial.y, radial.x))
            elif kind == "Cone" and _is_z_axis(f.Surface.Axis):
                ax = f.Surface.Axis
                apex = f.Surface.Apex
                cones.append({"index": i, "cx": apex.x, "cy": apex.y, "zmin": fb.ZMin, "zmax": fb.ZMax,
                              "rmax": max(fb.XLength, fb.YLength) / 2.0, "semi": abs(float(f.Surface.SemiAngle)),
                              "axis_z": ax.z})
            elif kind == "Plane":
                n = f.normalAt(*self._param_mid(f))
                planes.append({"index": i, "n": (n.x, n.y, n.z), "bb": fb, "face": f})
        self.cyl, self.cones, self.planes = list(cyl.values()), cones, planes

    @staticmethod
    def _param_mid(f):
        u0, u1, v0, v1 = f.ParameterRange
        return (u0 + u1) / 2.0, (v0 + v1) / 2.0

    # --------------------------------------------------------------- holes
    def round_features(self):
        """Full Z-axis cylinders -> hole stacks (with cones) and bosses."""
        full = [g for g in self.cyl if g["span"] >= 2 * math.pi * 0.99]
        stacks, bosses = {}, []
        for g in full:
            if g["concave"]:
                stacks.setdefault((round(g["cx"], 3), round(g["cy"], 3)), {"cyl": [], "cones": []})["cyl"].append(g)
            else:
                bosses.append(g)
        for cone in self.cones:
            key = (round(cone["cx"], 3), round(cone["cy"], 3))
            if key in stacks:
                stacks[key]["cones"].append(cone)

        holes = []
        for (cx, cy), st in stacks.items():
            segs = sorted(st["cyl"], key=lambda g: g["zmin"])
            main = min(segs, key=lambda g: g["r"])
            top = max(max(g["zmax"] for g in segs), max((c["zmax"] for c in st["cones"]), default=-1e9))
            bottom = min(g["zmin"] for g in segs)
            through = not self.inside(cx, cy, bottom - PROBE)
            hole = {"type": "through_hole" if through else "blind_hole", "diameter": _r(2 * main["r"]),
                    "center_x": _r(cx), "center_y": _r(cy), "top_z": _r(top),
                    "depth_z": _r(top - main["zmin"])}
            wider = [g for g in segs if g["r"] > main["r"] + TOL]
            supported = True
            if len(wider) == 1 and abs(wider[0]["zmax"] - top) < TOL and not st["cones"]:
                hole["counterbore_diameter"] = _r(2 * wider[0]["r"])
                hole["counterbore_depth"] = _r(top - wider[0]["zmin"])
            elif len(wider) > 1:
                supported = False
            if st["cones"]:
                cone = max(st["cones"], key=lambda c: c["zmax"])
                if len(st["cones"]) == 1 and abs(cone["zmax"] - top) < TOL and not wider:
                    hole["countersink_diameter"] = _r(2 * cone["rmax"], 3)
                    hole["countersink_angle"] = _r(math.degrees(2 * cone["semi"]), 2)
                    self.used.add(cone["index"])
                elif not through and len(st["cones"]) == 1 and abs(cone["zmin"] - bottom) < 1.0 + cone["rmax"]:
                    self.used.add(cone["index"])        # drill point at the bottom of a blind hole
                else:
                    supported = False
            if not supported:
                self.notes.append(f"Hole at ({_r(cx)}, {_r(cy)}): unsupported stack of diameters/cones")
                hole["type"] = "complex_hole"
            for g in segs:
                self.used.update(g["faces"])
            holes.append(hole)

        holes.sort(key=lambda h: (h["center_y"], h["center_x"]))
        for i, h in enumerate(holes, start=1):
            h["id"] = f"H{i}"
        out_bosses = []
        for g in sorted(bosses, key=lambda g: (round(g["cx"], 3), round(g["cy"], 3))):
            self.used.update(g["faces"])
            out_bosses.append({"type": "cylindrical_boss", "diameter": _r(2 * g["r"]),
                               "height_z": _r(g["zmax"] - g["zmin"]), "base_z": _r(g["zmin"]),
                               "center_x": _r(g["cx"]), "center_y": _r(g["cy"])})
        for i, b in enumerate(out_bosses, start=1):
            b["id"] = f"B{i}"
        return [self._ordered_hole(h) for h in holes], [self._ordered(b, ("id",)) for b in out_bosses]

    @staticmethod
    def _ordered(d, first):
        return {**{k: d[k] for k in first if k in d}, **{k: v for k, v in d.items() if k not in first}}

    def _ordered_hole(self, h):
        return self._ordered(h, ("id", "type", "diameter", "center_x", "center_y", "depth_z"))

    @staticmethod
    def bolt_circles(holes):
        """Groups of >= 3 identical holes equally spaced on one circle."""
        groups = {}
        for h in holes:
            sig = (h["type"], h["diameter"], h.get("counterbore_diameter"), h.get("countersink_diameter"))
            groups.setdefault(sig, []).append(h)
        circles = []
        for members in groups.values():
            if len(members) < 3:
                continue
            cx = sum(h["center_x"] for h in members) / len(members)
            cy = sum(h["center_y"] for h in members) / len(members)
            radii = [math.hypot(h["center_x"] - cx, h["center_y"] - cy) for h in members]
            if min(radii) < 1.0 or max(radii) - min(radii) > TOL * 10:
                continue
            angles = sorted(math.atan2(h["center_y"] - cy, h["center_x"] - cx) for h in members)
            step = 2 * math.pi / len(members)
            gaps = [(angles[(i + 1) % len(angles)] - angles[i]) % (2 * math.pi) for i in range(len(angles))]
            if any(abs(g - step) > 1e-3 for g in gaps):
                continue
            circles.append({"type": "bolt_circle", "diameter": _r(2 * sum(radii) / len(radii), 3),
                            "center_x": _r(cx, 3), "center_y": _r(cy, 3), "count": len(members),
                            "hole_diameter": members[0]["diameter"],
                            "hole_ids": [h["id"] for h in sorted(members, key=lambda h: h["id"])]})
        for i, c in enumerate(circles, start=1):
            c["id"] = f"BC{i}"
        return [EvidenceExtractor._ordered(c, ("id",)) for c in circles]

    # --------------------------------------------------------------- slots
    def slots(self):
        """Pairs of concave half-cylinders (equal radius, same Z range) offset along X or Y."""
        halves = [g for g in self.cyl if g["concave"] and abs(g["span"] - math.pi) < 0.05]
        found, taken = [], set()
        for i, a in enumerate(halves):
            for j in range(i + 1, len(halves)):
                b = halves[j]
                if i in taken or j in taken:
                    continue
                if abs(a["r"] - b["r"]) > TOL or abs(a["zmin"] - b["zmin"]) > TOL or abs(a["zmax"] - b["zmax"]) > TOL:
                    continue
                dx, dy = b["cx"] - a["cx"], b["cy"] - a["cy"]
                if abs(dy) < TOL and abs(dx) > TOL:
                    axis = "X"
                elif abs(dx) < TOL and abs(dy) > TOL:
                    axis = "Y"
                else:
                    continue
                taken.update((i, j))
                lo, hi = (a, b) if (dx if axis == "X" else dy) > 0 else (b, a)
                through = not self.inside((a["cx"] + b["cx"]) / 2.0, (a["cy"] + b["cy"]) / 2.0, a["zmin"] - PROBE)
                k = axis.lower()
                slot = {"type": "through_slot" if through else "blind_slot", "axis": axis,
                        "width": _r(2 * a["r"]), "center_distance": _r(math.hypot(dx, dy)),
                        "center_x": _r((a["cx"] + b["cx"]) / 2.0), "center_y": _r((a["cy"] + b["cy"]) / 2.0),
                        f"end_center_{k}": [_r(lo["c" + k]), _r(hi["c" + k])]}
                if not through:
                    slot["depth_z"] = _r(a["zmax"] - a["zmin"])
                    self.notes.append("Blind slot found: its depth is recorded but not dimensioned")
                self.used.update(a["faces"] + b["faces"])
                found.append(slot)
        found.sort(key=lambda s: (s["center_y"], s["center_x"]))
        for i, s in enumerate(found, start=1):
            s["id"] = f"S{i}"
        return [self._ordered(s, ("id",)) for s in found]

    # ------------------------------------------------------ edge treatments
    def corner_treatments(self):
        bb = self.bb
        corners = [(bb.XMin, bb.YMin), (bb.XMax, bb.YMin), (bb.XMin, bb.YMax), (bb.XMax, bb.YMax)]
        out = {}
        fillets = []
        for g in self.cyl:
            if g["concave"] or abs(g["span"] - math.pi / 2) > 0.05:
                continue
            r = g["r"]
            for (x, y) in corners:
                ex = x + (r if abs(x - bb.XMin) < TOL else -r)
                ey = y + (r if abs(y - bb.YMin) < TOL else -r)
                if abs(g["cx"] - ex) < TOL and abs(g["cy"] - ey) < TOL:
                    fillets.append(g)
        if fillets:
            radii = sorted({_r(g["r"]) for g in fillets})
            if len(radii) == 1:
                for g in fillets:
                    self.used.update(g["faces"])
                out["corner_fillets"] = {"type": "fillet", "radius": radii[0], "count": len(fillets),
                                         "edges": f"{len(fillets)} outer vertical edges"}
            else:
                self.notes.append(f"Outer corner fillets of different radii {radii}: not summarised")
        chamfers = []
        for p in self.planes:
            nx, ny, nz = p["n"]
            fb = p["bb"]
            if abs(nz) > 1e-6 or abs(abs(nx) - abs(ny)) > 1e-4:
                continue
            on_x = abs(fb.XMin - bb.XMin) < TOL or abs(fb.XMax - bb.XMax) < TOL
            on_y = abs(fb.YMin - bb.YMin) < TOL or abs(fb.YMax - bb.YMax) < TOL
            if on_x and on_y:
                chamfers.append((p, _r(fb.XLength, 3)))
        if chamfers:
            sizes = sorted({s for _, s in chamfers})
            if len(sizes) == 1:
                for p, _ in chamfers:
                    self.used.add(p["index"])
                out["corner_chamfers"] = {"type": "chamfer", "size": sizes[0], "count": len(chamfers),
                                          "edges": f"{len(chamfers)} outer vertical edges"}
            else:
                self.notes.append(f"Outer corner chamfers of different sizes {sizes}: not summarised")
        return out

    # ------------------------------------------------------ pockets / steps
    def _upward(self, p):
        """Planar face whose material lies below it (an upward-facing floor or top)."""
        fb, f = p["bb"], p["face"]
        if abs(fb.ZLength) > TOL or abs(abs(p["n"][2]) - 1.0) > 1e-6:
            return False
        u, v = self._param_mid(f)
        pt = f.valueAt(u, v)
        if not f.isInside(pt, 1e-6, True):
            # Mid-parameter point can fall in an inner hole: probe the outer wire's first vertex instead.
            vx = f.OuterWire.Vertexes[0].Point
            pt = self.V(vx.x + (0.1 if vx.x < (fb.XMin + fb.XMax) / 2 else -0.1),
                        vx.y + (0.1 if vx.y < (fb.YMin + fb.YMax) / 2 else -0.1), fb.ZMin)
        return self.inside(pt.x, pt.y, fb.ZMin - PROBE) and not self.inside(pt.x, pt.y, fb.ZMin + PROBE)

    def _on_round_axis(self, fb, holes, bosses):
        cx, cy = (fb.XMin + fb.XMax) / 2.0, (fb.YMin + fb.YMax) / 2.0
        for h in holes:
            d = max(h["diameter"], h.get("counterbore_diameter") or 0, h.get("countersink_diameter") or 0)
            if math.hypot(cx - h["center_x"], cy - h["center_y"]) < TOL and max(fb.XLength, fb.YLength) <= d + TOL:
                return True
        for b in bosses:
            if math.hypot(cx - b["center_x"], cy - b["center_y"]) < TOL and max(fb.XLength, fb.YLength) <= b["diameter"] + TOL:
                return True
        return False

    def pockets_and_steps(self, holes, bosses):
        bb = self.bb
        ups = [p for p in self.planes if self._upward(p)]
        pockets, boundary = [], []
        for p in ups:
            fb = p["bb"]
            z = fb.ZMin
            if self._touches_boundary(fb):
                boundary.append(p)
                continue
            if z <= bb.ZMin + TOL or z >= bb.ZMax - TOL or self._on_round_axis(fb, holes, bosses):
                continue
            # A pocket floor has walls rising around it: material just outside its footprint, above it.
            mx, my = (fb.XMin + fb.XMax) / 2.0, (fb.YMin + fb.YMax) / 2.0
            probes = [(fb.XMin - PROBE, my), (fb.XMax + PROBE, my), (mx, fb.YMin - PROBE), (mx, fb.YMax + PROBE)]
            if not all(self.inside(x, y, z + PROBE) for x, y in probes):
                continue
            walls = [g for g in self.cyl if g["concave"] and abs(g["zmin"] - z) < TOL
                     and fb.XMin - TOL <= g["cx"] <= fb.XMax + TOL and fb.YMin - TOL <= g["cy"] <= fb.YMax + TOL
                     and g["span"] < 2 * math.pi * 0.99]
            rim = max([g["zmax"] for g in walls] + [q["bb"].ZMax for q in self.planes
                       if abs(q["n"][2]) < 1e-6 and abs(q["bb"].ZMin - z) < TOL
                       and fb.XMin - TOL <= q["bb"].XMin and q["bb"].XMax <= fb.XMax + TOL
                       and fb.YMin - TOL <= q["bb"].YMin and q["bb"].YMax <= fb.YMax + TOL] + [z])
            pocket = {"type": "blind_pocket", "length_x": _r(fb.XLength), "width_y": _r(fb.YLength),
                      "depth_z": _r(rim - z), "center_x": _r(mx), "center_y": _r(my)}
            radii = sorted({_r(g["r"]) for g in walls})
            if len(radii) == 1:
                pocket["corner_radius"] = radii[0]
            for g in walls:
                self.used.update(g["faces"])
            self.used.add(p["index"])
            pockets.append(pocket)

        steps = []
        heights = sorted({_r(p["bb"].ZMin) for p in boundary})
        if len(heights) >= 2:
            for k, p in enumerate(sorted(boundary, key=lambda p: (p["bb"].ZMin, p["bb"].XMin, p["bb"].YMin)), start=1):
                fb = p["bb"]
                steps.append({"step_id": f"STEP-{k}",
                              "type": "upper_step" if abs(fb.ZMin - bb.ZMax) < TOL else "lower_step",
                              "length_x": _r(fb.XLength), "width_y": _r(fb.YLength), "height_z": _r(fb.ZMin)})
        pockets.sort(key=lambda q: (q["center_y"], q["center_x"]))
        return pockets, steps

    # -------------------------------------------------------- unexplained
    def unexplained(self):
        out = []
        for i, f in enumerate(self.shape.Faces):
            if i in self.used:
                continue
            kind = _surface_kind(f)
            if kind == "Plane":
                n = f.normalAt(*self._param_mid(f))
                axis_aligned = sum(abs(c) > 1e-6 for c in (n.x, n.y, n.z)) == 1
                if axis_aligned:
                    continue
            elif kind == "Cylinder" and _is_z_axis(f.Surface.Axis):
                # Pocket/slot wall corners and partial rounds that belong to recognised walls.
                if any(i in g["faces"] for g in self.cyl if g["concave"] and g["span"] < 2 * math.pi * 0.99):
                    continue
            fb = f.BoundBox
            out.append({"face": f"Face{i + 1}", "surface": kind,
                        "bbox": [_r(fb.XMin, 3), _r(fb.YMin, 3), _r(fb.ZMin, 3), _r(fb.XMax, 3), _r(fb.YMax, 3), _r(fb.ZMax, 3)]})
        return out

    # --------------------------------------------------------------- main
    def extract(self):
        bb = self.bb
        self.catalogue()
        holes, bosses = self.round_features()
        features = {}
        features.update(self.corner_treatments())
        pockets, steps = self.pockets_and_steps(holes, bosses)
        for k, pocket in enumerate(pockets, start=1):
            features[f"pocket_{k}"] = pocket
        if steps:
            features["steps"] = steps
        if bosses:
            features["bosses"] = bosses
        slots = self.slots()
        if slots:
            features["slots"] = slots
        if holes:
            features["holes"] = holes
        circles = self.bolt_circles(holes)
        if circles:
            features["bolt_circles"] = circles
        overall = {"length_x": _r(bb.XLength), "width_y": _r(bb.YLength), "thickness_z": _r(bb.ZLength)}
        if abs(bb.XMin) > TOL or abs(bb.YMin) > TOL:
            overall.update(origin_x=_r(bb.XMin), origin_y=_r(bb.YMin))
        unexplained = self.unexplained()
        return {"overall": overall, "features": features}, unexplained


def extract_evidence(step_path, request=None):
    """Read a STEP file and return an evidence document (same schema as the hand-written files)."""
    import Part
    shape = Part.read(step_path)
    solids = shape.Solids
    if len(solids) != 1:
        raise ValueError(f"Expected exactly one solid in {step_path}, found {len(solids)}")
    extractor = EvidenceExtractor(solids[0])
    geometry, unexplained = extractor.extract()
    request = request or {}
    with open(step_path, "rb") as f:
        sha = hashlib.sha256(f.read()).hexdigest()
    metadata = {"part_name": request.get("part_name") or os.path.splitext(os.path.basename(step_path))[0]}
    for key in ("material_assumption", "process_assumption"):
        if request.get(key):
            metadata[key] = request[key]
    metadata["description"] = f"Evidence extracted automatically from {os.path.basename(step_path)} (Sprint A11)."
    return {
        "metadata": metadata,
        "geometry": geometry,
        "extraction": {
            "method": "automatic_brep_analysis",
            "source_step_sha256": sha,
            "volume_mm3": _r(solids[0].Volume, 3),
            "complete": not unexplained and not extractor.notes,
            "unexplained_faces": unexplained,
            "notes": extractor.notes,
        },
    }


def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("step")
    ap.add_argument("--request", default=None)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()
    if not setup_freecad():
        print(json.dumps({"status": "ERROR", "reason": "FreeCAD could not be imported"}))
        sys.exit(1)
    request = None
    if args.request:
        with open(args.request, "r", encoding="utf-8") as f:
            request = json.load(f)
    evidence = extract_evidence(args.step, request)
    text = json.dumps(evidence, indent=2)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text)
    print(json.dumps({"status": "SUCCESS", "evidence": evidence}))


if __name__ == "__main__":
    main()

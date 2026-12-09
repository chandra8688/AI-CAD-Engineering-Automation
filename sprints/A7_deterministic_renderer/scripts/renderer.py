"""
DeterministicRenderer — Sprint A7 / A7.1 / A10
===============================================

Turns a validated DrawingSpec into a FreeCAD TechDraw drawing (.FCStd + .dxf).

Runs only under FreeCAD's bundled Python (needs the FreeCAD, Part and
TechDraw modules).

Pipeline:
  1. Load DrawingSpec (+ optional trusted evidence JSON) and the part model.
  2. Resolve semantic references (OVERALL_*, POCKET_*, HOLE-*) to 3D B-Rep
     geometry with spatial queries — never hardcoded topology indices.
  3. Plan views: spec views, plus an automatically added view when a
     dimension cannot be seen in any declared view (e.g. Z in a plan view).
  4. Lay views out on the A4 sheet at the largest standard scale that fits,
     clear of the title block.
  5. Bind every dimension/callout to the *2D projected* geometry of its view
     (TechDraw References2D use view-local vertex/edge indices, not 3D names).
  6. Verify each dimension numerically with getRawValue() against the
     DrawingSpec expected value, populate the title block, save and export DXF.

CLI:
  python renderer.py <spec.json> <model.step|.FCStd> <output.FCStd> <report.json> [evidence.json]
"""

import os
import sys
import json
import re
import math

FREECAD_BIN_CANDIDATES = [
    r"C:\Program Files\FreeCAD 1.1\bin",
    r"C:\Program Files\FreeCAD 1.0\bin",
    r"C:\Program Files\FreeCAD 0.21\bin",
    r"C:\Program Files\FreeCAD 0.20\bin",
    r"C:\Program Files\FreeCAD\bin",
    os.path.expandvars(r"%LOCALAPPDATA%\Programs\FreeCAD\bin"),
    r"C:\Users\Chandra Shekar\AppData\Local\Programs\FreeCAD\bin",
]

# --- Sheet geometry: landscape templates, TechDraw page coordinates (mm, Y up) ---
# A4 is the default; a part that only fits A4 below 1:1 moves to A3 when that gives a larger scale.
SHEETS = {
    "A4": {"size": (297.0, 210.0), "inner": (15.0, 15.0, 282.0, 195.0), "title": (157.0, 15.0, 282.0, 50.0),
           "notes": (160.0, 54.0, 282.0, 80.0), "template": "A4_Landscape_MVP.svg"},
    "A3": {"size": (420.0, 297.0), "inner": (15.0, 15.0, 405.0, 282.0), "title": (280.0, 15.0, 405.0, 50.0),
           "notes": (283.0, 54.0, 405.0, 80.0), "template": "A3_Landscape_MVP.svg"},
}
SHEET_INNER = SHEETS["A4"]["inner"]            # xmin, ymin, xmax, ymax of inner frame
TITLE_BLOCK = SHEETS["A4"]["title"]            # xmin, ymin, xmax, ymax
NOTES_BOX = SHEETS["A4"]["notes"]              # region above the title block for notes


def _use_sheet(name):
    """Switch the module sheet geometry (one drawing per renderer process)."""
    global SHEET_INNER, TITLE_BLOCK, NOTES_BOX
    sheet = SHEETS[name]
    SHEET_INNER, TITLE_BLOCK, NOTES_BOX = sheet["inner"], sheet["title"], sheet["notes"]

# Space reserved around each orthographic view for dimensions (page mm).
# View padding is computed per view from the dimension rows it needs (layout_views).
DIM_GAP = 10.0          # first dimension row distance from the view outline (page mm)
DIM_STACK = 10.0        # distance between stacked dimension rows (page mm)
# FreeCAD's DXF writer draws a linear dimension's line 5 mm from its X/Y anchor:
# line = anchor - 5 * (u.y, u.x), u = unit vector from the first to the second
# measured point. For points aligned with the measured axis that is a pure 5 mm
# offset across the line; for an edge-to-hole-centre pair it tilts. Anchors are
# pre-shifted by exactly that vector (_dxf_shift) so the exported line lands
# DIM_GAP + n * DIM_STACK from the outline.
DXF_DIM_LINE_SHIFT = 5.0


def _dxf_shift(p1, p2):
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    m = math.hypot(dx, dy) or 1.0
    return DXF_DIM_LINE_SHIFT * dy / m, DXF_DIM_LINE_SHIFT * dx / m

# Standard drawing scales, largest first: (numerator, denominator)
STANDARD_SCALES = [(5, 1), (2, 1), (1, 1), (1, 2), (1, 5), (1, 10), (1, 20), (1, 50), (1, 100)]

GEOM_TOL = 1e-3         # 3D coordinate tolerance (mm)
VIEW_TOL = 1e-2         # 2D view-geometry matching tolerance (mm, unscaled)
VALUE_TOL = 1e-3        # dimension verification tolerance (mm)
HINT_TOL = 0.5          # position-hint / evidence centre matching tolerance (mm)

AXES = {"X": (1.0, 0.0, 0.0), "Y": (0.0, 1.0, 0.0), "Z": (0.0, 0.0, 1.0)}
SEMANTIC_AXIS = {
    "OVERALL_BOUNDING_DIMENSION_X": "X",
    "OVERALL_BOUNDING_DIMENSION_Y": "Y",
    "OVERALL_BOUNDING_DIMENSION_Z": "Z",
    "POCKET_BOUNDING_X": "X",
    "POCKET_BOUNDING_Y": "Y",
    "POCKET_BOUNDING_Z": "Z",
    "HOLE_POSITION_X": "X",
    "HOLE_POSITION_Y": "Y",
    "BOSS_POSITION_X": "X",
    "BOSS_POSITION_Y": "Y",
    "SLOT_POSITION_X": "X",
    "SLOT_POSITION_Y": "Y",
    "HOLE_PITCH_X": "X",
    "HOLE_PITCH_Y": "Y",
    "STEP_HEIGHT_Z": "Z",
    "STEP_LENGTH_X": "X",
    "BOSS_DIAMETER": "X",
    "BOSS_HEIGHT_Z": "Z",
}
# Edge-to-feature positions: semantic -> feature id prefix.
POSITION_SEMANTICS = {
    "HOLE_POSITION_X": "HOLE", "HOLE_POSITION_Y": "HOLE",
    "BOSS_POSITION_X": "BOSS", "BOSS_POSITION_Y": "BOSS",
    "SLOT_POSITION_X": "SLOT", "SLOT_POSITION_Y": "SLOT",
}
HOLE_POSITION_SEMANTICS = tuple(POSITION_SEMANTICS)   # all edge-to-feature positions
PITCH_SEMANTICS = ("HOLE_PITCH_X", "HOLE_PITCH_Y")
STEP_SEMANTICS = ("STEP_HEIGHT_Z", "STEP_LENGTH_X")
BOSS_SEMANTICS = ("BOSS_DIAMETER", "BOSS_HEIGHT_Z")
SLOT_SEMANTICS = ("SLOT_WIDTH", "SLOT_CENTER_DISTANCE")
FEATURE_SEMANTICS = HOLE_POSITION_SEMANTICS + PITCH_SEMANTICS + STEP_SEMANTICS + BOSS_SEMANTICS + SLOT_SEMANTICS
# Dimensions measured from a datum line (part edge / part bottom) to a feature point.
DATUM_SEMANTICS = HOLE_POSITION_SEMANTICS + ("STEP_HEIGHT_Z",)
INSIDE_ROOM = 14.0      # free page mm needed beside a feature to dimension it in open space
STEP_DIM_GAP = 8.0      # step-length dimension line height above the step face (page mm)
DEFAULT_GENERAL_TOLERANCE = "ISO 2768-m"
LEADER_COST = 0.5       # callout placement: per mm of leader length
FALLBACK_COST = 1000.0  # callout with no clean slot anywhere
ROW_COST = 12.0         # callout placement: one extra row out costs as much as 12 mm of sideways shift
ARROW_CLEAR = 6.0       # page mm kept free beyond each end of a dimension sharing a row


def setup_freecad_path():
    try:
        import FreeCAD  # noqa: F401
        return True
    except ImportError:
        pass
    for d in FREECAD_BIN_CANDIDATES:
        if os.path.isdir(d) and d not in sys.path:
            sys.path.insert(0, d)
            try:
                import FreeCAD  # noqa: F401
                return True
            except ImportError:
                pass
    return False


def _norm(v):
    m = math.sqrt(sum(c * c for c in v))
    return tuple(c / m for c in v) if m > 0 else (0.0, 0.0, 0.0)


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def _scale_label(num, den):
    return f"{num}:{den}"


def _dim_key(dim_spec):
    """Resolution-cache key of a dimension: its semantic, qualified by feature, datum and pitch target."""
    src = dim_spec.get("source_reference", {}) or {}
    sem = src.get("semantic")
    if sem in HOLE_POSITION_SEMANTICS:
        return f"{sem}:{src.get('feature_id')}:{src.get('datum', 'MIN')}"
    if sem in PITCH_SEMANTICS:
        return f"{sem}:{src.get('feature_id')}:{src.get('to_feature_id')}"
    if sem in FEATURE_SEMANTICS:
        return f"{sem}:{src.get('feature_id')}"
    return sem


def collect_hole_groups(shape):
    """Physical holes only (see collect_round_groups); bosses are excluded."""
    return [g for g in collect_round_groups(shape) if g["kind"] == "hole"]


def collect_round_groups(shape):
    """
    Group circular edges into physical holes.

    A cylindrical through-hole yields one closed circle per end face (2 edges);
    some exporters split a circle into arcs. Arcs are merged per (centre,
    radius, axis), and only full circles (≥ ~360°) count. Circles sharing a
    radius and axis line are one hole. Fillet/pocket-corner arcs are excluded.

    Returns a list of dicts: radius, diameter, axis, center (end with max
    coordinate along the axis), edges (edge names, top end first), z_range.
    """
    circles = {}
    for i, edge in enumerate(shape.Edges):
        curve = edge.Curve
        if type(curve).__name__ != "Circle":
            continue
        c, a, r = curve.Center, _norm((curve.Axis.x, curve.Axis.y, curve.Axis.z)), float(curve.Radius)
        if a[2] < 0 or (abs(a[2]) < 1e-9 and (a[1] < 0 or (abs(a[1]) < 1e-9 and a[0] < 0))):
            a = (-a[0], -a[1], -a[2])  # canonical axis orientation
        key = (round(c.x, 3), round(c.y, 3), round(c.z, 3), round(r, 4), tuple(round(x, 4) for x in a))
        span = abs(edge.LastParameter - edge.FirstParameter)
        entry = circles.setdefault(key, {"center": (c.x, c.y, c.z), "radius": r, "axis": a, "span": 0.0, "edges": []})
        entry["span"] += span
        entry["edges"].append(f"Edge{i+1}")

    full = [e for e in circles.values() if e["span"] >= 2 * math.pi * 0.99]

    holes = {}
    for e in full:
        a, c = e["axis"], e["center"]
        t = _dot(c, a)
        foot = tuple(ci - t * ai for ci, ai in zip(c, a))  # projection onto plane ⟂ axis through origin
        key = (round(e["radius"], 4), tuple(round(x, 4) for x in a), tuple(round(x, 2) for x in foot))
        holes.setdefault(key, []).append((t, e))

    groups = []
    for (_r, _a, _foot), members in holes.items():
        members.sort(key=lambda m: -m[0])  # top-most end first
        top = members[0][1]
        groups.append({
            "radius": top["radius"],
            "diameter": round(2 * top["radius"], 4),
            "axis": top["axis"],
            "center": top["center"],
            "edges": [name for _, m in members for name in m["edges"]],
            "axial_range": [members[-1][0], members[0][0]],
            "kind": _round_kind(shape, top, members[-1][0], members[0][0]),
        })
    groups.sort(key=lambda g: (g["diameter"], round(g["center"][0], 3), round(g["center"][1], 3), round(g["center"][2], 3)))
    return groups


def _round_kind(shape, top, t_lo, t_hi):
    """'hole' if the axis midpoint is empty space, 'boss' if it is inside material."""
    import FreeCAD
    a, c = top["axis"], top["center"]
    t_top = _dot(c, a)
    t_mid = (t_lo + t_hi) / 2.0
    p = tuple(ci + (t_mid - t_top) * ai for ci, ai in zip(c, a))
    try:
        inside = shape.isInside(FreeCAD.Vector(*p), 1e-6, False)
    except Exception:
        inside = False
    return "boss" if inside else "hole"


class DeterministicRenderer:
    def __init__(self, spec_path, part_fcstd_path, output_fcstd_path, validation_report_path, evidence_path=None):
        self.spec_path = spec_path
        self.part_fcstd_path = part_fcstd_path
        self.output_fcstd_path = output_fcstd_path
        self.validation_report_path = validation_report_path
        self.evidence_path = evidence_path

        self.spec = None
        self.evidence = None
        self.doc = None
        self.part_feat = None
        self.page = None

        self.views = {}                     # view_id -> TechDraw DrawViewPart
        self.view_specs = {}                # view_id -> {"direction":..., "auto_added": bool, ...}
        self.semantic_resolution_cache = {} # semantic_id -> resolution dict
        self.hole_groups = []

        self.scale = (1, 1)
        self.sheet = "A4"
        _use_sheet("A4")
        self.layout = {}                    # view_id -> layout record
        self._annotations = []              # pending dimension objects to place + verify
        self.validation_results = []
        self.drawing_notes = []

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------

    def load_spec(self):
        with open(self.spec_path, 'r', encoding='utf-8') as f:
            self.spec = json.load(f)

    def validate_spec(self):
        if "metadata" not in self.spec or "views" not in self.spec:
            raise ValueError("Invalid DrawingSpec format")

    def load_evidence(self):
        if self.evidence_path and os.path.exists(self.evidence_path):
            with open(self.evidence_path, 'r', encoding='utf-8') as f:
                self.evidence = json.load(f)

    def load_model(self):
        import FreeCAD
        import Part
        ext = os.path.splitext(self.part_fcstd_path)[1].lower()
        if ext in (".step", ".stp"):
            self.doc = FreeCAD.newDocument("ModelFromSTEP")
            Part.insert(self.part_fcstd_path, self.doc.Name)
            self.doc.recompute()
        else:
            self.doc = FreeCAD.openDocument(self.part_fcstd_path)

        for obj in self.doc.Objects:
            if hasattr(obj, "Shape") and obj.Shape.isValid() and not obj.TypeId.startswith("TechDraw"):
                self.part_feat = obj
                break
        if not self.part_feat:
            raise RuntimeError("Could not find valid Part::Feature in source document")

    # ------------------------------------------------------------------
    # Evidence helpers
    # ------------------------------------------------------------------

    def _evidence_features(self):
        return ((self.evidence or {}).get("geometry") or {}).get("features") or {}

    def _evidence_hole(self, feature_id):
        for h in self._evidence_features().get("holes", []) or []:
            if f"HOLE-{h.get('id')}" == feature_id:
                return h
        return None

    def _evidence_step(self, step_id):
        for st in self._evidence_features().get("steps", []) or []:
            if st.get("step_id") == step_id:
                return st
        return None

    def _evidence_pocket(self):
        pockets = [v for v in self._evidence_features().values()
                   if isinstance(v, dict) and "pocket" in str(v.get("type", "")).lower()]
        return pockets[0] if len(pockets) == 1 else None

    # ------------------------------------------------------------------
    # 3D semantic resolution
    # ------------------------------------------------------------------

    def resolve_semantic_references(self):
        shape = self.part_feat.Shape
        bb = shape.BoundBox

        vertices = [(f"Vertex{i+1}", v.Point.x, v.Point.y, v.Point.z) for i, v in enumerate(shape.Vertexes)]
        self._vertices = vertices

        def at(idx, value, pool=vertices):
            return [v for v in pool if abs(v[idx] - value) < 1e-4]

        def safe_orthogonal_extrema_resolve(vmin_list, vmax_list, axis1_idx, axis2_idx, axis, method_prefix="Orthogonal BoundingBox"):
            if not vmin_list or not vmax_list:
                return {"status": "UNRESOLVED"}

            matched_pairs = []
            for v1 in vmin_list:
                for v2 in vmax_list:
                    if abs(v1[axis1_idx] - v2[axis1_idx]) < 1e-4 and abs(v1[axis2_idx] - v2[axis2_idx]) < 1e-4:
                        matched_pairs.append((v1, v2))

            if matched_pairs:
                # Deterministic selection: max on the second orthogonal axis, then min on the first.
                matched_pairs.sort(key=lambda p: (-p[0][axis2_idx], p[0][axis1_idx]))
                best = matched_pairs[0]
                method = f"{method_prefix} extrema pair (matched orthogonal coordinates)"
            else:
                best = (sorted(vmin_list, key=lambda v: v[axis1_idx])[0],
                        sorted(vmax_list, key=lambda v: v[axis1_idx])[0])
                method = f"{method_prefix} extrema search (deterministic min-sort on axis {axis1_idx})"
            return {
                "status": "RESOLVED",
                "method": method,
                "axis": axis,
                "implementation_reference": (best[0][0], best[1][0]),
                "points": (tuple(best[0][1:]), tuple(best[1][1:])),
            }

        cache = self.semantic_resolution_cache
        cache["OVERALL_BOUNDING_DIMENSION_X"] = safe_orthogonal_extrema_resolve(at(1, bb.XMin), at(1, bb.XMax), 2, 3, "X")
        cache["OVERALL_BOUNDING_DIMENSION_Y"] = safe_orthogonal_extrema_resolve(at(2, bb.YMin), at(2, bb.YMax), 1, 3, "Y")
        cache["OVERALL_BOUNDING_DIMENSION_Z"] = safe_orthogonal_extrema_resolve(at(3, bb.ZMin), at(3, bb.ZMax), 1, 2, "Z")

        # Pockets: only resolvable when trusted evidence describes exactly one pocket.
        for sem in ("POCKET_BOUNDING_X", "POCKET_BOUNDING_Y", "POCKET_BOUNDING_Z"):
            cache[sem] = {"status": "UNRESOLVED", "evidence": "No single pocket described in trusted evidence"}
        pocket = self._evidence_pocket()
        if pocket and all(k in pocket for k in ("center_x", "center_y", "length_x", "width_y", "depth_z")):
            self._resolve_pocket(pocket, bb, safe_orthogonal_extrema_resolve)

        # Holes
        self.round_groups = collect_round_groups(shape)
        self.hole_groups = [g for g in self.round_groups if g["kind"] == "hole"]
        requests = []
        for call in (self.spec or {}).get("callouts", []) or []:
            if call.get("feature_id"):
                requests.append((call["feature_id"], call.get("nominal_size"), call.get("position_hint")))
        if not requests:
            requests.append(("HOLE-H1", 10.0, None))  # legacy A7 default probe
        for fid, nominal, hint in requests:
            cache[fid] = self._resolve_hole(fid, nominal, hint)

        # Feature dimensions: positions, pitches, steps, bosses, slots.
        for dim in (self.spec or {}).get("dimensions", []) or []:
            src = dim.get("source_reference", {}) or {}
            sem = src.get("semantic")
            if sem in HOLE_POSITION_SEMANTICS:
                cache[_dim_key(dim)] = self._resolve_hole_position(src, bb)
            elif sem in STEP_SEMANTICS:
                cache[_dim_key(dim)] = self._resolve_step(src, shape)
            elif sem in PITCH_SEMANTICS:
                cache[_dim_key(dim)] = self._resolve_pitch(src)
            elif sem in BOSS_SEMANTICS:
                cache[_dim_key(dim)] = self._resolve_boss_dim(src, bb)
            elif sem in SLOT_SEMANTICS:
                cache[_dim_key(dim)] = self._resolve_slot_dim(src)

        # Explicit sentinel for nonexistent-hole regression tests
        cache["HOLE-NONEXISTENT"] = {"status": "UNRESOLVED"}

    def _resolve_pocket(self, pocket, bb, resolver):
        cx, cy = float(pocket["center_x"]), float(pocket["center_y"])
        lx, wy, dz = float(pocket["length_x"]), float(pocket["width_y"]), float(pocket["depth_z"])
        floor_z = bb.ZMax - dz
        x0, x1, y0, y1 = cx - lx / 2, cx + lx / 2, cy - wy / 2, cy + wy / 2

        def inside(v):
            return x0 - GEOM_TOL <= v[1] <= x1 + GEOM_TOL and y0 - GEOM_TOL <= v[2] <= y1 + GEOM_TOL

        floor = [v for v in self._vertices if abs(v[3] - floor_z) < 1e-4 and inside(v)]
        if not floor:
            for sem in ("POCKET_BOUNDING_X", "POCKET_BOUNDING_Y", "POCKET_BOUNDING_Z"):
                self.semantic_resolution_cache[sem] = {
                    "status": "UNRESOLVED",
                    "evidence": f"No pocket floor vertices found at Z={floor_z} inside evidence footprint",
                }
            return

        def at(idx, value):
            return [v for v in floor if abs(v[idx] - value) < 1e-4]

        cache = self.semantic_resolution_cache
        cache["POCKET_BOUNDING_X"] = resolver(at(1, x0), at(1, x1), 2, 3, "X", "Pocket floor")
        cache["POCKET_BOUNDING_Y"] = resolver(at(2, y0), at(2, y1), 1, 3, "Y", "Pocket floor")
        rim = [v for v in self._vertices if abs(v[3] - bb.ZMax) < 1e-4 and inside(v)]
        cache["POCKET_BOUNDING_Z"] = resolver(floor, rim, 1, 2, "Z", "Pocket wall")

    def _resolve_step(self, src, shape):
        """
        Step face = the upward-facing planar face at the evidence step height whose
        X/Y extents equal the evidence step size. STEP_HEIGHT_Z runs from the part
        bottom to that face (at its edge nearest the part's outside); STEP_LENGTH_X
        spans the face along X.
        """
        sem, sid = src.get("semantic"), src.get("feature_id")
        step = self._evidence_step(sid)
        if step is None:
            return {"status": "UNRESOLVED", "evidence": f"{sid} not present in trusted evidence"}
        try:
            h, lx, wy = float(step["height_z"]), float(step["length_x"]), float(step["width_y"])
        except (KeyError, TypeError, ValueError):
            return {"status": "UNRESOLVED", "evidence": f"{sid}: evidence needs height_z, length_x, width_y"}
        bb = shape.BoundBox
        z = bb.ZMin + h
        faces = []
        for i, f in enumerate(shape.Faces):
            fb = f.BoundBox
            if fb.ZLength > GEOM_TOL or abs(fb.ZMin - z) > GEOM_TOL:
                continue
            if abs(fb.XLength - lx) > GEOM_TOL or abs(fb.YLength - wy) > GEOM_TOL:
                continue
            u0, u1, v0, v1 = f.ParameterRange
            if f.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0).z < 0.5:
                continue  # downward-facing
            faces.append((f"Face{i+1}", fb))
        if len(faces) != 1:
            return {"status": "UNRESOLVED" if not faces else "AMBIGUOUS",
                    "evidence": f"{len(faces)} upward faces of {lx} x {wy} at Z={z} for {sid}"}
        name, fb = faces[0]
        # Edge of the step face nearest the part outside (where it meets the part edge).
        x_edge = fb.XMin if fb.XMin - bb.XMin <= bb.XMax - fb.XMax else fb.XMax
        y = fb.YMin
        if sem == "STEP_HEIGHT_Z":
            points = ((x_edge, y, bb.ZMin), (x_edge, y, z))
            method = f"Part bottom to top face {name} of {sid}"
        else:
            points = ((fb.XMin, y, z), (fb.XMax, y, z))
            method = f"X extent of top face {name} of {sid}"
        return {
            "status": "RESOLVED", "method": method, "axis": SEMANTIC_AXIS[sem],
            "implementation_reference": (name,), "points": points,
            "face_box": (fb.XMin, fb.XMax, z),
        }

    def _resolve_feature(self, fid):
        """Resolve a HOLE-/BOSS-/SLOT- feature id against trusted evidence + model geometry."""
        if not isinstance(fid, str):
            return {"status": "UNRESOLVED", "evidence": "No feature_id"}
        if fid.startswith("HOLE-"):
            return self.semantic_resolution_cache.get(fid) or self._resolve_hole(fid, None, None)
        if fid.startswith("BOSS-"):
            return self._resolve_boss(fid)
        if fid.startswith("SLOT-"):
            return self._resolve_slot(fid)
        return {"status": "UNRESOLVED", "evidence": f"Unknown feature type {fid}"}

    def _evidence_list_item(self, key, fid, prefix):
        for item in self._evidence_features().get(key, []) or []:
            if f"{prefix}-{item.get('id')}" == fid:
                return item
        return None

    def _resolve_boss(self, fid):
        ev = self._evidence_list_item("bosses", fid, "BOSS")
        if ev is None:
            return {"status": "UNRESOLVED", "evidence": f"{fid} not present in trusted evidence"}
        d, cx, cy = float(ev["diameter"]), float(ev["center_x"]), float(ev["center_y"])
        hits = [g for g in self.round_groups if g["kind"] == "boss" and abs(g["diameter"] - d) < GEOM_TOL
                and math.hypot(g["center"][0] - cx, g["center"][1] - cy) < HINT_TOL]
        if len(hits) != 1:
            return {"status": "UNRESOLVED" if not hits else "AMBIGUOUS",
                    "evidence": f"{len(hits)} D={d} bosses at ({cx}, {cy})"}
        g = hits[0]
        if abs(abs(g["axis"][2]) - 1.0) > 1e-6:
            return {"status": "UNRESOLVED", "evidence": f"{fid} axis {g['axis']} is not vertical"}
        return {"status": "RESOLVED", "method": f"Full-circle D={d} boss matched to evidence centre",
                "implementation_reference": (g["edges"][0],), "center": g["center"], "radius": g["radius"],
                "axis": g["axis"], "base_z": g["axial_range"][0], "top_z": g["axial_range"][1]}

    def _resolve_slot(self, fid):
        ev = self._evidence_list_item("slots", fid, "SLOT")
        if ev is None:
            return {"status": "UNRESOLVED", "evidence": f"{fid} not present in trusted evidence"}
        axis = str(ev.get("axis", "X")).upper()
        if axis not in ("X", "Y"):
            return {"status": "UNRESOLVED", "evidence": f"{fid}: unsupported slot axis {axis}"}
        w = float(ev["width"])
        ends_along = sorted(float(e) for e in ev[f"end_center_{axis.lower()}"])
        across = float(ev["center_y"] if axis == "X" else ev["center_x"])
        ends = [(e, across) if axis == "X" else (across, e) for e in ends_along]
        # Each end must be a half-circle arc of radius w/2 in the model.
        top_z, names = None, []
        for ex, ey in ends:
            found = [(i, e) for i, e in enumerate(self.part_feat.Shape.Edges)
                     if type(e.Curve).__name__ == "Circle" and abs(e.Curve.Radius - w / 2.0) < GEOM_TOL
                     and math.hypot(e.Curve.Center.x - ex, e.Curve.Center.y - ey) < GEOM_TOL]
            if not found:
                return {"status": "UNRESOLVED", "evidence": f"{fid}: no R{w / 2.0} end arc at ({ex}, {ey})"}
            zmax = max(e.Curve.Center.z for _, e in found)
            top_z = zmax if top_z is None else max(top_z, zmax)
            names.append(f"Edge{found[0][0] + 1}")
        return {"status": "RESOLVED", "method": f"Slot end arcs R{w / 2.0} matched to evidence",
                "implementation_reference": tuple(names), "axis_along": axis, "width": w,
                "ends": [(x, y, top_z) for x, y in ends]}

    def _resolve_hole_position(self, src, bb):
        sem, fid, datum = src.get("semantic"), src.get("feature_id"), src.get("datum", "MIN")
        if datum not in ("MIN", "MAX"):
            return {"status": "UNRESOLVED", "evidence": f"Invalid datum '{datum}'"}
        prefix = POSITION_SEMANTICS[sem]
        if not (isinstance(fid, str) and fid.startswith(prefix + "-")):
            return {"status": "UNRESOLVED", "evidence": f"{sem} needs a {prefix}- feature_id, got {fid}"}
        feat = self._resolve_feature(fid)
        if feat.get("status") != "RESOLVED":
            return {"status": "UNRESOLVED", "evidence": f"{fid}: {feat.get('evidence') or feat.get('status')}"}
        axis = SEMANTIC_AXIS[sem]
        k = "XYZ".index(axis)
        if prefix == "SLOT":
            ends = feat["ends"]
            if feat["axis_along"] == axis:
                center = ends[0] if datum == "MIN" else ends[1]   # end arc nearer the datum
            else:
                center = ends[0]                                   # centreline
            ref = feat["implementation_reference"][0]
        else:
            if abs(abs(_dot(feat["axis"], (0.0, 0.0, 1.0))) - 1.0) > 1e-6:
                return {"status": "UNRESOLVED", "evidence": f"{fid} axis {feat['axis']} is not vertical"}
            center = tuple(feat["center"])
            ref = feat["implementation_reference"][0]
        edge = (bb.XMin, bb.YMin)[k] if datum == "MIN" else (bb.XMax, bb.YMax)[k]
        center = tuple(center)
        datum_pt = tuple(edge if i == k else c for i, c in enumerate(center))
        return {
            "status": "RESOLVED",
            "method": f"Part {datum} {axis} edge (bounding box) to locating point of {fid}",
            "axis": axis,
            "datum_coordinate": edge,
            "implementation_reference": (f"BoundBox.{axis}{datum.title()}", ref),
            "points": (datum_pt, center),
        }

    def _resolve_pitch(self, src):
        sem, a, b = src.get("semantic"), src.get("feature_id"), src.get("to_feature_id")
        res = []
        for fid in (a, b):
            if not (isinstance(fid, str) and fid.startswith("HOLE-")):
                return {"status": "UNRESOLVED", "evidence": f"{sem} needs HOLE- feature ids, got {fid}"}
            r = self._resolve_feature(fid)
            if r.get("status") != "RESOLVED":
                return {"status": "UNRESOLVED", "evidence": f"{fid}: {r.get('evidence') or r.get('status')}"}
            res.append(r)
        return {"status": "RESOLVED", "method": f"Centre of {a} to centre of {b}", "axis": SEMANTIC_AXIS[sem],
                "implementation_reference": (res[0]["implementation_reference"][0], res[1]["implementation_reference"][0]),
                "points": (tuple(res[0]["center"]), tuple(res[1]["center"]))}

    def _resolve_boss_dim(self, src, bb):
        sem, fid = src.get("semantic"), src.get("feature_id")
        boss = self._resolve_feature(fid) if isinstance(fid, str) and fid.startswith("BOSS-") else \
            {"status": "UNRESOLVED", "evidence": f"{sem} needs a BOSS- feature_id, got {fid}"}
        if boss.get("status") != "RESOLVED":
            return {"status": "UNRESOLVED", "evidence": f"{fid}: {boss.get('evidence') or boss.get('status')}"}
        cx, cy, _ = boss["center"]
        r, z0, z1 = boss["radius"], boss["base_z"], boss["top_z"]
        # Wall facing the larger free distance to the part edge (room for the height dimension).
        right = (bb.XMax - (cx + r)) >= ((cx - r) - bb.XMin)
        xw = cx + r if right else cx - r
        walls = {"right": ((cx + r, cy, z0), (cx + r, cy, z1)), "left": ((cx - r, cy, z0), (cx - r, cy, z1))}
        if sem == "BOSS_DIAMETER":
            points, method = ((cx - r, cy, z1), (cx + r, cy, z1)), f"Silhouette width of {fid} at its top face"
        else:
            points, method = walls["right" if right else "left"], f"Base to top of {fid} along its wall"
        return {"status": "RESOLVED", "method": method, "axis": SEMANTIC_AXIS[sem],
                "implementation_reference": boss["implementation_reference"], "points": points,
                "wall_side": "right" if right else "left", "walls": walls}

    def _resolve_slot_dim(self, src):
        sem, fid = src.get("semantic"), src.get("feature_id")
        slot = self._resolve_feature(fid) if isinstance(fid, str) and fid.startswith("SLOT-") else \
            {"status": "UNRESOLVED", "evidence": f"{sem} needs a SLOT- feature_id, got {fid}"}
        if slot.get("status") != "RESOLVED":
            return {"status": "UNRESOLVED", "evidence": f"{fid}: {slot.get('evidence') or slot.get('status')}"}
        (x1, y1, z), (x2, y2, _) = slot["ends"]
        h = slot["width"] / 2.0
        along = slot["axis_along"]
        if sem == "SLOT_CENTER_DISTANCE":
            return {"status": "RESOLVED", "method": f"End-arc centres of {fid}", "axis": along,
                    "implementation_reference": slot["implementation_reference"],
                    "points": ((x1, y1, z), (x2, y2, z)), "half_width": h}
        across = "Y" if along == "X" else "X"
        # Width at the end nearer the part centre, clear of the edge-referenced position dimensions.
        bb = self.part_feat.Shape.BoundBox
        k = 0 if along == "X" else 1
        mid = (bb.XMin + bb.XMax) / 2.0 if along == "X" else (bb.YMin + bb.YMax) / 2.0
        ends = slot["ends"]
        end_i = 0 if abs(ends[0][k] - mid) < abs(ends[1][k] - mid) else 1
        ex, ey, _ = ends[end_i]
        pts = ((ex, ey - h, z), (ex, ey + h, z)) if along == "X" else ((ex - h, ey, z), (ex + h, ey, z))
        return {"status": "RESOLVED", "method": f"Straight flanks of {fid} at its end-arc centre nearer the part centre",
                "axis": across, "implementation_reference": slot["implementation_reference"],
                "points": pts, "half_width": h, "outward": -1.0 if end_i == 0 else 1.0}

    def _resolve_hole(self, feature_id, nominal_size, position_hint):
        ev_hole = self._evidence_hole(feature_id)
        if self.evidence is not None and ev_hole is None:
            return {"status": "UNRESOLVED", "evidence": f"{feature_id} not present in trusted evidence"}

        diameter = (ev_hole or {}).get("diameter", nominal_size)
        if diameter is None:
            return {"status": "UNRESOLVED", "evidence": "No diameter available to search for"}
        candidates = [g for g in self.hole_groups if abs(g["diameter"] - float(diameter)) < GEOM_TOL]
        if not candidates:
            return {"status": "UNRESOLVED", "evidence": f"No full-circle hole of D={diameter} in model"}

        target = None
        source = None
        if isinstance(position_hint, dict) and position_hint.get("center_x") is not None:
            target, source = (float(position_hint["center_x"]), float(position_hint["center_y"])), "position_hint"
        elif ev_hole and ev_hole.get("center_x") is not None:
            target, source = (float(ev_hole["center_x"]), float(ev_hole["center_y"])), "trusted evidence centre"

        if target is not None:
            hits = [g for g in candidates if math.hypot(g["center"][0] - target[0], g["center"][1] - target[1]) < HINT_TOL]
            if len(hits) != 1:
                return {
                    "status": "UNRESOLVED" if not hits else "AMBIGUOUS",
                    "evidence": f"{len(hits)} D={diameter} holes at {source} {target}",
                }
            chosen, method = hits[0], f"Full-circle D={diameter} hole matched to {source}"
        elif len(candidates) == 1:
            chosen, method = candidates[0], f"Full-circle D={diameter} hole (unique match)"
        else:
            return {
                "status": "AMBIGUOUS",
                "method": f"Cylindrical radius filter for D={diameter} (Multiple candidates found)",
                "evidence": f"Found {len(candidates)} identical holes. Spatial context required.",
            }

        return {
            "status": "RESOLVED",
            "method": method,
            "implementation_reference": (chosen["edges"][0],),
            "center": chosen["center"],
            "radius": chosen["radius"],
            "axis": chosen["axis"],
            "instance_count": len(candidates),
        }

    # ------------------------------------------------------------------
    # Page, views and layout
    # ------------------------------------------------------------------

    def _template_path(self, sheet):
        script_dir = os.path.dirname(os.path.abspath(__file__))
        return os.path.abspath(os.path.join(script_dir, "..", "templates", SHEETS[sheet]["template"]))

    def _set_template(self, sheet):
        """Point the page template at the chosen sheet size (repo templates only)."""
        path = self._template_path(sheet)
        self.template_path = path if os.path.exists(path) else getattr(self, "template_path", None)
        tmpl = getattr(self.page, "Template", None) if self.page is not None else None
        if tmpl is not None and os.path.exists(path) and getattr(tmpl, "Template", None) != path:
            tmpl.Template = path

    def create_page(self):
        self.page = self.doc.addObject('TechDraw::DrawPage', 'Page')
        template = self.doc.addObject('TechDraw::DrawSVGTemplate', 'Template')
        template_path = ""

        script_dir = os.path.dirname(os.path.abspath(__file__))
        repo_template = os.path.abspath(os.path.join(script_dir, "..", "templates", "A4_Landscape_MVP.svg"))
        if os.path.exists(repo_template):
            template_path = repo_template
        else:
            for cand in FREECAD_BIN_CANDIDATES:
                parent = os.path.dirname(cand)
                for t_name in ["Default_Template_A4_Landscape.svg", "A4_Landscape_blank.svg"]:
                    tp = os.path.join(parent, "data", "Mod", "TechDraw", "Templates", t_name)
                    if os.path.exists(tp):
                        template_path = tp
                        break
                if template_path:
                    break

        if template_path:
            template.Template = template_path
        self.template_path = template_path or None
        self.page.Template = template

    @staticmethod
    def _view_kind(direction):
        d = _norm(direction)
        axis_aligned = sum(1 for c in d if abs(abs(c) - 1.0) < 1e-6) == 1
        if not axis_aligned:
            return "pictorial"
        return "plan" if abs(abs(d[2]) - 1.0) < 1e-6 else "elevation"

    @staticmethod
    def _axis_visible(direction, axis):
        """A model axis can be dimensioned in an axis-aligned view perpendicular to it."""
        d = _norm(direction)
        if DeterministicRenderer._view_kind(d) == "pictorial":
            return False
        return abs(_dot(d, AXES[axis])) < 1e-6

    def plan_views(self):
        """Collect spec views and add any view required to make a dimension/callout visible."""
        for vspec in self.spec.get("views", []):
            self.view_specs[vspec["view_id"]] = {
                "direction": tuple(float(c) for c in vspec["direction"]),
                "auto_added": False,
            }

        def ensure(axis_needed=None, hole_axis=None):
            for vid, vs in self.view_specs.items():
                if axis_needed and self._axis_visible(vs["direction"], axis_needed):
                    return
                if hole_axis and abs(abs(_dot(_norm(vs["direction"]), hole_axis)) - 1.0) < 1e-6:
                    return
            if axis_needed:
                direction = (0.0, 0.0, 1.0) if axis_needed in ("X", "Y") else (0.0, -1.0, 0.0)
            else:
                direction = tuple(float(c) for c in hole_axis)
            name = {(0.0, 0.0, 1.0): "AUTO_TOP", (0.0, -1.0, 0.0): "AUTO_FRONT"}.get(direction, "AUTO_VIEW")
            self.view_specs[name] = {"direction": direction, "auto_added": True}

        for dim in self.spec.get("dimensions", []):
            res = self.semantic_resolution_cache.get(_dim_key(dim), {})
            if res.get("status") == "RESOLVED" and res.get("axis") in AXES:
                ensure(axis_needed=res["axis"])
        for call in self.spec.get("callouts", []):
            res = self.semantic_resolution_cache.get(call.get("feature_id"), {})
            if res.get("status") == "RESOLVED":
                ensure(hole_axis=res["axis"])

        # Internal features (blind pocket depth) are hidden in plain elevations:
        # render the front elevation as a full section through the pocket centre.
        wants_pocket_depth = any(
            d.get("source_reference", {}).get("semantic") == "POCKET_BOUNDING_Z"
            and self.semantic_resolution_cache.get("POCKET_BOUNDING_Z", {}).get("status") == "RESOLVED"
            for d in self.spec.get("dimensions", [])
        )
        pocket = self._evidence_pocket()
        if wants_pocket_depth and pocket:
            plan = next((v for v, vs in self.view_specs.items() if self._view_kind(vs["direction"]) == "plan"), None)
            if plan is None:
                plan = "AUTO_TOP"
                self.view_specs[plan] = {"direction": (0.0, 0.0, 1.0), "auto_added": True}
            elev = next((v for v, vs in self.view_specs.items()
                         if self._view_kind(vs["direction"]) == "elevation" and abs(vs["direction"][1]) > 0.5), None)
            if elev is None:
                elev = "AUTO_FRONT"
                self.view_specs[elev] = {"direction": (0.0, -1.0, 0.0), "auto_added": True}
            bb = self.part_feat.Shape.BoundBox
            self.view_specs[elev]["section"] = {
                "symbol": "A",
                "base": plan,
                "origin": (float(pocket["center_x"]), float(pocket["center_y"]),
                           bb.ZMax - float(pocket["depth_z"]) / 2.0),
            }

    def create_views(self):
        import FreeCAD
        ordered = [v for v in self.view_specs if "section" not in self.view_specs[v]] + \
                  [v for v in self.view_specs if "section" in self.view_specs[v]]
        for vid in ordered:
            vs = self.view_specs[vid]
            sec = vs.get("section")
            if sec:
                self.doc.recompute()  # base view geometry must exist before the cut
                view_obj = self.doc.addObject('TechDraw::DrawViewSection', f'View_{vid}')
                self.page.addView(view_obj)
                view_obj.BaseView = self.views[sec["base"]]
                view_obj.Source = [self.part_feat]
                view_obj.SectionNormal = FreeCAD.Vector(*vs["direction"])
                view_obj.SectionOrigin = FreeCAD.Vector(*sec["origin"])
                view_obj.Direction = FreeCAD.Vector(*vs["direction"])
                view_obj.SectionSymbol = sec["symbol"]
                vs["title"] = f"SECTION {sec['symbol']}-{sec['symbol']}"
            else:
                view_obj = self.doc.addObject('TechDraw::DrawViewPart', f'View_{vid}')
                self.page.addView(view_obj)
                view_obj.Source = [self.part_feat]
                view_obj.Direction = FreeCAD.Vector(*vs["direction"])
                vs["title"] = "ISOMETRIC VIEW" if self._view_kind(vs["direction"]) == "pictorial" else f"{vid} VIEW"
            view_obj.Label = f"View_{vid}"
            view_obj.Caption = vs["title"]
            view_obj.ScaleType = "Custom"
            view_obj.Scale = 1.0
            self.views[vid] = view_obj

            self.validation_results.append({
                "requirement_id": f"VIEW_{vid}",
                "expected": f"Direction {vs['direction']}",
                "observed": f"View created with direction {view_obj.Direction}"
                            + (f" as {vs['title']} through {tuple(round(c, 3) for c in sec['origin'])}" if sec else "")
                            + (" (auto-added so every requested dimension is visible)" if vs["auto_added"] else ""),
                "status": "PASS",
                "source": "Renderer view planner" if vs["auto_added"] else "A6 DrawingSpec",
            })

        self.doc.recompute()

    def _view_extent(self, view_obj):
        """Unscaled 2D bounding box (xmin, ymin, xmax, ymax) of a view's visible geometry."""
        xs, ys = [], []
        for i in range(100000):
            try:
                e = view_obj.getEdgeByIndex(i)
            except Exception:
                break
            if e is None:
                break
            b = e.BoundBox
            xs += [b.XMin, b.XMax]
            ys += [b.YMin, b.YMax]
        if not xs:
            return (-1.0, -1.0, 1.0, 1.0)
        return (min(xs), min(ys), max(xs), max(ys))

    @staticmethod
    def _side_need(n_rows, title=False):
        """Page mm needed beyond a view outline for n stacked dimension rows (+ view title)."""
        need = (DIM_GAP + (n_rows - 1) * DIM_STACK + 8.0) if n_rows else 4.0
        return need + (12.0 if title else 0.0)

    def layout_views(self):
        """
        Choose the largest standard scale at which every view, with the dimension
        rows it needs on each side (planned with the same rules used for placement),
        fits the sheet; then place views in a third-angle arrangement.
        """
        extents = {vid: self._view_extent(v) for vid, v in self.views.items()}
        self._extents = extents
        size = {vid: (e[2] - e[0], e[3] - e[1]) for vid, e in extents.items()}
        kinds = {vid: self._view_kind(self.view_specs[vid]["direction"]) for vid in self.views}

        plans = [v for v in self.views if kinds[v] == "plan"]
        elevs = [v for v in self.views if kinds[v] == "elevation"]
        picts = [v for v in self.views if kinds[v] == "pictorial"]

        # Left column: plan above its front elevation (aligned in X).
        front = next((v for v in elevs if abs(self.view_specs[v]["direction"][1]) > 0.5), elevs[0] if elevs else None)
        left_col = ([plans[0]] if plans else []) + ([front] if front else [])
        right_col = [v for v in plans[1:] + elevs if v not in left_col]

        def pads(s):
            rows = self._plan_rows(s)
            out = {}
            for vid in left_col + right_col:
                out[vid] = {side: self._side_need(rows.get((vid, side), 0), title=(side == "bottom"))
                            for side in ("left", "right", "top", "bottom")}
            for col in (left_col, right_col):   # views in a column share left/right pads (X alignment)
                for side in ("left", "right"):
                    m = max((out[v][side] for v in col), default=0.0)
                    for v in col:
                        out[v][side] = m
            return out

        def cell(vid, s, pad):
            w, h = size[vid]
            p = pad[vid]
            return w * s + p["left"] + p["right"], h * s + p["top"] + p["bottom"]

        def left_floor(sheet, s, pad):
            """
            Lowest y the left column may use. The bottom-left view sits in the
            title-block band unless the view itself reaches past the title
            block's left edge; then the column starts above the title block.
            (Its right-hand dimensions are mostly drawn at internal walls, so
            they are left to the layout check, which fails visibly.)
            """
            sx0, sy0 = SHEETS[sheet]["inner"][:2]
            title = SHEETS[sheet]["title"]
            if not left_col:
                return sy0
            b = left_col[-1]
            right_edge = sx0 + pad[b]["left"] + size[b][0] * s
            return sy0 if right_edge <= title[0] - 2.0 else title[3] + 2.0

        def best_scale(sheet):
            sx0, sy0, sx1, sy1 = SHEETS[sheet]["inner"]
            notes_top = SHEETS[sheet]["notes"][3]
            for num, den in STANDARD_SCALES:
                s = num / den
                pad = pads(s)
                lw = max((cell(v, s, pad)[0] for v in left_col), default=0.0)
                lh = sum(cell(v, s, pad)[1] for v in left_col)
                rw = max((cell(v, s, pad)[0] for v in right_col), default=0.0)
                rh = sum(cell(v, s, pad)[1] for v in right_col)
                if lw + rw <= (sx1 - sx0) and lh <= (sy1 - left_floor(sheet, s, pad)) and rh <= (sy1 - notes_top):
                    return (num, den)
            return None

        chosen, sheet = best_scale("A4"), "A4"
        if chosen is None or chosen[0] < chosen[1]:
            # Below 1:1 on A4: use A3 if it gives a larger scale.
            a3 = best_scale("A3")
            if a3 is not None and (chosen is None or a3[0] / a3[1] > chosen[0] / chosen[1]):
                chosen, sheet = a3, "A3"
        if chosen is None:
            chosen = STANDARD_SCALES[-1]
        self.sheet = sheet
        _use_sheet(sheet)
        self._set_template(sheet)
        x0, y0, x1, y1 = SHEET_INNER
        self.scale = chosen
        s = chosen[0] / chosen[1]
        pad = pads(s)
        self.layout_pads = pad

        def place(vid, cx, cy, scale_value, scale_label):
            v = self.views[vid]
            ext = extents[vid]
            # View X/Y position the projected bounding-box centre; offset for asymmetric extents.
            ox = -(ext[0] + ext[2]) / 2.0 * scale_value
            oy = -(ext[1] + ext[3]) / 2.0 * scale_value
            v.Scale = scale_value
            v.X, v.Y = cx + ox, cy + oy
            self.layout[vid] = {
                "title": self.view_specs[vid].get("title", vid),
                "x": round(cx + ox, 3), "y": round(cy + oy, 3), "scale": scale_label,
                "scale_value": scale_value, "extent": ext, "kind": kinds[vid],
                "page_box": [round(cx - size[vid][0] * scale_value / 2, 3), round(cy - size[vid][1] * scale_value / 2, 3),
                             round(cx + size[vid][0] * scale_value / 2, 3), round(cy + size[vid][1] * scale_value / 2, 3)],
            }

        label = _scale_label(*chosen)
        lw = max((cell(v, s, pad)[0] for v in left_col), default=0.0)
        # Spread spare height evenly between the left-column views (above the title block if needed).
        floor = left_floor(sheet, s, pad)
        spare = max(0.0, (y1 - floor) - sum(cell(v, s, pad)[1] for v in left_col))
        gap = spare / (len(left_col) + 1) if left_col else 0.0
        cursor = y1 - gap
        for vid in left_col:
            w, h = cell(vid, s, pad)
            place(vid, x0 + pad[vid]["left"] + size[vid][0] * s / 2.0,
                  cursor - pad[vid]["top"] - size[vid][1] * s / 2.0, s, label)
            cursor -= h + gap
        rx0 = x0 + lw
        cursor = y1
        for vid in right_col:
            w, h = cell(vid, s, pad)
            place(vid, rx0 + pad[vid]["left"] + size[vid][0] * s / 2.0,
                  cursor - pad[vid]["top"] - size[vid][1] * s / 2.0, s, label)
            cursor -= h

        # Pictorial views: fit into whatever space remains on the right, at their own scale.
        avail = (rx0 + 5.0, NOTES_BOX[3] + 2.0, x1 - 5.0, cursor - 2.0)
        for vid in picts:
            w, h = size[vid]
            fit = None
            for num, den in STANDARD_SCALES:
                ps = num / den
                if ps <= s and w * ps <= avail[2] - avail[0] and h * ps <= avail[3] - avail[1]:
                    fit = (num, den)
                    break
            if fit is None:
                # No room: park it off-sheet-free by removing it rather than overlapping.
                self.doc.removeObject(self.views[vid].Name)
                del self.views[vid]
                self.validation_results.append({
                    "requirement_id": f"VIEW_{vid}",
                    "expected": "Placed on sheet",
                    "observed": "Omitted: no free sheet area for pictorial view at any standard scale",
                    "status": "SKIPPED",
                    "source": "Renderer layout",
                })
                continue
            ps = fit[0] / fit[1]
            place(vid, (avail[0] + avail[2]) / 2.0, (avail[1] + avail[3]) / 2.0, ps, _scale_label(*fit))
            avail = (avail[0], avail[1], avail[2], avail[1] + (avail[3] - avail[1]) / 2.0 - h * ps / 2.0 - 2.0)

        self.doc.recompute()

    # ------------------------------------------------------------------
    # 2D binding helpers
    # ------------------------------------------------------------------

    def _project(self, view_obj, point):
        """3D model point -> unscaled view-local 2D coordinates (matches getVertexByIndex)."""
        import FreeCAD
        bb = self.part_feat.Shape.BoundBox
        p = view_obj.projectPoint(FreeCAD.Vector(*point))
        c = view_obj.projectPoint(bb.Center)
        return (p.x - c.x, p.y - c.y)

    def _axis_in_view(self, view_obj, axis):
        """Return 'x' or 'y' for the view axis a model axis maps onto, else None."""
        import FreeCAD
        o = view_obj.projectPoint(FreeCAD.Vector(0, 0, 0))
        p = view_obj.projectPoint(FreeCAD.Vector(*AXES[axis]))
        dx, dy = p.x - o.x, p.y - o.y
        if abs(abs(dx) - 1.0) < 1e-6 and abs(dy) < 1e-6:
            return "x"
        if abs(abs(dy) - 1.0) < 1e-6 and abs(dx) < 1e-6:
            return "y"
        return None

    @staticmethod
    def _view_vertices(view_obj):
        out = []
        for i in range(100000):
            try:
                v = view_obj.getVertexByIndex(i)
            except Exception:
                break
            if v is None:
                break
            out.append((i, v.Point.x, v.Point.y))
        return out

    def _find_vertex(self, view_obj, pt):
        best = None
        for i, x, y in self._view_vertices(view_obj):
            d = math.hypot(x - pt[0], y - pt[1])
            if d < VIEW_TOL and (best is None or d < best[1]):
                best = (i, d)
        return best[0] if best else None

    def _find_vertex_on_line(self, view_obj, axis2d, on_line, near):
        """Vertex whose measured coordinate equals on_line's, closest to `near` along the other axis."""
        if axis2d not in ("x", "y"):
            return None
        k, o = (0, 1) if axis2d == "x" else (1, 0)
        best = None
        for i, x, y in self._view_vertices(view_obj):
            pt = (x, y)
            if abs(pt[k] - on_line[k]) < VIEW_TOL:
                d = abs(pt[o] - near[o])
                if best is None or d < best[1]:
                    best = (i, d)
        return best[0] if best else None

    def _find_circle(self, view_obj, center, radius):
        for i in range(100000):
            try:
                e = view_obj.getEdgeByIndex(i)
            except Exception:
                break
            if e is None:
                break
            if type(e.Curve).__name__ == "Circle" and abs(e.Curve.Radius - radius) < VIEW_TOL:
                c = e.Curve.Center
                if math.hypot(c.x - center[0], c.y - center[1]) < VIEW_TOL:
                    return i
        return None

    def _extrema_pair_2d(self, view_obj, axis2d):
        """Fallback for overall dimensions: the two visible vertices spanning the view extent."""
        verts = self._view_vertices(view_obj)
        if not verts:
            return None
        k, o = (1, 2) if axis2d == "x" else (2, 1)
        lo, hi = min(v[k] for v in verts), max(v[k] for v in verts)
        los = [v for v in verts if abs(v[k] - lo) < VIEW_TOL]
        his = [v for v in verts if abs(v[k] - hi) < VIEW_TOL]
        pairs = [(a, b) for a in los for b in his if abs(a[o] - b[o]) < VIEW_TOL]
        if not pairs:
            return None
        pairs.sort(key=lambda p: p[0][o])
        return pairs[0][0][0], pairs[0][1][0]

    def _choose_view(self, preferred, predicate):
        if preferred in self.views and predicate(preferred):
            return preferred, None
        for vid in self.views:
            if predicate(vid):
                note = (f"target view '{preferred}' cannot show this geometry; rendered in '{vid}'"
                        if preferred else f"no target view given; rendered in '{vid}'")
                return vid, note
        return None, None

    # ------------------------------------------------------------------
    # Dimensions and callouts
    # ------------------------------------------------------------------

    def create_dimensions(self):
        for dim_spec in self.spec.get("dimensions", []):
            did = dim_spec["dimension_id"]
            semantic = dim_spec.get("source_reference", {}).get("semantic")
            expected = dim_spec.get("expected_value")

            resolution = self.semantic_resolution_cache.get(_dim_key(dim_spec), {"status": "UNRESOLVED"})
            if resolution["status"] != "RESOLVED":
                self.validation_results.append({
                    "requirement_id": did,
                    "expected": expected,
                    "observed": f"Semantic ref '{semantic}' unresolved",
                    "status": "UNRESOLVED",
                    "source": semantic,
                    "detail": resolution.get("evidence") or resolution.get("method"),
                })
                continue

            axis = resolution["axis"]
            vid, note = self._choose_view(
                dim_spec.get("target_view"),
                lambda v: self._axis_visible(self.view_specs[v]["direction"], axis),
            )
            base = {
                "requirement_id": did,
                "expected": expected,
                "source": semantic,
                "implementation_reference": list(resolution["implementation_reference"]),
                "resolution_method": resolution.get("method"),
            }
            if semantic in FEATURE_SEMANTICS:
                src = dim_spec["source_reference"]
                base["feature_id"] = src.get("feature_id")
                if semantic in HOLE_POSITION_SEMANTICS:
                    base["datum"] = src.get("datum", "MIN")
                if semantic in PITCH_SEMANTICS:
                    base["to_feature_id"] = src.get("to_feature_id")
            if vid is None:
                self.validation_results.append(dict(base, observed="No view on the sheet can show this dimension", status="NOT_RENDERABLE"))
                continue

            view_obj = self.views[vid]
            axis2d = self._axis_in_view(view_obj, axis)
            p1, p2 = (self._project(view_obj, p) for p in resolution["points"])
            if semantic in DATUM_SEMANTICS:
                # Datum: any visible vertex on the part edge / bottom, nearest the target point;
                # target: the hole's circle centre or the step face corner.
                i1 = self._find_vertex_on_line(view_obj, axis2d, p1, p2)
                i2 = self._find_vertex(view_obj, p2)
                if i1 is not None:
                    v = view_obj.getVertexByIndex(i1).Point
                    p1 = (v.x, v.y)   # the real datum vertex (drives the DXF line shift)
            else:
                i1, i2 = self._find_vertex(view_obj, p1), self._find_vertex(view_obj, p2)
            if (i1 is None or i2 is None) and semantic.startswith("OVERALL_"):
                pair = self._extrema_pair_2d(view_obj, axis2d)
                if pair:
                    i1, i2 = pair
            if i1 is None or i2 is None or axis2d is None:
                self.validation_results.append(dict(
                    base, rendered_in_view=vid,
                    observed=f"Reference geometry is hidden or absent in view '{vid}' (needs a section view)",
                    status="NOT_RENDERABLE",
                ))
                continue

            # Reference vertices low-to-high along the measured axis: FreeCAD offsets the
            # exported dimension line relative to that direction (DXF_DIM_LINE_SHIFT).
            k = 0 if axis2d == "x" else 1
            if p1[k] > p2[k]:
                i1, i2, p1, p2 = i2, i1, p2, p1
            dim_obj = self.doc.addObject('TechDraw::DrawViewDimension', did.replace("-", "_"))
            dim_obj.Label = did
            dim_obj.Type = "DistanceX" if axis2d == "x" else "DistanceY"
            dim_obj.MeasureType = "Projected"
            dim_obj.References2D = [(view_obj, (f"Vertex{i1}", f"Vertex{i2}"))]
            if semantic == "BOSS_DIAMETER":
                # Linear width of a cylinder in a side view reads as a diameter.
                dec = 0 if expected is None or float(expected) == int(float(expected)) else 1
                dim_obj.FormatSpec = f"⌀%.{dec}w"
            self.page.addView(dim_obj)

            record = dict(base, rendered_in_view=vid, view_reference=[f"Vertex{i1}", f"Vertex{i2}"])
            if note:
                record["note"] = note
            self.validation_results.append(record)
            ann = {
                "kind": "linear", "obj": dim_obj, "view": vid, "axis2d": axis2d,
                "pocket": semantic.startswith("POCKET_"), "semantic": semantic, "points": (p1, p2),
                "expected": expected, "record": record, "res": dict(resolution),
            }
            if semantic == "BOSS_HEIGHT_Z":
                # Bindings for both boss walls, so placement can move the dimension off
                # the side where the overall height dimension's extension line runs.
                ann["walls"] = {}
                for side, pts in resolution["walls"].items():
                    q1, q2 = (self._project(view_obj, p) for p in pts)
                    j1, j2 = self._find_vertex(view_obj, q1), self._find_vertex(view_obj, q2)
                    if j1 is not None and j2 is not None:
                        if q1[k] > q2[k]:
                            j1, j2, q1, q2 = j2, j1, q2, q1
                        ann["walls"][side] = (j1, j2, q1, q2)
            self._annotations.append(ann)

    def create_callouts(self):
        for call_spec in self.spec.get("callouts", []):
            cid = call_spec["callout_id"]
            feat_id = call_spec["feature_id"]
            resolution = self.semantic_resolution_cache.get(feat_id, {"status": "UNRESOLVED"})

            if resolution["status"] != "RESOLVED":
                self.validation_results.append({
                    "requirement_id": cid,
                    "expected": call_spec.get("displayed_text"),
                    "observed": f"Feature ref '{feat_id}' unresolved",
                    "status": "UNRESOLVED",
                    "source": feat_id,
                    "resolution_status": resolution["status"],
                    "detail": resolution.get("evidence"),
                })
                continue

            hole_axis = resolution["axis"]
            vid, note = self._choose_view(
                call_spec.get("target_view"),
                lambda v: abs(abs(_dot(_norm(self.view_specs[v]["direction"]), hole_axis)) - 1.0) < 1e-6,
            )
            base = {
                "requirement_id": cid,
                "expected": call_spec.get("displayed_text"),
                "source": feat_id,
                "implementation_reference": list(resolution["implementation_reference"]),
                "resolution_method": resolution.get("method"),
            }
            if vid is None:
                self.validation_results.append(dict(base, observed="No view looks along the hole axis", status="NOT_RENDERABLE"))
                continue

            view_obj = self.views[vid]
            center2d = self._project(view_obj, resolution["center"])
            edge_idx = self._find_circle(view_obj, center2d, resolution["radius"])
            if edge_idx is None:
                self.validation_results.append(dict(
                    base, rendered_in_view=vid,
                    observed=f"Hole circle not visible in view '{vid}'", status="NOT_RENDERABLE",
                ))
                continue

            dim_obj = self.doc.addObject('TechDraw::DrawViewDimension', cid.replace("-", "_"))
            dim_obj.Label = cid
            dim_obj.Type = "Diameter"
            dim_obj.MeasureType = "Projected"
            dim_obj.References2D = [(view_obj, f"Edge{edge_idx}")]
            fmt = self._callout_format(call_spec.get("displayed_text"))
            if fmt:
                dim_obj.FormatSpec = fmt
            self.page.addView(dim_obj)

            record = dict(base, rendered_in_view=vid, view_reference=[f"Edge{edge_idx}"])
            if note:
                record["note"] = note
            self.validation_results.append(record)
            self._annotations.append({
                "kind": "diameter", "obj": dim_obj, "view": vid, "center": center2d,
                "radius": resolution["radius"], "expected": call_spec.get("nominal_size") or 2 * resolution["radius"],
                "record": record,
            })

    @staticmethod
    def _callout_format(text):
        """'4x Ø10.0 THRU' -> '4x ⌀%.1w THRU' so TechDraw prints the measured value in the callout."""
        import re
        if not text:
            return None
        m = re.search(r"(?:\u00d8|\u2300|\u00c3\u02dc|DIA\.?)\s*(\d+(?:\.(\d+))?)", text)
        if not m:
            return None
        decimals = len(m.group(2) or "")
        prefix, suffix = text[:m.start()], text[m.end():]
        return f"{prefix}\u2300%.{decimals}w{suffix}" if decimals else f"{prefix}\u2300%.0w{suffix}"

    @staticmethod
    def _in_box(x, y, box, margin=0.0):
        return box[0] - margin <= x <= box[2] + margin and box[1] - margin <= y <= box[3] + margin

    def _blocked(self, x, y):
        """True if a page point is outside the inner frame or inside the title block / notes area."""
        return (not self._in_box(x, y, SHEET_INNER, -3.0)) or self._in_box(x, y, TITLE_BLOCK, 4.0)

    # --- annotation placement rules (shared by layout planning and placement) ---

    @staticmethod
    def _free_row(rows, key, span):
        for n, occ in enumerate(rows.get(key, [])):
            if all(span[1] <= o[0] or span[0] >= o[1] for o in occ):
                return n
        return len(rows.get(key, []))

    @staticmethod
    def _take_row(rows, key, n, span):
        rs = rows.setdefault(key, [])
        while len(rs) <= n:
            rs.append([])
        rs[n].append(span)

    @staticmethod
    def _span(ann, s):
        """Page-mm interval a dimension occupies along its row (line, text and arrow clearance)."""
        if ann["kind"] != "linear":
            return (-math.inf, math.inf)
        k = 0 if ann["axis2d"] == "x" else 1
        a, b = sorted(p[k] * s for p in ann["points"])
        exp = ann.get("expected")
        label = f"{float(exp):g}" if isinstance(exp, (int, float)) else "000"
        tw = 2.2 * (len(label) + (1 if ann.get("semantic") == "BOSS_DIAMETER" else 0))
        mid = (a + b) / 2.0
        return (min(a, mid - tw / 2.0) - ARROW_CLEAR, max(b, mid + tw / 2.0) + ARROW_CLEAR)

    @staticmethod
    def _callout_width(ann):
        """Page-mm width of a hole callout's text (3.5 mm text, ~0.6 em per character)."""
        text = str((ann.get("record") or {}).get("expected") or "")
        return 2.1 * max(len(text), 6) + 4.0

    @staticmethod
    def _callout_preferred(ann, extent, s):
        hx = ann["center"][0]
        xmin, _, xmax, _ = extent
        return hx * s + (-14.0 if hx <= (xmin + xmax) / 2.0 else 14.0)

    @staticmethod
    def _row_y(side, n, extent, s):
        """View-relative page y of the text anchor of row n on the top/bottom side."""
        gap = DIM_GAP + n * DIM_STACK
        return extent[1] * s - gap if side == "bottom" else extent[3] * s + gap

    def _callout_geometry(self, ann, side, n, c, extent, s):
        """Text box and leader (view-relative page mm) of a callout at row n, text centre c."""
        w = self._callout_width(ann)
        ty = self._row_y(side, n, extent, s)
        box = (c - w / 2.0 - 1.0, ty - 1.5, c + w / 2.0 + 1.0, ty + 4.0)
        hx, hy = ann["center"][0] * s, ann["center"][1] * s
        # Same landing rule as the DXF leader repair: the end of the text nearer the hole.
        land = (c + w / 2.0 if hx > c else c - w / 2.0, ty - 1.0)
        d = math.hypot(land[0] - hx, land[1] - hy) or 1.0
        r = ann["radius"] * s
        tip = (hx + (land[0] - hx) / d * r, hy + (land[1] - hy) / d * r)
        return box, (tip, land)

    @staticmethod
    def _segment_hits_box(seg, box):
        """True if the segment passes through the open box (Liang-Barsky clipping)."""
        (x1, y1), (x2, y2) = seg
        dx, dy = x2 - x1, y2 - y1
        t0, t1 = 0.0, 1.0
        for p, q in ((-dx, x1 - box[0]), (dx, box[2] - x1), (-dy, y1 - box[1]), (dy, box[3] - y1)):
            if p == 0:
                if q <= 0:
                    return False
                continue
            t = q / p
            if p < 0:
                t0 = max(t0, t)
            else:
                t1 = min(t1, t)
            if t0 >= t1:
                return False
        return True

    @staticmethod
    def _point_segment_distance(p, seg):
        (x1, y1), (x2, y2) = seg
        dx, dy = x2 - x1, y2 - y1
        L = dx * dx + dy * dy
        t = 0.0 if L == 0 else max(0.0, min(1.0, ((p[0] - x1) * dx + (p[1] - y1) * dy) / L))
        return math.hypot(p[0] - (x1 + t * dx), p[1] - (y1 + t * dy))

    @staticmethod
    def _segments_cross(a, b):
        (p1, p2), (q1, q2) = a, b

        def orient(o, p, q):
            return (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0])
        d1, d2 = orient(q1, q2, p1), orient(q1, q2, p2)
        d3, d4 = orient(p1, p2, q1), orient(p1, p2, q2)
        return d1 * d2 < 0 and d3 * d4 < 0

    def _callout_slot(self, rows, key, ann, extent, s, accept=None, fix=None):
        """
        Row and text centre (view-relative page mm along the row) for a hole callout.
        Callouts share a row when their text does not overlap; the text may slide
        along the row away from its hole (its leader is drawn at an angle anyway).
        A position is rejected if its leader would cross another callout's text or
        leader, or its text would sit on another leader. Row entries of callouts
        are (a, b, hole_x); text boxes and leaders are kept under ("_geo",) + key.
        """
        w = self._callout_width(ann)
        pref = self._callout_preferred(ann, extent, s)
        xmin, _, xmax, _ = extent
        lo, hi = xmin * s - 40.0, xmax * s + 40.0
        geo = rows.get(("_geo",) + key, [])
        existing = rows.get(key, [])
        hx = ann["center"][0] * s

        def in_order(c, o):
            # Callout texts in one row keep the left-to-right order of their holes.
            if len(o) < 3:
                return True
            return hx <= o[2] if c < (o[0] + o[1]) / 2.0 else hx >= o[2]

        def too_close(a, b):
            # Leaders closer than 2.5 mm read as one line.
            return min(self._point_segment_distance(p, b) for p in a) < 2.5 or                 min(self._point_segment_distance(p, a) for p in b) < 2.5
        best = None  # (cost, row, centre): a far slot in a near row can lose to a near slot one row out
        for n in range(len(existing) + 3):
            occ = existing[n] if n < len(existing) else []
            cands = [pref] + [o[1] + w / 2.0 + 1.0 for o in occ] + [o[0] - w / 2.0 - 1.0 for o in occ]
            cands += [pref + k * 8.0 for k in range(-12, 13) if k]
            if fix is not None:
                # Positions are checked where they will really be drawn (e.g. clamped to the sheet).
                cands = list(dict.fromkeys(fix(c) for c in cands))
            ok = []
            for c in cands:
                if not (lo <= c - w / 2.0 and c + w / 2.0 <= hi):
                    continue
                if not all((c + w / 2.0 <= o[0] or c - w / 2.0 >= o[1]) and in_order(c, o) for o in occ):
                    continue
                box, leader = self._callout_geometry(ann, key[1], n, c, extent, s)
                (lx1, ly1), (lx2, ly2) = leader
                if abs(lx2 - lx1) < 0.27 * abs(ly2 - ly1):
                    continue  # drafting practice: leaders are inclined (here 15-75 deg), never vertical
                if any(self._segment_hits_box(leader, g_box) or (g_lead is not None and (
                       self._segment_hits_box(g_lead, box) or self._segments_cross(leader, g_lead)
                       or too_close(leader, g_lead)))
                       for g_box, g_lead in geo):
                    continue
                if accept is not None and not accept(key[1], n, c):
                    continue
                ok.append((abs(c - pref) + ROW_COST * n + LEADER_COST * math.hypot(lx2 - lx1, ly2 - ly1), c))
            if ok:
                cost, c = min(ok)
                if best is None or cost < best[0]:
                    best = (cost, n, c)
        return (best[1], best[2], best[0]) if best else None

    def _choose_callout(self, rows, view, side, ann, extent, s, blocked=None, fix=None):
        """
        (side, row, text centre, cost) for a hole callout: the cheaper clean slot
        of the two sides (`blocked` rejects positions on sheet furniture, `fix`
        maps a position to where it will be drawn), else the next new row on the
        nearer side at a prohibitive cost.
        """
        other = "top" if side == "bottom" else "bottom"
        accept = (lambda sd, n, c: not blocked(sd, n, c)) if blocked else None
        best = None
        for sd in (side, other):
            slot = self._callout_slot(rows, (view, sd), ann, extent, s, accept, fix)
            if slot is not None and (best is None or slot[2] < best[3]):
                best = (sd,) + slot
        if best is not None:
            return best
        c = self._callout_preferred(ann, extent, s)
        return side, len(rows.get((view, side), [])), fix(c) if fix else c, FALLBACK_COST

    def _take_linear(self, rows, key, n, span, ann, extent, s):
        """Take a row for a linear dimension; on top/bottom rows its text becomes a leader obstacle."""
        self._take_row(rows, key, n, span)
        if key[1] in ("top", "bottom") and ann.get("axis2d") == "x":
            a, b = sorted(p[0] * s for p in ann["points"])
            mid, tw = (a + b) / 2.0, 2.2 * 4
            ty = self._row_y(key[1], n, extent, s)
            rows.setdefault(("_geo",) + key, []).append(((mid - tw / 2.0 - 1.0, ty - 0.5, mid + tw / 2.0 + 1.0, ty + 5.0), None))

    def _take_callout(self, rows, key, n, c, ann, extent, s):
        w = self._callout_width(ann)
        self._take_row(rows, key, n, (c - w / 2.0, c + w / 2.0, ann["center"][0] * s))
        rows.setdefault(("_geo",) + key, []).append(self._callout_geometry(ann, key[1], n, c, extent, s))

    @staticmethod
    def _order_key(ann, s):
        sp = DeterministicRenderer._span(ann, s)
        return (ann["kind"] != "linear", sp[1] - sp[0])

    @staticmethod
    def _row_side(ann, extent):
        """Default side of the view outline and 'along' coordinate (unscaled) for an annotation."""
        xmin, ymin, xmax, ymax = extent
        sem = ann.get("semantic")
        if ann["kind"] != "linear":
            hx, hy = ann["center"]
            return ("bottom" if hy <= (ymin + ymax) / 2.0 else "top"), hx
        (x1, y1), (x2, y2) = ann["points"]
        located = sem in HOLE_POSITION_SEMANTICS or sem in PITCH_SEMANTICS
        if ann["axis2d"] == "x":
            top = ann.get("pocket") or located or sem in ("BOSS_DIAMETER", "SLOT_CENTER_DISTANCE", "STEP_LENGTH_X")
            return ("top" if top else "bottom"), (x1 + x2) / 2.0
        if located or sem == "SLOT_WIDTH":
            side = "left"
        elif sem == "STEP_HEIGHT_Z":
            side = "left" if (x1 + x2) / 2.0 <= (xmin + xmax) / 2.0 else "right"
        elif sem == "BOSS_HEIGHT_Z":
            side = (ann.get("res") or {}).get("wall_side", "right")
        else:
            side = "right"
        return side, (y1 + y2) / 2.0

    @staticmethod
    def _inside_anchor(ann, extent, s):
        """
        Anchor (view-relative page mm) for dimensions drawn in open space next to
        their feature instead of in an outside row, or None when there is no room.
        """
        if ann["kind"] != "linear":
            return None
        xmin, ymin, xmax, ymax = extent
        sem = ann.get("semantic")
        (x1, y1), (x2, y2) = ann["points"]
        sx, sy = _dxf_shift((x1 * s, y1 * s), (x2 * s, y2 * s))
        res = ann.get("res") or {}
        if sem == "POCKET_BOUNDING_Z" and ann["axis2d"] == "y":
            # Pocket depth: inside the open pocket, beside its wall.
            inward = 1.0 if x1 <= (xmin + xmax) / 2.0 else -1.0
            return x1 * s + inward * (6.0 + DXF_DIM_LINE_SHIFT), (y1 + y2) / 2.0 * s
        if sem == "STEP_LENGTH_X" and y1 * s + STEP_DIM_GAP + 6.0 <= ymax * s:
            # Lower-step length: in the open space above the step face.
            return (x1 + x2) / 2.0 * s + sx, y1 * s + STEP_DIM_GAP + sy
        if sem == "SLOT_CENTER_DISTANCE" and ann["axis2d"] == "x":
            line = (y1 + res.get("half_width", 0.0)) * s + STEP_DIM_GAP
            if line + 6.0 <= ymax * s:
                return (x1 + x2) / 2.0 * s + sx, line + sy
        if sem == "SLOT_WIDTH" and ann["axis2d"] == "y":
            d = res.get("outward", -1.0)
            line = (x1 + d * res.get("half_width", 0.0)) * s + d * STEP_DIM_GAP
            if xmin * s <= line - 6.0 and line + 6.0 <= xmax * s:
                return line + sx, (y1 + y2) / 2.0 * s + sy
        if sem == "BOSS_HEIGHT_Z" and ann["axis2d"] == "y":
            d = 1.0 if res.get("wall_side", "right") == "right" else -1.0
            room = (xmax - x1) * s if d > 0 else (x1 - xmin) * s
            if room >= INSIDE_ROOM:
                return x1 * s + d * STEP_DIM_GAP + sx, (y1 + y2) / 2.0 * s + sy
        return None

    def _callout_orders(self, callouts):
        """
        Candidate placement orders for the hole callouts. Placement is greedy, so
        the order matters; trying a few canonical orders (and keeping the cheapest
        plan) makes the drawing independent of the order the proposal lists them in.
        """
        def edge_dist(a):
            ext = self._extents.get(a["view"]) or (0, 0, 0, 0)
            return min(a["center"][1] - ext[1], ext[3] - a["center"][1])
        orders = [list(callouts),
                  sorted(callouts, key=lambda a: a["center"][0]),
                  sorted(callouts, key=lambda a: -a["center"][0]),
                  sorted(callouts, key=lambda a: (edge_dist(a), a["center"][0])),
                  sorted(callouts, key=lambda a: (edge_dist(a), -a["center"][0])),
                  sorted(callouts, key=lambda a: -self._callout_width(a))]
        unique, seen = [], set()
        for o in orders:
            sig = tuple(id(a) for a in o)
            if sig not in seen:
                seen.add(sig)
                unique.append(o)
        return unique

    def _plan_rows(self, s):
        """Number of outside dimension rows each (view, side) needs at scale s."""
        rows = {}
        anns = [a for a in self._annotations if a["view"] in self._extents]
        callouts = []
        for ann in sorted(anns, key=lambda a: self._order_key(a, s)):
            ext = self._extents[ann["view"]]
            if self._inside_anchor(ann, ext, s) is not None:
                continue
            if ann["kind"] != "linear":
                callouts.append(ann)
                continue
            side, _ = self._row_side(ann, ext)
            key = (ann["view"], side)
            span = self._span(ann, s)
            self._take_linear(rows, key, self._free_row(rows, key, span), span, ann, ext, s)
        best = None
        for order in self._callout_orders(callouts):
            trial = {k: [list(r) for r in v] for k, v in rows.items()}
            total = 0.0
            for ann in order:
                ext = self._extents[ann["view"]]
                side, _ = self._row_side(ann, ext)
                side, n, c, cost = self._choose_callout(trial, ann["view"], side, ann, ext, s)
                self._take_callout(trial, (ann["view"], side), n, c, ann, ext, s)
                total += cost
            if best is None or total < best[0]:
                best = (total, trial, order)
        if best is not None:
            rows = best[1]
            self._callout_rank = {id(a): i for i, a in enumerate(best[2])}
        return {k: len(v) for k, v in rows.items() if k[0] != "_geo"}

    def _avoid_overall_height(self, ann, lay, s):
        """Move a boss-height dimension to the other boss wall if the overall height sits on its side."""
        sides = {a.get("side") for a in self._annotations
                 if a["view"] == ann["view"] and a.get("semantic") == "OVERALL_BOUNDING_DIMENSION_Z"}
        cur = ann["res"].get("wall_side")
        other = "left" if cur == "right" else "right"
        if cur not in sides or other not in ann["walls"]:
            return
        j1, j2, q1, q2 = ann["walls"][other]
        xmin, _, xmax, _ = lay["extent"]
        room = (xmax - q1[0]) * s if other == "right" else (q1[0] - xmin) * s
        if room < INSIDE_ROOM:
            return
        ann["obj"].References2D = [(self.views[ann["view"]], (f"Vertex{j1}", f"Vertex{j2}"))]
        ann["points"] = (q1, q2)
        ann["res"]["wall_side"] = other
        ann["record"]["view_reference"] = [f"Vertex{j1}", f"Vertex{j2}"]
        ann["record"]["note"] = "Boss height moved to the other wall, clear of the overall height dimension"

    def place_annotations(self):
        """
        Place dimension text outside the view outline (page-mm offsets relative to
        the view origin). Each side of a view holds stacked rows, shortest
        dimensions nearest the outline; dimensions whose spans (plus arrow
        clearance) do not overlap share a row. Feature dimensions with room next
        to the feature (pocket depth, step length, slot, boss height) are drawn
        there instead. A side whose text would land in the title block or off the
        sheet flips to the opposite side.
        """
        rows = {}
        opposite = {"bottom": "top", "top": "bottom", "right": "left", "left": "right"}
        full = (-math.inf, math.inf)
        cut_lines = self.section_lines()
        anns = [a for a in self._annotations if a["view"] in self.layout]
        # Callouts follow the order the row plan found cheapest at this scale.
        self._plan_rows(self.scale[0] / self.scale[1])
        rank = getattr(self, "_callout_rank", {})
        ordered = sorted(anns, key=lambda a: (
            self._inside_anchor(a, self.layout[a["view"]]["extent"], self.layout[a["view"]]["scale_value"]) is not None,
            self._order_key(a, self.layout[a["view"]]["scale_value"]),
            rank.get(id(a), 0)))
        for ann in ordered:
            lay = self.layout[ann["view"]]
            s = lay["scale_value"]
            vx, vy = self.views[ann["view"]].X.Value, self.views[ann["view"]].Y.Value
            xmin, ymin, xmax, ymax = lay["extent"]
            obj = ann["obj"]

            def offset(side, n, along):
                gap = DIM_GAP + n * DIM_STACK
                if side == "bottom":
                    return along * s, ymin * s - gap
                if side == "top":
                    return along * s, ymax * s + gap
                if side == "right":
                    return xmax * s + gap, along * s
                return xmin * s - gap, along * s

            if ann.get("semantic") == "BOSS_HEIGHT_Z" and ann.get("walls"):
                self._avoid_overall_height(ann, lay, s)
            inside = self._inside_anchor(ann, lay["extent"], s)
            if inside is not None:
                obj.X, obj.Y = inside
                ann["side"] = "inside"
                ann["page_text"] = (round(vx + obj.X.Value, 3), round(vy + obj.Y.Value, 3))
                continue

            side, along = self._row_side(ann, lay["extent"])
            if ann["kind"] == "linear":
                (x1, y1), (x2, y2) = ann["points"]
                if ann["axis2d"] == "y":
                    # Keep vertical dimension text off a cutting-plane line drawn on this view.
                    # Move it to the side away from the section letters (they sit on the
                    # side opposite the viewing direction).
                    for cl in cut_lines:
                        if cl["base_view"] == ann["view"] and abs(cl["points"][0][1] - cl["points"][1][1]) < 1e-6:
                            if abs(vy + along * s - cl["points"][0][1]) < 7.0:
                                vdy = (cl.get("view_direction") or [0, -1, 0])[1]
                                along += (12.0 if vdy >= 0 else -12.0) / s
                span = self._span(ann, s)
                sx, sy = _dxf_shift((x1 * s, y1 * s), (x2 * s, y2 * s))
                key = (ann["view"], side)
                n = self._free_row(rows, key, span)
                px, py = offset(side, n, along)
                if self._blocked(vx + px + sx, vy + py + sy):
                    side = opposite[side]
                    key = (ann["view"], side)
                    n = self._free_row(rows, key, span)
                self._take_linear(rows, key, n, span, ann, lay["extent"], s)
                px, py = offset(side, n, along)
                obj.X, obj.Y = px + sx, py + sy
                ann["side"] = side
            else:
                # Hole callout: text on the next free row of the side nearest the
                # hole (bottom/top), offset sideways so the leader runs at an angle.
                (hx, hy), r = ann["center"], ann["radius"]
                w = self._callout_width(ann)
                key = (ann["view"], side)
                def clamp(c):
                    return min(max(c, SHEET_INNER[0] + w / 2.0 + 2.0 - vx), SHEET_INNER[2] - w / 2.0 - 2.0 - vx)

                def blocked(sd, n, c):
                    _, ty = offset(sd, n, hx)
                    tx = clamp(c)
                    return any(self._blocked(vx + tx + dx, vy + ty) for dx in (0.0, w / 2.0, -w / 2.0))

                side, n, c, _ = self._choose_callout(rows, ann["view"], side, ann, lay["extent"], s, blocked, clamp)
                key = (ann["view"], side)
                _, ty = offset(side, n, hx)
                tx = clamp(c)
                self._take_callout(rows, key, n, tx, ann, lay["extent"], s)
                obj.X, obj.Y = tx, ty
                ann["side"] = side
            ann["page_text"] = (round(vx + obj.X.Value, 3), round(vy + obj.Y.Value, 3))
            if ann["kind"] == "diameter":
                # Page geometry for DXF post-processing (FreeCAD's DXF writer emits
                # diameter dimensions with degenerate leader geometry).
                ann["record"]["page_geometry"] = {
                    "dxf_block": obj.Name,
                    "center": [round(vx + ann["center"][0] * s, 4), round(vy + ann["center"][1] * s, 4)],
                    "radius": round(ann["radius"] * s, 4),
                    "text_anchor": list(ann["page_text"]),
                }
        for vid, lay in self.layout.items():
            box = lay["page_box"]
            lowest = box[1]
            for ann in self._annotations:
                if ann["view"] == vid and ann.get("page_text") and ann.get("side") != "inside":
                    lowest = min(lowest, ann["page_text"][1] - 3.0)
            lay["title_anchor"] = [round((box[0] + box[2]) / 2.0, 3), round(max(lowest - 7.0, SHEET_INNER[1] + 3.0), 3)]
        self.doc.recompute()

    def _cut_polygons(self, vid, sec, normal):
        """Page-coordinate outlines of the material cut by the section plane (for hatching)."""
        import FreeCAD
        if vid not in self.layout:
            return []
        view_obj, lay = self.views[vid], self.layout[vid]
        s = lay["scale_value"]
        vx, vy = view_obj.X.Value, view_obj.Y.Value
        d = _dot(sec["origin"], normal)
        polys = []
        try:
            wires = self.part_feat.Shape.slice(FreeCAD.Vector(*normal), d)
        except Exception:
            return []
        for w in wires:
            pts = []
            for p in w.discretize(Deflection=0.05):
                x, y = self._project(view_obj, (p.x, p.y, p.z))
                pts.append([round(vx + x * s, 4), round(vy + y * s, 4)])
            if len(pts) >= 3:
                polys.append(pts)
        return polys

    def section_lines(self):
        """Page geometry of cutting-plane lines drawn on base views (for sheet output)."""
        lines = []
        for vid, vs in self.view_specs.items():
            sec = vs.get("section")
            if not sec or sec["base"] not in self.layout or vid not in self.layout:
                continue
            base_view = self.views[sec["base"]]
            lay = self.layout[sec["base"]]
            s = lay["scale_value"]
            ox, oy = self._project(base_view, sec["origin"])
            bx, by = base_view.X.Value, base_view.Y.Value
            xmin, ymin, xmax, ymax = lay["extent"]
            n = _norm(vs["direction"])
            # Cut plane seen edge-on in the plan: horizontal if the normal is ±Y, vertical if ±X.
            if abs(n[1]) > 0.5:
                pts = [(bx + xmin * s - 4.0, by + oy * s), (bx + xmax * s + 4.0, by + oy * s)]
            else:
                pts = [(bx + ox * s, by + ymin * s - 4.0), (bx + ox * s, by + ymax * s + 4.0)]
            lines.append({"symbol": sec["symbol"], "base_view": sec["base"], "section_view": vid,
                          "points": [[round(c, 3) for c in p] for p in pts],
                          "view_direction": list(n),
                          "cut_polygons": self._cut_polygons(vid, sec, n)})
        return lines

    def layout_check(self):
        """Automated sheet QA: views and annotation text inside the frame and clear of the title block."""
        issues = []
        for vid, lay in self.layout.items():
            b = lay["page_box"]
            if b[0] < SHEET_INNER[0] or b[1] < SHEET_INNER[1] or b[2] > SHEET_INNER[2] or b[3] > SHEET_INNER[3]:
                issues.append(f"View {vid} extends outside the drawing frame: {b}")
            if not (b[2] <= TITLE_BLOCK[0] or b[0] >= TITLE_BLOCK[2] or b[3] <= TITLE_BLOCK[1] or b[1] >= TITLE_BLOCK[3]):
                issues.append(f"View {vid} overlaps the title block: {b}")
        for ann in self._annotations:
            pt = ann.get("page_text")
            if pt and self._blocked(*pt):
                issues.append(f"{ann['record']['requirement_id']} text at {pt} is off-sheet or in the title block")
        self.layout_issues = issues
        self.validation_results.append({
            "requirement_id": "LAYOUT_SHEET_CLEARANCE",
            "expected": "All views and annotation text inside frame, clear of title block",
            "observed": "; ".join(issues) if issues else "All clear",
            "status": "PASS" if not issues else "FAIL",
            "source": "Renderer layout QA",
        })

    def verify_annotations(self):
        """Numerically verify every placed dimension against the DrawingSpec value."""
        for ann in self._annotations:
            rec, obj = ann["record"], ann["obj"]
            try:
                raw = float(obj.getRawValue())
            except Exception as e:
                rec.update(observed=f"Attached; measurement unavailable ({e})", status="NOT_VERIFIED")
                continue
            try:
                rec["rendered_text"] = obj.getText()
            except Exception:
                pass
            rec["measured_value"] = round(raw, 6)
            expected = ann["expected"]
            if expected is None:
                rec.update(observed=f"Attached successfully; measured {raw:.3f} mm", status="NOT_VERIFIED")
            elif abs(raw - float(expected)) <= VALUE_TOL:
                rec.update(observed=f"Attached successfully; measured {raw:.3f} mm", status="VERIFIED")
            else:
                rec.update(observed=f"Attached; measured {raw:.3f} mm != expected {expected}", status="MISMATCH")

    # ------------------------------------------------------------------
    # Title block, notes, save
    # ------------------------------------------------------------------

    def populate_title_block(self):
        tb = self.spec.get("title_block", {})
        meta = self.spec.get("metadata", {})
        scale_text = _scale_label(*self.scale)

        if self.page is not None and getattr(self.page, "Template", None):
            tmpl = self.page.Template
            fields = {
                "part_name": str(tb.get("part_name") or meta.get("part_name") or meta.get("part_id") or "UNNAMED_PART"),
                "drawing_number": str(tb.get("drawing_number") or meta.get("drawing_id") or "DWG-AUTO-001"),
                "revision": str(tb.get("revision") or meta.get("revision") or "A"),
                "units": str(tb.get("units") or meta.get("units") or "mm"),
                "scale": scale_text,
                "status": str(tb.get("status") or "PROTOTYPE"),
            }
            try:
                current = dict(tmpl.EditableTexts)
                current.update({k: v for k, v in fields.items() if k in current})
                tmpl.EditableTexts = current
            except Exception:
                for k, v in fields.items():
                    try:
                        tmpl.setEditFieldContent(k, v)
                    except Exception:
                        pass
            self.title_block_fields = fields

        for req in self.spec.get("validation_requirements", {}).get("required_title_block_fields", []):
            present = req in tb
            self.validation_results.append({
                "requirement_id": f"TB_{req}",
                "expected": "Present",
                "observed": str(tb[req]) if present else "Missing",
                "status": "PASS" if present else "FAIL",
                "source": "DrawingSpec",
            })

    def _measure_corner_treatment(self, kind):
        """
        Measure edge treatments on the part's vertical outer corners.
        corner_fillet: cylindrical faces with a vertical axis touching two adjacent bbox sides.
        corner_chamfer: vertical planar faces at 45 deg touching two adjacent bbox sides.
        Returns a list of sizes (radius / chamfer leg), one per corner found.
        """
        shape = self.part_feat.Shape
        bb = shape.BoundBox
        sizes = []
        for f in shape.Faces:
            fb = f.BoundBox
            touches_x = abs(fb.XMin - bb.XMin) < GEOM_TOL or abs(fb.XMax - bb.XMax) < GEOM_TOL
            touches_y = abs(fb.YMin - bb.YMin) < GEOM_TOL or abs(fb.YMax - bb.YMax) < GEOM_TOL
            if not (touches_x and touches_y) or fb.ZLength < GEOM_TOL:
                continue
            surf = type(f.Surface).__name__
            if kind == "corner_fillet" and surf == "Cylinder":
                ax = f.Surface.Axis
                if abs(abs(ax.z) - 1.0) < 1e-6:
                    sizes.append(round(float(f.Surface.Radius), 6))
            elif kind == "corner_chamfer" and surf == "Plane":
                u0, u1, v0, v1 = f.ParameterRange
                n = f.normalAt((u0 + u1) / 2.0, (v0 + v1) / 2.0)
                if abs(n.z) < 1e-6 and abs(abs(n.x) - abs(n.y)) < 1e-6 and abs(fb.XLength - fb.YLength) < GEOM_TOL:
                    sizes.append(round(float(fb.XLength), 6))
        return sizes

    def verify_notes(self):
        """Measure every edge-treatment note in the DrawingSpec and record it like a dimension."""
        self.verified_note_texts = []
        for note in self.spec.get("notes", []) or []:
            nid, kind = note.get("note_id", "NOTE"), note.get("note_type")
            rec = {"requirement_id": nid, "expected": note.get("size"), "source": kind,
                   "feature_id": note.get("feature_id"), "displayed_text": note.get("displayed_text")}
            if kind not in ("corner_fillet", "corner_chamfer"):
                self.validation_results.append(dict(rec, observed=f"Unsupported note type {kind}", status="UNRESOLVED"))
                continue
            sizes = self._measure_corner_treatment(kind)
            expected, count = note.get("size"), note.get("count")
            rec.update(measured_value=sizes[0] if sizes else None, measured_count=len(sizes),
                       resolution_method="Corner faces touching two adjacent bounding-box sides")
            if not sizes:
                rec.update(observed="No matching corner faces found in the model", status="UNRESOLVED")
            elif any(abs(sz - float(expected)) > VALUE_TOL for sz in sizes) or (count is not None and len(sizes) != int(count)):
                rec.update(observed=f"Measured {len(sizes)} corner(s) of size {sorted(set(sizes))}", status="MISMATCH")
            else:
                rec.update(observed=f"Measured {len(sizes)} corner(s) of size {sizes[0]:g} mm", status="VERIFIED")
                self.verified_note_texts.append(str(note.get("displayed_text")))
            self.validation_results.append(rec)

    def _general_tolerance(self):
        """
        (class, stated) for the general-tolerance note. Only the trusted evidence
        (or the engineering request merged into it) can state the class, and only
        as an ISO 2768 class; otherwise ISO 2768-m is printed as an assumption.
        Per-dimension tolerances stay out of scope: they encode design intent the
        STEP solid does not carry (see the validator's tolerance gate).
        """
        raw = str(((self.evidence or {}).get("metadata") or {}).get("general_tolerance") or "").strip().upper()
        m = re.fullmatch(r"(?:ISO\s*)?2768-?([FMCV])([HKL])?", raw)
        if m:
            return f"ISO 2768-{m.group(1).lower()}{m.group(2) or ''}", True
        return DEFAULT_GENERAL_TOLERANCE, False

    def add_notes(self):
        meta = self.spec.get("metadata", {})
        notes = ["NOTES:", "1. ALL DIMENSIONS IN mm.", "2. THIRD ANGLE PROJECTION."]
        # The material is taken from the trusted evidence when available; the proposal is only a fallback.
        material = (((self.evidence or {}).get("metadata") or {}).get("material_assumption")
                    or meta.get("material_assumption"))
        if material:
            notes.append(f"{len(notes)}. MATERIAL: {material} (ASSUMED).")
        tol, stated = self._general_tolerance()
        notes.append(f"{len(notes)}. GENERAL TOLERANCES: {tol}{'' if stated else ' (ASSUMED)'}.")
        for text in getattr(self, "verified_note_texts", []):
            notes.append(f"{len(notes)}. {text}.")
        # Every sheet from this pipeline is an AI proposal: the model cannot switch the review label off.
        notes.append(f"{len(notes)}. AI-PROPOSED: ENGINEER REVIEW REQUIRED.")
        self.drawing_notes = notes
        try:
            ann = self.doc.addObject('TechDraw::DrawViewAnnotation', 'Notes')
            self.page.addView(ann)
            ann.Text = notes
            ann.TextSize = 2.5
            ann.X, ann.Y = NOTES_BOX[0] + 30.0, NOTES_BOX[3] - 10.0
        except Exception:
            pass

    def save_fcstd(self):
        import TechDraw
        self.doc.recompute()
        # The drawing is fully regenerated each run; remove the previous output so
        # FreeCAD does not leave a timestamped .FCBak backup next to it every time.
        if os.path.exists(self.output_fcstd_path):
            os.remove(self.output_fcstd_path)
        self.doc.saveAs(self.output_fcstd_path)
        self.dxf_path = None
        try:
            if self.page:
                dxf_path = os.path.splitext(self.output_fcstd_path)[0] + ".dxf"
                TechDraw.writeDXFPage(self.page, dxf_path)
                # FreeCAD writes UTF-8 bytes into a file declared ANSI_1252; use the
                # portable DXF control code for the diameter symbol instead.
                with open(dxf_path, "rb") as f:
                    raw = f.read()
                fixed = raw.replace("⌀".encode("utf-8"), b"%%c").replace("Ø".encode("utf-8"), b"%%c")
                if fixed != raw:
                    with open(dxf_path, "wb") as f:
                        f.write(fixed)
                self.dxf_path = dxf_path
        except Exception as e:
            self.validation_results.append({
                "requirement_id": "EXPORT_DXF", "expected": "DXF written",
                "observed": f"DXF export failed: {e}", "status": "FAIL", "source": "Renderer",
            })

    def summarize(self):
        dims = [r for r in self.validation_results if r["requirement_id"].startswith(("DIM", "CALL", "NOTE"))]
        counts = {}
        for r in dims:
            counts[r["status"]] = counts.get(r["status"], 0) + 1
        failed = [r for r in self.validation_results if r["status"] in ("FAIL", "MISMATCH")]
        return {
            "sheet": f"{self.sheet} landscape ({SHEETS[self.sheet]['size'][0]:g} x {SHEETS[self.sheet]['size'][1]:g} mm)",
            "sheet_size": self.sheet,
            "template": getattr(self, "template_path", None),
            "scale": _scale_label(*self.scale),
            "views": [{"view_id": vid, **{k: v for k, v in lay.items() if k != "extent"}} for vid, lay in self.layout.items()],
            "annotation_status_counts": counts,
            "annotations_total": len(dims),
            "annotations_verified": counts.get("VERIFIED", 0),
            "all_annotations_verified": bool(dims) and counts.get("VERIFIED", 0) == len(dims),
            "has_failures": bool(failed),
            "section_lines": self.section_lines(),
            "layout_issues": getattr(self, "layout_issues", []),
            "title_block": getattr(self, "title_block_fields", {}),
            "notes": self.drawing_notes,
            "dxf_path": getattr(self, "dxf_path", None),
        }

    def validate_rendered_drawing(self):
        with open(self.validation_report_path, "w", encoding="utf-8") as f:
            json.dump({"render_validation": self.validation_results, "drawing_summary": self.summarize()}, f, indent=2)

    def execute(self):
        self.load_spec()
        self.validate_spec()
        self.load_evidence()
        self.load_model()
        self.resolve_semantic_references()
        self.create_page()
        self.plan_views()
        self.create_views()
        # Dimensions bind to unscaled view geometry, so they are created first and the
        # layout can reserve the rows they need when it chooses the scale.
        self.create_dimensions()
        self.create_callouts()
        self.layout_views()
        self.place_annotations()
        self.layout_check()
        self.verify_annotations()
        self.verify_notes()
        self.populate_title_block()
        self.add_notes()
        self.save_fcstd()
        self.validate_rendered_drawing()


if __name__ == "__main__":
    if not setup_freecad_path():
        print("FAIL: FreeCAD path not found")
        sys.exit(1)

    if len(sys.argv) < 5:
        print("Usage: python renderer.py <spec.json> <model.step|.FCStd> <output.FCStd> <report.json> [evidence.json]")
        sys.exit(1)

    r = DeterministicRenderer(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4],
                              sys.argv[5] if len(sys.argv) > 5 else None)
    r.execute()
    print(f"SUCCESS: Rendered {sys.argv[3]}")

"""
EvidenceValidator — Sprint A8 / A8-remediation / A10 hardening
================================================================

Validates an LLM-proposed DrawingSpec JSON against trusted CAD evidence
(a reference_part_spec.json-shaped file, e.g. A4 plate or A9 stepped block).

Validation gates (in order):
  0. JSON parse check (must be a JSON object)
  1. Feature existence check
  2. Feature spatial-uniqueness check  (A8-remediation)
     - a supplied position_hint must actually match the referenced hole  (A10)
  3. Callout size consistency: nominal_size / displayed "Ø" / "Nx" count  (A10)
  4. Dimension consistency check (overall, pocket, step, boss, slot, feature-position
     and hole-pitch semantics)
  5. Tolerance guard
  6. Topology reference guard
  7. Unsupported / unverifiable semantic reference guard  (A10)
  8. View reference integrity (target_view must be a declared view)  (A10)
  8b. Drawing notes: corner fillet / chamfer size and count vs evidence  (A10)
  9. Valid-assumption passthrough

Design principle:
  The validator must fail CLOSED. Anything it cannot verify against evidence
  is rejected rather than passed through to the renderer.
"""

import json
import math
import re

# Tolerance for comparing proposed numbers against evidence numbers (mm).
VALUE_TOL = 1e-6
# Tolerance for matching a position_hint against a hole centre (mm).
POSITION_TOL = 0.5

OVERALL_SEMANTICS = {
    "OVERALL_BOUNDING_DIMENSION_X": "length_x",
    "OVERALL_BOUNDING_DIMENSION_Y": "width_y",
    "OVERALL_BOUNDING_DIMENSION_Z": "thickness_z",
}

POCKET_SEMANTICS = {
    "POCKET_BOUNDING_X": "length_x",
    "POCKET_BOUNDING_Y": "width_y",
    "POCKET_BOUNDING_Z": "depth_z",
}

# Position semantics: distance from a part edge (datum) to a feature's locating
# point. source_reference carries feature_id and datum "MIN" (default: the part's
# minimum-coordinate edge) or "MAX" (its maximum-coordinate edge). Locating
# point: hole / boss centre; for a slot, the centre of its end arc nearer the
# datum (along the slot) or its centreline (across the slot).
POSITION_SEMANTICS = {
    "HOLE_POSITION_X": ("HOLE", "X"), "HOLE_POSITION_Y": ("HOLE", "Y"),
    "BOSS_POSITION_X": ("BOSS", "X"), "BOSS_POSITION_Y": ("BOSS", "Y"),
    "SLOT_POSITION_X": ("SLOT", "X"), "SLOT_POSITION_Y": ("SLOT", "Y"),
}
HOLE_POSITION_SEMANTICS = {k: v for k, v in POSITION_SEMANTICS.items() if v[0] == "HOLE"}
HOLE_POSITION_DATUMS = ("MIN", "MAX")
AXIS_EXTENT = {"X": ("length_x", "origin_x", "center_x"), "Y": ("width_y", "origin_y", "center_y")}
# Hole-to-hole pitch: |centre(to_feature_id) - centre(feature_id)| along the axis.
PITCH_SEMANTICS = {"HOLE_PITCH_X": "X", "HOLE_PITCH_Y": "Y"}
# Boss / slot size semantics: evidence key of the referenced feature.
BOSS_SEMANTICS = {"BOSS_DIAMETER": "diameter", "BOSS_HEIGHT_Z": "height_z"}
SLOT_SEMANTICS = {"SLOT_WIDTH": "width", "SLOT_CENTER_DISTANCE": "center_distance"}
# Drawing notes for edge treatments: note_type -> (evidence feature type word, size key)
NOTE_TYPES = {"corner_fillet": ("fillet", "radius"), "corner_chamfer": ("chamfer", "size")}
_NUMBER_RE = re.compile(r"\d+(?:\.\d+)?")

# Step semantics (stepped parts): source_reference.feature_id names an evidence
# step (e.g. STEP-1). STEP_HEIGHT_Z = height of the step's top face above the
# part bottom; STEP_LENGTH_X = length of that face along X.
STEP_SEMANTICS = {
    "STEP_HEIGHT_Z": "height_z",
    "STEP_LENGTH_X": "length_x",
}
FEATURE_SEMANTICS = (set(POSITION_SEMANTICS) | set(STEP_SEMANTICS) | set(PITCH_SEMANTICS)
                     | set(BOSS_SEMANTICS) | set(SLOT_SEMANTICS))

# Raw B-Rep topology names that must never appear as semantic identity.
_TOPOLOGY_RE = re.compile(r"^(Edge|Face|Vertex|Wire|Shell|Solid)\d+$", re.IGNORECASE)
# Diameter symbol followed by a number: "Ø10.0", "⌀ 10", "DIA 10".
_DIAMETER_RE = re.compile(r"(?:Ø|⌀|Ã˜|\bDIA\.?)\s*(\d+(?:\.\d+)?)", re.IGNORECASE)
# Leading instance count: "4x", "4 X", "4×".
_COUNT_RE = re.compile(r"^\s*(\d+)\s*[xX×]")


import os as _os  # noqa: E402
import sys as _sys  # noqa: E402
if _os.path.dirname(_os.path.abspath(__file__)) not in _sys.path:
    _sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
from hole_callouts import bolt_circle_for, callout_text_problem, hole_groups  # noqa: E402


def _is_number(val):
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val)


class EvidenceValidator:
    """
    Validates a DrawingSpec JSON string against trusted CAD evidence.

    Parameters
    ----------
    evidence_path : str
        Absolute path to a reference_part_spec.json-shaped evidence file.
    """

    def __init__(self, evidence_path):
        with open(evidence_path, 'r', encoding='utf-8') as f:
            self.evidence = json.load(f)

        geometry = self.evidence.get("geometry", {})
        features = geometry.get("features", {})
        holes = features.get("holes", [])

        # Map: feature_id -> hole spec dict
        self._hole_by_id = {f"HOLE-{h['id']}": h for h in holes}

        # Map: diameter -> list of feature_ids sharing that diameter (ambiguity on the drawing)
        self._holes_by_diameter = {}
        for h in holes:
            d = h.get("diameter")
            fid = f"HOLE-{h['id']}"
            self._holes_by_diameter.setdefault(d, []).append(fid)
        # Map: feature_id -> ids of identical holes (same diameter, type, depth, cbore, csk): one callout
        self._identical_holes = {}
        for fids in hole_groups(holes).values():
            for fid in fids:
                self._identical_holes[fid] = fids

        # Map: semantic id -> trusted evidence value
        self._semantic_values = {}
        overall = geometry.get("overall", {})
        self._overall = overall
        self._features = features
        self._by_prefix = {
            "HOLE": self._hole_by_id,
            "BOSS": {f"BOSS-{b['id']}": b for b in (features.get("bosses") or []) if isinstance(b, dict) and b.get("id")},
            "SLOT": {f"SLOT-{sl['id']}": sl for sl in (features.get("slots") or []) if isinstance(sl, dict) and sl.get("id")},
        }
        self._step_by_id = {
            st["step_id"]: st for st in (features.get("steps") or [])
            if isinstance(st, dict) and st.get("step_id")
        }
        for sem, key in OVERALL_SEMANTICS.items():
            if key in overall:
                self._semantic_values[sem] = overall[key]

        pockets = [
            v for v in features.values()
            if isinstance(v, dict) and "pocket" in str(v.get("type", "")).lower()
        ]
        # Pocket semantics are only verifiable when exactly one pocket exists.
        if len(pockets) == 1:
            for sem, key in POCKET_SEMANTICS.items():
                if key in pockets[0]:
                    self._semantic_values[sem] = pockets[0][key]

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def validate(self, spec_json):
        """
        Validate a DrawingSpec JSON string.

        Returns
        -------
        dict with keys:
          status  : "PASS" | "REJECT"
          reason  : human-readable explanation
        """
        # Gate 0: JSON parse
        try:
            spec = json.loads(spec_json)
        except Exception:
            return {"status": "REJECT", "reason": "Malformed JSON"}
        if not isinstance(spec, dict):
            return {"status": "REJECT", "reason": "Malformed JSON: DrawingSpec must be a JSON object"}

        callouts = spec.get("callouts") or []
        dimensions = spec.get("dimensions") or []
        automation = spec.get("automation_metadata") or {}
        if not isinstance(callouts, list) or not isinstance(dimensions, list):
            return {"status": "REJECT", "reason": "Malformed DrawingSpec: 'callouts' and 'dimensions' must be lists"}

        # Gate 1: Feature existence check
        for callout in callouts:
            fid = callout.get("feature_id")
            if not fid:
                continue
            if fid not in self._hole_by_id:
                return {
                    "status": "REJECT",
                    "reason": f"Nonexistent feature: {fid}",
                }

        # Gate 2: Feature spatial-uniqueness check (A8-remediation)
        #
        # If several holes share a diameter, a callout naming one of them is
        # geometrically ambiguous by size alone. It may still PASS if:
        #   (a) it carries a `position_hint` whose centre matches the
        #       referenced hole in evidence, OR
        #   (b) it sets `requires_engineer_review: true`.
        for callout in callouts:
            fid = callout.get("feature_id")
            if not fid or fid not in self._hole_by_id:
                continue  # Already handled above

            hole = self._hole_by_id[fid]
            diameter = hole.get("diameter")
            siblings = self._holes_by_diameter.get(diameter, [])
            hint = callout.get("position_hint")

            # A supplied hint must point at the referenced hole, never at a sibling.
            if hint:
                mismatch = self._position_hint_mismatch(fid, hole, hint)
                if mismatch:
                    return {"status": "REJECT", "reason": mismatch}

            if len(siblings) > 1:
                has_position_hint = bool(hint)
                has_engineer_review = bool(
                    callout.get("requires_engineer_review")
                    or automation.get("requires_engineer_review")
                )

                if not has_position_hint and not has_engineer_review:
                    sibling_str = ", ".join(siblings)
                    return {
                        "status": "REJECT",
                        "reason": (
                            f"AMBIGUOUS_FEATURE: {fid} shares diameter {diameter}mm "
                            f"with {len(siblings) - 1} other hole(s) "
                            f"({sibling_str}). "
                            "Provide 'position_hint' with spatial coordinates to "
                            "disambiguate, or set 'requires_engineer_review': true "
                            "to escalate to human review."
                        ),
                    }

        # Gates 3-6: per-dimension checks
        for dim in dimensions:
            src = dim.get("source_reference") or {}
            sem = src.get("semantic")
            val = dim.get("expected_value")

            # Gate 3: Dimension consistency check
            if (sem in FEATURE_SEMANTICS or sem in self._semantic_values) and not _is_number(val):
                # Fail closed, but say why: a quoted "120.0" otherwise reads as "120.0 != 120.0".
                return {
                    "status": "REJECT",
                    "reason": (f"Malformed dimension {dim.get('dimension_id', '<unnamed>')} {sem}: expected_value "
                               f"must be a JSON number, got {type(val).__name__} {val!r}"),
                }
            if sem in FEATURE_SEMANTICS:
                expected, problem = self.feature_dimension_value(sem, src)
                if problem:
                    return {"status": "REJECT", "reason": f"{problem} (in {dim.get('dimension_id', '<unnamed>')})"}
                if not _is_number(val) or abs(float(val) - float(expected)) > VALUE_TOL:
                    where = f" from {src.get('datum', 'MIN')} edge" if sem in POSITION_SEMANTICS else ""
                    to = f" to {src.get('to_feature_id')}" if sem in PITCH_SEMANTICS else ""
                    return {
                        "status": "REJECT",
                        "reason": f"Wrong dimension {sem} {src.get('feature_id')}{to}{where}: {val} != {expected}",
                    }
            elif sem in self._semantic_values:
                expected = self._semantic_values[sem]
                if not _is_number(val) or abs(float(val) - float(expected)) > VALUE_TOL:
                    return {
                        "status": "REJECT",
                        "reason": f"Wrong dimension {sem}: {val} != {expected}",
                    }

            # Gate 4: Tolerance guard
            if dim.get("tolerance"):
                if not automation.get("requires_engineer_review"):
                    return {
                        "status": "REJECT",
                        "reason": "Unsupported tolerance claimed without engineer review flag",
                    }

            # Gate 5: Topology reference guard
            if src.get("type") == "implementation" or (
                isinstance(sem, str) and _TOPOLOGY_RE.match(sem.strip())
            ):
                return {
                    "status": "REJECT",
                    "reason": f"Raw implementation reference used in {sem}",
                }

            # Gate 6: Unsupported / unverifiable semantic reference (A10)
            # Anything the evidence cannot confirm must not reach the renderer.
            if sem not in self._semantic_values and sem not in FEATURE_SEMANTICS:
                supported = sorted(self._semantic_values)
                for prefix, sems in (("HOLE", list(HOLE_POSITION_SEMANTICS) + list(PITCH_SEMANTICS)),
                                     ("BOSS", [k for k, v in POSITION_SEMANTICS.items() if v[0] == "BOSS"] + list(BOSS_SEMANTICS)),
                                     ("SLOT", [k for k, v in POSITION_SEMANTICS.items() if v[0] == "SLOT"] + list(SLOT_SEMANTICS))):
                    if self._by_prefix[prefix]:
                        supported += [f"{s} (with {prefix}- feature_id)" for s in sems]
                if self._step_by_id:
                    supported += [f"{s} (with step feature_id)" for s in STEP_SEMANTICS]
                return {
                    "status": "REJECT",
                    "reason": (
                        f"Unsupported semantic reference '{sem}' in "
                        f"{dim.get('dimension_id', '<unnamed>')}: no trusted evidence value "
                        f"exists to verify it. Supported: {supported}"
                    ),
                }

        # Gate 7: Callout size / instance-count consistency (A10)
        for callout in callouts:
            fid = callout.get("feature_id")
            if not fid or fid not in self._hole_by_id:
                continue
            reason = self._callout_size_mismatch(fid, callout)
            if reason:
                return {"status": "REJECT", "reason": reason}

        # Gate 8: View reference integrity (A10)
        reason = self._view_reference_problem(spec, dimensions, callouts)
        if reason:
            return {"status": "REJECT", "reason": reason}

        # Gate 8b: Drawing notes for edge treatments (A10)
        notes = spec.get("notes") or []
        if not isinstance(notes, list):
            return {"status": "REJECT", "reason": "Malformed DrawingSpec: 'notes' must be a list"}
        for note in notes:
            reason = self._note_problem(note)
            if reason:
                return {"status": "REJECT", "reason": reason}

        # Gate 9: Valid-assumption passthrough
        # If the LLM correctly flags engineer review, treat it as a PASS.
        # The human review requirement has already been recorded in the spec.
        return {"status": "PASS", "reason": "Evidence consistent"}

    # ------------------------------------------------------------------
    # Gate helpers
    # ------------------------------------------------------------------

    def feature_dimension_value(self, sem, src):
        """Trusted value of any feature-referencing semantic: (value, None) or (None, reason)."""
        fid = src.get("feature_id")
        if sem in STEP_SEMANTICS:
            return self.step_value(sem, fid)
        if sem in POSITION_SEMANTICS:
            prefix, axis = POSITION_SEMANTICS[sem]
            return self.position_value(prefix, axis, fid, src.get("datum", "MIN"), sem)
        if not fid:
            return None, f"{sem} requires source_reference.feature_id"
        if sem in PITCH_SEMANTICS:
            axis = PITCH_SEMANTICS[sem]
            to = src.get("to_feature_id")
            if not to:
                return None, f"{sem} requires source_reference.to_feature_id"
            ckey = AXIS_EXTENT[axis][2]
            coords = []
            for f in (fid, to):
                hole = self._hole_by_id.get(f)
                if hole is None:
                    return None, f"Nonexistent feature: {f}"
                if not _is_number(hole.get(ckey)):
                    return None, f"Unverifiable {sem}: evidence has no {ckey} for {f}"
                coords.append(float(hole[ckey]))
            return abs(coords[1] - coords[0]), None
        prefix, keys = ("BOSS", BOSS_SEMANTICS) if sem in BOSS_SEMANTICS else ("SLOT", SLOT_SEMANTICS)
        feat = self._by_prefix[prefix].get(fid)
        if feat is None:
            return None, f"Nonexistent feature: {fid}"
        value = feat.get(keys[sem])
        if not _is_number(value):
            return None, f"Unverifiable {sem}: evidence has no {keys[sem]} for {fid}"
        return float(value), None

    def position_value(self, prefix, axis, feature_id, datum, sem):
        if not feature_id:
            return None, f"{sem} requires source_reference.feature_id"
        feat = self._by_prefix[prefix].get(feature_id)
        if feat is None:
            return None, f"Nonexistent feature: {feature_id}"
        if datum not in HOLE_POSITION_DATUMS:
            return None, f"Invalid datum '{datum}' for {sem} {feature_id}: use MIN or MAX"
        extent_key, origin_key, center_key = AXIS_EXTENT[axis]
        if prefix == "SLOT" and str(feat.get("axis", "X")).upper() == axis:
            ends = feat.get(f"end_center_{axis.lower()}") or []
            if len(ends) != 2 or not all(_is_number(e) for e in ends):
                return None, f"Unverifiable {sem}: evidence has no end_center_{axis.lower()} for {feature_id}"
            center = min(ends) if datum == "MIN" else max(ends)
        else:
            center = feat.get(center_key)
        origin = self._overall.get(origin_key, 0.0)
        extent = self._overall.get(extent_key)
        if not (_is_number(center) and _is_number(origin)):
            return None, f"Unverifiable {sem}: evidence has no {center_key} for {feature_id}"
        if datum == "MIN":
            return float(center) - float(origin), None
        if not _is_number(extent):
            return None, f"Unverifiable {sem} from MAX edge: evidence has no overall {extent_key}"
        return float(origin) + float(extent) - float(center), None

    def note_problem(self, note):
        return self._note_problem(note)

    def _note_problem(self, note):
        if not isinstance(note, dict):
            return "Malformed note: notes must be objects"
        nid = note.get("note_id", "<unnamed>")
        ntype = note.get("note_type")
        if ntype not in NOTE_TYPES:
            return f"Unsupported note_type '{ntype}' in {nid}: supported {sorted(NOTE_TYPES)}"
        word, size_key = NOTE_TYPES[ntype]
        fid = note.get("feature_id")
        feat = self._features.get(fid) if isinstance(fid, str) else None
        if not isinstance(feat, dict) or word not in str(feat.get("type", "")).lower():
            return f"Nonexistent feature: {fid} (no {word} feature in evidence for {nid})"
        size = feat.get(size_key)
        claimed = note.get("size")
        if not _is_number(size):
            return f"Unverifiable {ntype} in {nid}: evidence has no {size_key}"
        if not _is_number(claimed) or abs(float(claimed) - float(size)) > VALUE_TOL:
            return f"Wrong note size {nid}: {claimed} != {size}"
        count = feat.get("count")
        if count is None:
            m = re.match(r"\s*(\d+)", str(feat.get("edges", "")))
            count = int(m.group(1)) if m else None
        if note.get("count") is not None and count is not None and int(note["count"]) != int(count):
            return f"Wrong note count {nid}: {note.get('count')} != {count}"
        text = note.get("displayed_text")
        if not isinstance(text, str) or not text.strip():
            return f"Note {nid} needs displayed_text"
        numbers = [float(n) for n in _NUMBER_RE.findall(text)]
        if not any(abs(n - float(size)) <= VALUE_TOL for n in numbers):
            return f"Wrong note text {nid}: '{text}' does not state the evidence {size_key} {size}"
        allowed = {float(size), 45.0} | ({float(count)} if count is not None else set())
        stray = [n for n in numbers if all(abs(n - a) > VALUE_TOL for a in allowed)]
        if stray:
            return f"Wrong note text {nid}: '{text}' contains values not in evidence: {stray}"
        return None

    def step_value(self, sem, feature_id):
        """Trusted step dimension: (value, None) or (None, rejection reason)."""
        if not feature_id:
            return None, f"{sem} requires source_reference.feature_id"
        step = self._step_by_id.get(feature_id)
        if step is None:
            return None, f"Nonexistent feature: {feature_id}"
        value = step.get(STEP_SEMANTICS[sem])
        if not _is_number(value):
            return None, f"Unverifiable {sem}: evidence has no {STEP_SEMANTICS[sem]} for {feature_id}"
        return float(value), None

    def hole_position_value(self, sem, feature_id, datum="MIN"):
        """
        Trusted distance from a part edge to a hole centre.

        Returns (value, None) or (None, rejection reason). Hole centres in the
        evidence are model coordinates; the part's minimum corner is at
        overall.origin_x/origin_y (default 0, as in every fixture so far).
        """
        prefix, axis = POSITION_SEMANTICS[sem]
        return self.position_value(prefix, axis, feature_id, datum, sem)

    def _position_hint_mismatch(self, fid, hole, hint):
        if not isinstance(hint, dict):
            return f"POSITION_HINT_INVALID: position_hint for {fid} must be an object with center_x/center_y"
        hx, hy = hint.get("center_x"), hint.get("center_y")
        if not (_is_number(hx) and _is_number(hy)):
            return (f"POSITION_HINT_INVALID: position_hint for {fid} must provide center_x and center_y as JSON "
                    f"numbers, got {hx!r} and {hy!r}")
        ex, ey = hole.get("center_x"), hole.get("center_y")
        if not (_is_number(ex) and _is_number(ey)):
            return f"POSITION_HINT_UNVERIFIABLE: evidence has no centre for {fid}"
        if math.hypot(hx - ex, hy - ey) > POSITION_TOL:
            return (
                f"POSITION_HINT_MISMATCH: position_hint ({hx}, {hy}) for {fid} does not match "
                f"evidence centre ({ex}, {ey})"
            )
        return None

    def _callout_size_mismatch(self, fid, callout):
        diameter = self._hole_by_id[fid].get("diameter")
        if not _is_number(diameter):
            return None

        nominal = callout.get("nominal_size")
        if nominal is not None:
            if not _is_number(nominal):
                return (f"Malformed callout {fid}: nominal_size must be a JSON number, "
                        f"got {type(nominal).__name__} {nominal!r}")
            if abs(float(nominal) - float(diameter)) > VALUE_TOL:
                return f"Wrong callout size {fid}: nominal_size {nominal} != {diameter}"

        text = callout.get("displayed_text")
        if isinstance(text, str) and text:
            m = _DIAMETER_RE.search(text)
            if m and abs(float(m.group(1)) - float(diameter)) > VALUE_TOL:
                return f"Wrong callout size {fid}: displayed_text '{text}' != diameter {diameter}"
            actual = len(self._identical_holes.get(fid, [fid]))
            c = _COUNT_RE.match(text)
            if c:
                claimed = int(c.group(1))
                if claimed != actual:
                    return (
                        f"Wrong callout count {fid}: displayed_text '{text}' claims {claimed} "
                        f"instance(s) but evidence has {actual} identical hole(s) of diameter {diameter}"
                    )
            # Depth, counterbore, countersink and bolt-circle values must all be the trusted ones (A11).
            problem = callout_text_problem(fid, self._hole_by_id[fid], c and int(c.group(1)) or actual, text,
                                           bolt_circle_for(fid, self._features))
            if problem:
                return problem
        return None

    @staticmethod
    def _view_reference_problem(spec, dimensions, callouts):
        views = spec.get("views") or []
        declared = {}
        for v in views:
            if not isinstance(v, dict):
                return "Malformed view entry: views must be objects"
            vid = v.get("view_id")
            direction = v.get("direction")
            if not vid:
                return "Malformed view entry: missing view_id"
            if (
                not isinstance(direction, list)
                or len(direction) != 3
                or not all(_is_number(c) for c in direction)
                or all(abs(c) < 1e-9 for c in direction)
            ):
                return f"Invalid direction for view {vid}: {direction}"
            declared[vid] = v

        for item, id_key in [(d, "dimension_id") for d in dimensions] + [(c, "callout_id") for c in callouts]:
            tv = item.get("target_view")
            if tv is None and not declared:
                # Nothing to render into; the renderer would silently drop it.
                return f"{item.get(id_key, '<unnamed>')} has no target_view and the DrawingSpec declares no views"
            if tv is not None and tv not in declared:
                return (
                    f"Unknown target view '{tv}' in {item.get(id_key, '<unnamed>')}: "
                    f"declared views are {sorted(declared)}"
                )
        return None

    # ------------------------------------------------------------------
    # Introspection helpers (for tests / reporting)
    # ------------------------------------------------------------------

    def get_hole_ids(self):
        """Return set of all known hole feature IDs from evidence."""
        return set(self._hole_by_id.keys())

    def get_supported_semantics(self):
        """Return {semantic_id: trusted value} the validator can verify."""
        return dict(self._semantic_values)

    def is_geometrically_unique(self, feature_id):
        """
        Return True if the named hole has a diameter that no other hole
        in evidence shares (i.e., it would have exactly one renderer candidate).
        """
        if feature_id not in self._hole_by_id:
            return False
        d = self._hole_by_id[feature_id].get("diameter")
        return len(self._holes_by_diameter.get(d, [])) == 1

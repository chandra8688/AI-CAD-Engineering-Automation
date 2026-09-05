"""
EvidenceValidator — Sprint A8 / A8-remediation
================================================

Validates an LLM-proposed DrawingSpec JSON against trusted CAD evidence
(reference_part_spec.json from Sprint A4).

Validation gates (in order):
  1. JSON parse check
  2. Feature existence check
  3. Feature spatial-uniqueness check  ← ADDED in A8-remediation
  4. Dimension consistency check
  5. Tolerance guard
  6. Topology reference guard
  7. Valid-assumption passthrough

Design principle:
  The validator must fail CLOSED.
  It must NOT allow:
    Validator = PASS, Renderer = AMBIGUOUS
  for the same feature proposal without an explicit engineer-review state.
"""

import json


class EvidenceValidator:
    """
    Validates a DrawingSpec JSON string against trusted CAD evidence.

    Parameters
    ----------
    evidence_path : str
        Absolute path to reference_part_spec.json (A4 ground truth).
    """

    def __init__(self, evidence_path):
        with open(evidence_path, 'r') as f:
            self.evidence = json.load(f)

        # Pre-compute evidence structures for fast lookup
        holes = self.evidence.get("geometry", {}).get("features", {}).get("holes", [])

        # Map: feature_id -> hole spec dict
        self._hole_by_id = {f"HOLE-{h['id']}": h for h in holes}

        # Map: diameter -> list of feature_ids sharing that diameter
        self._holes_by_diameter = {}
        for h in holes:
            d = h.get("diameter")
            fid = f"HOLE-{h['id']}"
            self._holes_by_diameter.setdefault(d, []).append(fid)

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

        # Gate 1: Feature existence check
        for callout in spec.get("callouts", []):
            fid = callout.get("feature_id")
            if not fid:
                continue
            if fid not in self._hole_by_id:
                return {
                    "status": "REJECT",
                    "reason": f"Nonexistent feature: {fid}",
                }

        # Gate 2: Feature spatial-uniqueness check (ADDED A8-remediation)
        #
        # Problem: the reference plate has 4 identical D=10 holes (H1–H4).
        # If the DrawingSpec references HOLE-H1 but provides no spatial
        # disambiguation, the renderer will find 4 equally-valid candidates
        # and return AMBIGUOUS — silently producing an unattached callout.
        # The validator must catch this BEFORE rendering.
        #
        # A callout referencing an ambiguous feature may still PASS if:
        #   (a) The callout includes a `position_hint` dict with center
        #       coordinates that uniquely identify which physical instance
        #       the LLM intends, OR
        #   (b) The callout sets `requires_engineer_review: true`, explicitly
        #       escalating the ambiguity to a human reviewer.
        #
        # Without either, the proposal is REJECTED.
        for callout in spec.get("callouts", []):
            fid = callout.get("feature_id")
            if not fid or fid not in self._hole_by_id:
                continue  # Already handled above

            hole = self._hole_by_id[fid]
            diameter = hole.get("diameter")
            siblings = self._holes_by_diameter.get(diameter, [])

            if len(siblings) > 1:
                # This diameter is shared by multiple holes — potentially ambiguous
                has_position_hint = bool(callout.get("position_hint"))
                has_engineer_review = bool(
                    callout.get("requires_engineer_review")
                    or spec.get("automation_metadata", {}).get("requires_engineer_review")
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

        # Gate 3: Dimension consistency check
        overall = self.evidence.get("geometry", {}).get("overall", {})
        expected_len   = overall.get("length_x")
        expected_width = overall.get("width_y")
        expected_thick = overall.get("thickness_z")

        for dim in spec.get("dimensions", []):
            sem = dim.get("source_reference", {}).get("semantic")
            val = dim.get("expected_value")

            if sem == "OVERALL_BOUNDING_DIMENSION_X" and val != expected_len:
                return {
                    "status": "REJECT",
                    "reason": f"Wrong dimension {sem}: {val} != {expected_len}",
                }
            if sem == "OVERALL_BOUNDING_DIMENSION_Y" and val != expected_width:
                return {
                    "status": "REJECT",
                    "reason": f"Wrong dimension {sem}: {val} != {expected_width}",
                }
            if sem == "OVERALL_BOUNDING_DIMENSION_Z" and val != expected_thick:
                return {
                    "status": "REJECT",
                    "reason": f"Wrong dimension {sem}: {val} != {expected_thick}",
                }

            # Gate 4: Tolerance guard
            if dim.get("tolerance"):
                if not spec.get("automation_metadata", {}).get("requires_engineer_review"):
                    return {
                        "status": "REJECT",
                        "reason": "Unsupported tolerance claimed without engineer review flag",
                    }

            # Gate 5: Topology reference guard
            if dim.get("source_reference", {}).get("type") == "implementation":
                return {
                    "status": "REJECT",
                    "reason": f"Raw implementation reference used in {sem}",
                }

        # Gate 6: Valid-assumption passthrough
        # If the LLM correctly flags engineer review, treat it as a PASS.
        # The human review requirement has already been recorded in the spec.
        _ = spec.get("automation_metadata", {}).get("requires_engineer_review")

        return {"status": "PASS", "reason": "Evidence consistent"}

    # ------------------------------------------------------------------
    # Introspection helpers (for tests / reporting)
    # ------------------------------------------------------------------

    def get_hole_ids(self):
        """Return set of all known hole feature IDs from evidence."""
        return set(self._hole_by_id.keys())

    def is_geometrically_unique(self, feature_id):
        """
        Return True if the named hole has a diameter that no other hole
        in evidence shares (i.e., it would have exactly one renderer candidate).
        """
        if feature_id not in self._hole_by_id:
            return False
        d = self._hole_by_id[feature_id].get("diameter")
        return len(self._holes_by_diameter.get(d, [])) == 1


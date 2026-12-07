import os
import sys
import json
import re

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from hole_callouts import bolt_circle_for, callout_text, hole_groups  # noqa: E402
import time
import hashlib

def _sanitize_text(val, secrets=None):
    """Sanitize strings by redacting secret API keys or credentials."""
    if not val:
        return ""
    s = str(val)
    if secrets:
        for sec in secrets:
            if sec and isinstance(sec, str):
                s = s.replace(sec, "[REDACTED]")
    return s

def _request_timeout(default=60.0):
    """Per-request read timeout in seconds (env GEMINI_REQUEST_TIMEOUT; larger models can need >60 s)."""
    try:
        value = float(os.environ.get("GEMINI_REQUEST_TIMEOUT", default))
    except ValueError:
        return default
    return value if value > 0 else default


def _strip_code_fences(raw_text):
    """Remove a surrounding markdown code fence (```json ... ```) if present."""
    text = (raw_text or "").strip()
    if text.startswith("```json"):
        text = text[7:]
    elif text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    return text.strip()


class BaseLLMProvider:
    """Base interface for all LLM providers in the CAD harness."""
    def generate_drawingspec(self, context, request):
        raise NotImplementedError

    def get_provider_status(self):
        raise NotImplementedError

    def get_last_trace(self):
        return getattr(self, "last_execution_trace", None)

class MockLLMProvider(BaseLLMProvider):
    def __init__(self, mode="valid_output"):
        """
        mode controls the mock LLM output.
        Supported modes:
        - valid_output            : Valid DrawingSpec; callout refs HOLE-H1 with
                                    requires_engineer_review: true (correct, since
                                    4 identical D=10 holes are ambiguous by diameter).
        - wrong_dimension         : DrawingSpec with length = 130 (wrong).
        - nonexistent_feature     : DrawingSpec calling HOLE-H99 (does not exist).
        - unsupported_tolerance   : DrawingSpec claiming ±0.1mm without review flag.
        - invalid_reference       : DrawingSpec using raw Edge99 reference.
        - valid_assumption        : DrawingSpec with explicit datum assumption + review flag.
        - ambiguous_hole          : HOLE-H1 callout without review flag (alias: ambiguous_no_review).
        - ambiguous_no_review     : HOLE-H1 callout, 4 identical holes, no review flag → REJECT.
        - ambiguous_with_review   : HOLE-H1 callout, review flag set → PASS (correct escalation).
        - unique_hole             : Hypothetical single D=12 hole (unique) → PASS without review.
        - malformed_json          : Returns invalid JSON → REJECT.
        """
        self.mode = mode
        self.last_execution_trace = None

    def generate_drawingspec(self, context, request):
        if self.mode == "malformed_json":
            self.last_execution_trace = {
                "provider_type": "MOCK",
                "provider_name": "MockLLMProvider",
                "mode": self.mode,
                "is_real_model": False,
                "requested_model": None,
                "succeeded_model": "mock",
                "attempts": [],
                "total_latency_seconds": 0.0,
                "prompt_sha256": None,
                "request_sha256": hashlib.sha256(json.dumps(request, sort_keys=True).encode("utf-8")).hexdigest() if request else None,
                "response_metadata": {
                    "model_version": "mock-simulation",
                    "response_id": None,
                    "finish_reason": "STOP",
                    "usage_metadata": None
                },
                "raw_envelope_captured": False,
                "unstripped_text_captured": True,
                "unstripped_text": "{ invalid json",
                "raw_response_envelope": None,
                "reproducibility_disclaimer": "Deterministic simulation mode. No external API calls made."
            }
            return "{ invalid json"

        reference_spec = (context or {}).get("trusted_reference_spec") if isinstance(context, dict) else None
        if reference_spec:
            # Context-driven proposal: derive the DrawingSpec from the trusted
            # evidence actually supplied for this part (A10). The mode
            # mutations below are applied on top of it.
            spec = build_drawingspec_from_evidence(reference_spec, request, generated_by="mock_llm")
        else:
            spec = _legacy_a4_plate_spec()

        self._apply_mode(spec)

        raw_spec_str = json.dumps(spec, indent=2)
        self.last_execution_trace = self._mock_trace(request, raw_spec_str)
        return raw_spec_str

    def _apply_mode(self, spec):
        dims = spec.get("dimensions") or []
        callouts = spec.get("callouts") or []
        first_callout = callouts[0] if callouts else {}
        # Dimension-based mutations target the overall X dimension.
        x_dims = [d for d in dims if d.get("source_reference", {}).get("semantic") == "OVERALL_BOUNDING_DIMENSION_X"]
        first_dim = x_dims[0] if x_dims else (dims[0] if dims else None)

        if self.mode == "wrong_dimension" and first_dim is not None:
            first_dim["expected_value"] = float(first_dim.get("expected_value") or 0.0) + 10.0
            # Allow callout through Gate 2 so the dimension gate fires
            first_callout["requires_engineer_review"] = True

        if self.mode == "nonexistent_feature" and callouts:
            first_callout["feature_id"] = "HOLE-H99"

        if self.mode == "unsupported_tolerance" and first_dim is not None:
            first_dim["tolerance"] = {"type": "symmetric", "value": 0.1}
            first_callout["requires_engineer_review"] = True

        if self.mode == "invalid_reference" and first_dim is not None:
            first_dim["source_reference"] = {"type": "implementation", "value": "Edge99"}
            first_callout["requires_engineer_review"] = True

        if self.mode == "valid_assumption":
            spec["automation_metadata"]["requires_engineer_review"] = True
            spec["metadata"]["datum_assumption"] = "Assumed Datum A is bottom face"

        # valid_output: escalate to engineer review (conservative default).
        if self.mode in ("valid_output", "ambiguous_with_review", "unique_hole"):
            spec["automation_metadata"]["requires_engineer_review"] = True

        # ambiguous_no_review / ambiguous_hole: strip every disambiguation aid
        # so the EvidenceValidator spatial-uniqueness gate must decide.
        if self.mode in ("ambiguous_hole", "ambiguous_no_review"):
            spec["automation_metadata"]["requires_engineer_review"] = False
            for c in callouts:
                c.pop("position_hint", None)
                c.pop("requires_engineer_review", None)

    def _mock_trace(self, request, raw_spec_str):
        return {
            "provider_type": "MOCK",
            "provider_name": "MockLLMProvider",
            "mode": self.mode,
            "is_real_model": False,
            "requested_model": None,
            "succeeded_model": "mock",
            "attempts": [],
            "total_latency_seconds": 0.0,
            "prompt_sha256": None,
            "request_sha256": hashlib.sha256(json.dumps(request, sort_keys=True).encode("utf-8")).hexdigest() if request else None,
            "response_metadata": {
                "model_version": "mock-simulation",
                "response_id": None,
                "finish_reason": "STOP",
                "usage_metadata": None
            },
            "raw_envelope_captured": False,
            "unstripped_text_captured": True,
            "unstripped_text": raw_spec_str,
            "raw_response_envelope": None,
            "reproducibility_disclaimer": "Deterministic simulation mode. No external API calls made."
        }

    def get_provider_status(self):
        return {
            "type": "MOCK",
            "provider_name": "MockLLMProvider",
            "mode": self.mode,
            "is_real_model": False,
            "note": "Deterministic simulation for pipeline validation. No external API calls made."
        }


def _legacy_a4_plate_spec():
    """Hardcoded A4 plate proposal used when no evidence context is supplied (unit tests)."""
    return {
            "metadata": {
                "version": "1.0",
                "part_name": "A4_Prototype_Reference_Plate"
            },
            "title_block": {
                "revision": "B",
                "drawing_number": "DWG-A8-001",
                "part_name": "A4_Prototype_Reference_Plate"
            },
            "views": [
                {
                    "view_id": "TOP",
                    "view_type": "orthographic",
                    "direction": [0.0, 0.0, 1.0],
                    "required": True
                }
            ],
            "dimensions": [
                {
                    "dimension_id": "DIM-001",
                    "dimension_type": "linear",
                    "target_view": "TOP",
                    "source_reference": {
                        "type": "semantic",
                        "semantic": "OVERALL_BOUNDING_DIMENSION_X"
                    },
                    "expected_value": 120.0
                }
            ],
            "callouts": [
                {
                    "callout_id": "CALL-001",
                    "feature_id": "HOLE-H1",
                    "callout_type": "hole_diameter",
                    "target_view": "TOP",
                    "nominal_size": 10.0,
                    "displayed_text": "4x \u00d810.0 THRU",
                    "automation_status": "PROVEN_IN_A5"
                }
            ],
            "validation_requirements": {
                "required_views": ["TOP"],
                "required_title_block_fields": ["revision", "drawing_number", "part_name"]
            },
            "automation_metadata": {
                "generated_by": "mock_llm",
                "confidence_score": 0.95,
                "requires_engineer_review": False
            }
        }


def _hole_sort_key(h):
    d = h.get("diameter")
    return (d is None, d if d is not None else 0.0, str(h.get("type")), h.get("counterbore_diameter") or 0.0,
            h.get("countersink_diameter") or 0.0)


def _fmt_mm(value):
    """Format a millimetre value the way callouts display it (10 -> '10.0')."""
    return f"{float(value):.1f}"


def _find_pocket(features):
    pockets = [
        (k, v) for k, v in (features or {}).items()
        if isinstance(v, dict) and "pocket" in str(v.get("type", "")).lower()
    ]
    return pockets[0] if len(pockets) == 1 else (None, None)


def evidence_vocabulary(reference_spec):
    """
    Summarise what a DrawingSpec may legally reference for this part:
    semantic dimension IDs with their trusted values, hole feature IDs with
    centres, and groups of holes that are ambiguous by diameter.
    """
    geometry = (reference_spec or {}).get("geometry", {})
    overall = geometry.get("overall", {})
    features = geometry.get("features", {})

    semantics = {}
    for sem, key in (("OVERALL_BOUNDING_DIMENSION_X", "length_x"),
                     ("OVERALL_BOUNDING_DIMENSION_Y", "width_y"),
                     ("OVERALL_BOUNDING_DIMENSION_Z", "thickness_z")):
        if key in overall:
            semantics[sem] = overall[key]
    _, pocket = _find_pocket(features)
    if pocket:
        for sem, key in (("POCKET_BOUNDING_X", "length_x"),
                         ("POCKET_BOUNDING_Y", "width_y"),
                         ("POCKET_BOUNDING_Z", "depth_z")):
            if key in pocket:
                semantics[sem] = pocket[key]

    holes = []
    by_diameter = {}
    for h in features.get("holes", []) or []:
        fid = f"HOLE-{h['id']}"
        holes.append({
            "feature_id": fid,
            "diameter": h.get("diameter"),
            "type": h.get("type"),
            "center_x": h.get("center_x"),
            "center_y": h.get("center_y"),
        })
        by_diameter.setdefault(h.get("diameter"), []).append(fid)

    hole_specs = {f"HOLE-{h['id']}": h for h in features.get("holes", []) or []}
    callout_groups = []
    for fids in sorted(hole_groups(features.get("holes", []) or []).values(), key=lambda f: _hole_sort_key(hole_specs[f[0]])):
        anchor = hole_specs[fids[0]]
        callout_groups.append({
            "feature_ids": fids, "anchor": fids[0], "diameter": anchor.get("diameter"),
            "type": anchor.get("type"), "center_x": anchor.get("center_x"), "center_y": anchor.get("center_y"),
            "displayed_text": callout_text(anchor, len(fids), bolt_circle_for(fids[0], features)),
        })

    return {
        "semantic_dimensions": semantics,
        "holes": holes,
        "holes_by_diameter": by_diameter,
        "callout_groups": callout_groups,
        "positions": position_plan(overall, _located_features(features)),
        "step_dimensions": step_dimension_plan(overall, features),
        "feature_dimensions": feature_dimension_plan(features),
        "pitch_options": pitch_options(holes),
        "notes": note_plan(features),
    }


def step_dimension_plan(overall, features):
    """
    Step dimensions for stepped parts: for every step below the full part
    thickness, its height above the part bottom and its length along X. Steps
    at full thickness are already defined by the overall and lower-step sizes.
    """
    plan = []
    thickness = overall.get("thickness_z")
    for st in sorted((features or {}).get("steps") or [], key=lambda st: str(st.get("step_id"))):
        sid, h = st.get("step_id"), st.get("height_z")
        if not sid or h is None or (thickness is not None and float(h) >= float(thickness)):
            continue
        plan.append({"semantic": "STEP_HEIGHT_Z", "feature_id": sid, "value": float(h)})
        if st.get("length_x") is not None:
            plan.append({"semantic": "STEP_LENGTH_X", "feature_id": sid, "value": float(st["length_x"])})
    return plan


def hole_position_plan(overall, holes):
    """Position plan for holes only (see position_plan)."""
    return position_plan(overall, [dict(h, prefix="HOLE") for h in holes])


def _centred_bolt_circle_holes(features):
    """Ids of bolt-circle holes whose pattern centre is itself a hole or boss centre.

    Such a pattern is fully defined by its centre feature (located normally) and the
    PCD in the callout, so its holes need no position dimensions of their own.
    """
    centres = [(h.get("center_x"), h.get("center_y")) for h in features.get("holes", []) or []]
    centres += [(b.get("center_x"), b.get("center_y")) for b in features.get("bosses", []) or []]
    skip = set()
    for bc in features.get("bolt_circles", []) or []:
        cx, cy = bc.get("center_x"), bc.get("center_y")
        if cx is None or cy is None:
            continue
        if any(x is not None and y is not None and abs(float(x) - float(cx)) < 1e-6 and abs(float(y) - float(cy)) < 1e-6
               for x, y in centres):
            skip.update(bc.get("hole_ids") or [])
    return skip


def _located_features(features):
    """Holes, bosses and slots as locatable items for position_plan."""
    items = []
    on_centred_pcd = _centred_bolt_circle_holes(features)
    for h in features.get("holes", []) or []:
        if h.get("id") in on_centred_pcd:
            continue
        items.append({"feature_id": f"HOLE-{h['id']}", "prefix": "HOLE",
                      "center_x": h.get("center_x"), "center_y": h.get("center_y")})
    for b in features.get("bosses", []) or []:
        items.append({"feature_id": f"BOSS-{b['id']}", "prefix": "BOSS",
                      "center_x": b.get("center_x"), "center_y": b.get("center_y")})
    for sl in features.get("slots", []) or []:
        axis = str(sl.get("axis", "X")).upper()
        items.append({"feature_id": f"SLOT-{sl['id']}", "prefix": "SLOT",
                      "center_x": sl.get("center_x"), "center_y": sl.get("center_y"),
                      "slot_axis": axis, "ends": sl.get(f"end_center_{axis.lower()}")})
    return items


def position_plan(overall, located):
    """
    Minimal set of location dimensions that fixes every hole, boss and slot.

    One dimension per distinct locating coordinate on each axis, measured from
    the nearer part edge (datum MIN or MAX). The locating point is the centre
    of a hole or boss; for a slot it is the end-arc centre nearer the datum
    (along the slot) or the slot centreline (across it). A symmetric 4-hole
    pattern therefore needs two X and two Y dimensions. Each dimension is
    anchored to the feature nearest the side of the plan view it is drawn on
    (X positions above the view, Y positions to its left), which keeps
    extension lines short.
    """
    plan = []
    for axis, ext_key, org_key, other, prefer_high in (("X", "length_x", "origin_x", "center_y", True),
                                                       ("Y", "width_y", "origin_y", "center_x", False)):
        origin = float(overall.get(org_key, 0.0))
        extent = overall.get(ext_key)
        far = origin + float(extent) if extent is not None else None
        seen = {}
        for f in located:
            if f.get("slot_axis") == axis and f.get("ends") and len(f["ends"]) == 2:
                cands = [(min(f["ends"]), "MIN", min(f["ends"]) - origin)]
                if far is not None:
                    cands.append((max(f["ends"]), "MAX", far - max(f["ends"])))
            else:
                c = f.get(f"center_{axis.lower()}")
                if c is None:
                    continue
                c = float(c)
                cands = [(c, "MIN", c - origin)] + ([(c, "MAX", far - c)] if far is not None else [])
            coord, datum, value = min(cands, key=lambda t: (t[2], t[1] != "MIN"))
            o = float(f.get(other) or 0.0)
            rank = (-o if prefer_high else o, f["feature_id"])
            key = round(coord, 6)
            if key not in seen or rank < seen[key][0]:
                seen[key] = (rank, f["prefix"], f["feature_id"], datum, value)
        for coord in sorted(seen):
            _, prefix, fid, datum, value = seen[coord]
            plan.append({"semantic": f"{prefix}_POSITION_{axis}", "feature_id": fid,
                         "datum": datum, "value": round(value, 6)})
    return plan


def feature_dimension_plan(features):
    """Size dimensions for bosses (diameter, height; FRONT view) and slots (width, centre distance; TOP)."""
    plan = []
    for b in features.get("bosses", []) or []:
        fid = f"BOSS-{b['id']}"
        if b.get("diameter") is not None:
            plan.append({"semantic": "BOSS_DIAMETER", "feature_id": fid, "value": float(b["diameter"]), "view": "FRONT"})
        if b.get("height_z") is not None:
            plan.append({"semantic": "BOSS_HEIGHT_Z", "feature_id": fid, "value": float(b["height_z"]), "view": "FRONT"})
    for sl in features.get("slots", []) or []:
        fid = f"SLOT-{sl['id']}"
        if sl.get("center_distance") is not None:
            plan.append({"semantic": "SLOT_CENTER_DISTANCE", "feature_id": fid,
                         "value": float(sl["center_distance"]), "view": "TOP"})
        if sl.get("width") is not None:
            plan.append({"semantic": "SLOT_WIDTH", "feature_id": fid, "value": float(sl["width"]), "view": "TOP"})
    return plan


def pitch_options(holes):
    """Hole pairs on a common line (same X or same Y): candidates for HOLE_PITCH_X/Y."""
    opts = []
    for axis, line_key, along_key in (("X", "center_y", "center_x"), ("Y", "center_x", "center_y")):
        lines = {}
        for h in holes:
            if h.get(line_key) is not None and h.get(along_key) is not None:
                lines.setdefault(round(float(h[line_key]), 6), []).append(h)
        for members in lines.values():
            members.sort(key=lambda h: float(h[along_key]))
            for a, b in zip(members, members[1:]):
                opts.append({"semantic": f"HOLE_PITCH_{axis}", "feature_id": a["feature_id"],
                             "to_feature_id": b["feature_id"],
                             "value": round(abs(float(b[along_key]) - float(a[along_key])), 6)})
    return opts


def note_plan(features):
    """Sheet notes for edge treatments described in the evidence (corner fillets / chamfers)."""
    notes = []
    for key, feat in sorted((features or {}).items()):
        if not isinstance(feat, dict):
            continue
        kind = str(feat.get("type", "")).lower()
        count = feat.get("count")
        if count is None:
            m = re.match(r"\s*(\d+)", str(feat.get("edges", "")))
            count = int(m.group(1)) if m else None
        prefix = f"ALL {count} " if count else "ALL "
        if "fillet" in kind and feat.get("radius") is not None:
            r = float(feat["radius"])
            notes.append({"note_type": "corner_fillet", "feature_id": key, "size": r, "count": count,
                          "displayed_text": f"{prefix}OUTER VERTICAL CORNERS R{r:g}"})
        elif "chamfer" in kind and feat.get("size") is not None:
            c = float(feat["size"])
            notes.append({"note_type": "corner_chamfer", "feature_id": key, "size": c, "count": count,
                          "displayed_text": f"{prefix}OUTER VERTICAL CORNERS CHAMFER {c:g} x 45\u00b0"})
    for i, n in enumerate(notes):
        n["note_id"] = f"NOTE-{i + 1:03d}"
    return notes


def build_drawingspec_from_evidence(reference_spec, request=None, generated_by="deterministic_baseline"):
    """
    Deterministically derive a complete, evidence-consistent DrawingSpec for
    any part described by a reference_part_spec-shaped evidence file.

    Views: TOP (plan), FRONT (elevation) and an isometric for orientation.
    Dimensions: overall X/Y on TOP, overall Z on FRONT, pocket X/Y/Z when
    exactly one pocket exists, step height/length on FRONT for stepped parts,
    and hole-location dimensions on TOP. Callouts: one per distinct hole diameter,
    anchored to the lowest-ID hole via a position_hint.
    """
    request = request or {}
    meta = (reference_spec or {}).get("metadata", {})
    part_name = meta.get("part_name") or request.get("part_name") or "UNNAMED_PART"
    vocab = evidence_vocabulary(reference_spec)
    sem = vocab["semantic_dimensions"]

    views = [
        {"view_id": "TOP", "view_type": "orthographic", "direction": [0.0, 0.0, 1.0], "required": True},
        {"view_id": "FRONT", "view_type": "orthographic", "direction": [0.0, -1.0, 0.0], "required": True},
        {"view_id": "ISO", "view_type": "isometric", "direction": [1.0, -1.0, 1.0], "required": False},
    ]

    dims = []
    plan = [
        ("OVERALL_BOUNDING_DIMENSION_X", "overall_length", "TOP"),
        ("OVERALL_BOUNDING_DIMENSION_Y", "overall_width", "TOP"),
        ("OVERALL_BOUNDING_DIMENSION_Z", "overall_thickness", "FRONT"),
        ("POCKET_BOUNDING_X", "pocket_length", "TOP"),
        ("POCKET_BOUNDING_Y", "pocket_width", "TOP"),
        ("POCKET_BOUNDING_Z", "pocket_depth", "FRONT"),
    ]
    for semantic, dim_type, view in plan:
        if semantic not in sem:
            continue
        dims.append({
            "dimension_id": f"DIM-{len(dims) + 1:03d}",
            "dimension_type": dim_type,
            "target_view": view,
            "source_reference": {"type": "semantic", "semantic": semantic},
            "expected_value": float(sem[semantic]),
            "units": "mm",
        })
    for st in vocab["step_dimensions"]:
        dims.append({
            "dimension_id": f"DIM-{len(dims) + 1:03d}",
            "dimension_type": "step_height" if st["semantic"] == "STEP_HEIGHT_Z" else "step_length",
            "target_view": "FRONT",
            "source_reference": {"type": "semantic", "semantic": st["semantic"], "feature_id": st["feature_id"]},
            "expected_value": st["value"],
            "units": "mm",
        })
    for fd in vocab["feature_dimensions"]:
        dims.append({
            "dimension_id": f"DIM-{len(dims) + 1:03d}",
            "dimension_type": fd["semantic"].lower(),
            "target_view": fd["view"],
            "source_reference": {"type": "semantic", "semantic": fd["semantic"], "feature_id": fd["feature_id"]},
            "expected_value": fd["value"],
            "units": "mm",
        })
    for pos in vocab["positions"]:
        dims.append({
            "dimension_id": f"DIM-{len(dims) + 1:03d}",
            "dimension_type": pos["semantic"].lower(),
            "target_view": "TOP",
            "source_reference": {"type": "semantic", "semantic": pos["semantic"],
                                 "feature_id": pos["feature_id"], "datum": pos["datum"]},
            "expected_value": float(pos["value"]),
            "units": "mm",
        })

    callouts = []
    for group in vocab["callout_groups"]:
        if group["diameter"] is None:
            continue
        callout = {
            "callout_id": f"CALL-{len(callouts) + 1:03d}",
            "feature_id": group["anchor"],
            "callout_type": "hole_diameter",
            "target_view": "TOP",
            "nominal_size": float(group["diameter"]),
            "displayed_text": group["displayed_text"],
            "applies_to": list(group["feature_ids"]),
        }
        if group.get("center_x") is not None and group.get("center_y") is not None:
            callout["position_hint"] = {"center_x": group["center_x"], "center_y": group["center_y"]}
        callouts.append(callout)

    return {
        "metadata": {
            "version": "1.0",
            "part_name": part_name,
            "units": "mm",
            "material_assumption": meta.get("material_assumption"),
            "process_assumption": meta.get("process_assumption"),
        },
        "title_block": {
            "part_name": part_name,
            "drawing_number": request.get("drawing_number") or "DWG-AUTO-001",
            "revision": request.get("revision") or "A",
            "units": "mm",
            "status": "PROTOTYPE",
        },
        "views": views,
        "dimensions": dims,
        "callouts": callouts,
        "notes": [dict(n) for n in vocab["notes"]],
        "validation_requirements": {
            "required_views": ["TOP", "FRONT"],
            "required_title_block_fields": ["revision", "drawing_number", "part_name"],
        },
        "automation_metadata": {
            "generated_by": generated_by,
            "confidence_score": 0.95,
            "requires_engineer_review": False,
        },
    }


# Sync GEMINI_API_KEY from Windows User registry if not populated in current process table
if "GEMINI_API_KEY" not in os.environ and sys.platform == "win32":
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Environment") as _k:
            _val, _ = winreg.QueryValueEx(_k, "GEMINI_API_KEY")
            if _val:
                os.environ["GEMINI_API_KEY"] = _val
    except Exception:
        pass


class RealLLMProvider(BaseLLMProvider):
    """
    Real LLM provider integration for A8.1 Real Model Evaluation.
    Connects to Gemini/OpenAI using standard environment variables with
    resilient fallback and evidence-constrained prompt enforcement.
    Fails closed if unconfigured without blocking the rest of the harness.
    """
    def __init__(self, model_name="gemini-3.5-flash"):
        self.model_name = model_name
        self.api_key = (
            os.environ.get("GEMINI_API_KEY")
            or os.environ.get("GOOGLE_API_KEY")
            or os.environ.get("OPENAI_API_KEY")
        )
        if os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"):
            self.provider_kind = "gemini"
        elif os.environ.get("OPENAI_API_KEY"):
            self.provider_kind = "openai"
        else:
            self.provider_kind = None
        self.last_execution_trace = None

    def is_available(self):
        return bool(self.api_key)

    def get_provider_status(self):
        status = {
            "type": "REAL" if self.is_available() else "UNAVAILABLE",
            "provider_name": f"RealLLMProvider ({self.provider_kind or 'unconfigured'})",
            "model_name": self.model_name,
            "is_real_model": True,
            "available": self.is_available(),
            "note": (
                f"Configured via {self.provider_kind.upper()}_API_KEY"
                if self.is_available()
                else "No LLM API key detected in environment (checked GEMINI_API_KEY, GOOGLE_API_KEY, OPENAI_API_KEY)."
            )
        }
        if self.last_execution_trace:
            status["last_trace_summary"] = {
                "succeeded_model": self.last_execution_trace.get("succeeded_model"),
                "total_latency_seconds": self.last_execution_trace.get("total_latency_seconds"),
                "raw_envelope_captured": self.last_execution_trace.get("raw_envelope_captured", False),
                "unstripped_text_captured": self.last_execution_trace.get("unstripped_text_captured", False)
            }
        return status

    def generate_drawingspec(self, context, request):
        if not self.is_available():
            raise RuntimeError(
                "Real LLM access unavailable: No API key found in environment. "
                "Set GEMINI_API_KEY or GOOGLE_API_KEY, or use MockLLMProvider for deterministic execution."
            )

        # Load system rules from drawingspec_generation_prompt.md
        prompt_file = os.path.join(
            os.path.dirname(__file__), "..", "prompts", "drawingspec_generation_prompt.md"
        )
        system_rules = ""
        if os.path.exists(prompt_file):
            with open(prompt_file, "r", encoding="utf-8") as f:
                system_rules = f.read()

        full_prompt = build_real_llm_prompt(system_rules, context, request)

        prompt_sha256 = hashlib.sha256(full_prompt.encode("utf-8")).hexdigest()
        request_sha256 = hashlib.sha256(json.dumps(request, sort_keys=True).encode("utf-8")).hexdigest() if request else None

        # Initialize trace structure
        trace = {
            "provider_type": "REAL",
            "provider_name": f"RealLLMProvider ({self.provider_kind or 'unconfigured'})",
            "requested_model": self.model_name,
            "provider_kind": self.provider_kind,
            "prompt_sha256": prompt_sha256,
            "request_sha256": request_sha256,
            "attempts": [],
            "succeeded_model": None,
            "total_latency_seconds": 0.0,
            "response_metadata": {
                "model_version": None,
                "response_id": None,
                "finish_reason": None,
                "usage_metadata": None,
            },
            "raw_envelope_captured": False,
            "unstripped_text_captured": False,
            "raw_response_envelope": None,
            "unstripped_text": None,
            "reproducibility_disclaimer": (
                "Saved trace and hashes provide execution provenance but do not guarantee bitwise reproducibility across API versions or non-deterministic sampling."
            )
        }
        self.last_execution_trace = trace

        if self.provider_kind == "gemini":
            import requests

            candidates = [self.model_name]
            for fallback in ["gemini-3.6-flash", "gemini-3.5-flash-lite", "gemini-flash-latest"]:
                if fallback not in candidates:
                    candidates.append(fallback)

            last_error = None
            t_start_all = time.perf_counter()

            for attempt_idx, model in enumerate(candidates, start=1):
                payload = {
                    "contents": [{"parts": [{"text": full_prompt}]}],
                    "generationConfig": {
                        "temperature": 0.0,
                        "responseMimeType": "application/json"
                    }
                }
                # Credentials travel in a header, never in the URL, so they cannot
                # leak through exception messages or proxy logs.
                safe_endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
                headers = {"Content-Type": "application/json", "x-goog-api-key": self.api_key}

                attempt_record = {
                    "attempt": attempt_idx,
                    "model": model,
                    "endpoint": safe_endpoint,
                    "http_status": None,
                    "status": "ATTEMPTED",
                    "latency_seconds": 0.0,
                    "error_message": None
                }

                t_start_attempt = time.perf_counter()
                try:
                    resp = requests.post(safe_endpoint, json=payload, headers=headers, timeout=_request_timeout())
                    attempt_record["latency_seconds"] = round(time.perf_counter() - t_start_attempt, 4)
                    attempt_record["http_status"] = resp.status_code

                    if resp.status_code == 200:
                        try:
                            data = resp.json()

                            trace["response_metadata"]["model_version"] = data.get("modelVersion")
                            trace["response_metadata"]["response_id"] = data.get("responseId")
                            trace["response_metadata"]["usage_metadata"] = data.get("usageMetadata")

                            candidates_list = data.get("candidates", [])
                            if candidates_list and isinstance(candidates_list, list):
                                first_cand = candidates_list[0]
                                trace["response_metadata"]["finish_reason"] = first_cand.get("finishReason")
                                content_parts = first_cand.get("content", {}).get("parts", [])
                                if content_parts and "text" in content_parts[0]:
                                    raw_text = content_parts[0]["text"]
                                    attempt_record["status"] = "SUCCESS"
                                    trace["attempts"].append(attempt_record)
                                    trace["succeeded_model"] = model
                                    trace["total_latency_seconds"] = round(time.perf_counter() - t_start_all, 4)
                                    trace["raw_response_envelope"] = data
                                    trace["raw_envelope_captured"] = True
                                    trace["unstripped_text"] = raw_text
                                    trace["unstripped_text_captured"] = True
                                    return _strip_code_fences(raw_text)
                            raise ValueError("Gemini response missing candidate text part")
                        except Exception as parse_err:
                            err_msg = _sanitize_text(f"Failed to extract candidate content: {parse_err}", [self.api_key])
                            attempt_record["status"] = "UNPARSEABLE_RESPONSE"
                            attempt_record["error_message"] = err_msg
                            last_error = f"Unparseable 200 response from {model}: {err_msg}"
                            trace["attempts"].append(attempt_record)
                            continue

                    elif resp.status_code in (429, 503):
                        snippet = _sanitize_text(resp.text[:120], [self.api_key])
                        attempt_record["status"] = f"BUSY_{resp.status_code}"
                        attempt_record["error_message"] = f"HTTP {resp.status_code}: {snippet}"
                        last_error = f"HTTP {resp.status_code} ({model} busy): {snippet}"
                        trace["attempts"].append(attempt_record)
                        time.sleep(1)
                        continue
                    else:
                        snippet = _sanitize_text(resp.text[:150], [self.api_key])
                        attempt_record["status"] = f"HTTP_{resp.status_code}"
                        attempt_record["error_message"] = f"HTTP {resp.status_code}: {snippet}"
                        last_error = f"HTTP {resp.status_code} from {model}: {snippet}"
                        trace["attempts"].append(attempt_record)

                except Exception as e:
                    attempt_record["latency_seconds"] = round(time.perf_counter() - t_start_attempt, 4)
                    err_msg = _sanitize_text(str(e), [self.api_key])
                    attempt_record["status"] = "EXCEPTION"
                    attempt_record["error_message"] = err_msg
                    last_error = f"Exception calling {model}: {err_msg}"
                    trace["attempts"].append(attempt_record)

            trace["total_latency_seconds"] = round(time.perf_counter() - t_start_all, 4)
            raise RuntimeError(f"Real Gemini LLM call failed across candidate models: {last_error}")

        elif self.provider_kind == "openai":
            import urllib.request

            t_start_all = time.perf_counter()
            safe_endpoint = "https://api.openai.com/v1/chat/completions"
            attempt_record = {
                "attempt": 1,
                "model": "gpt-4o-mini",
                "endpoint": safe_endpoint,
                "http_status": None,
                "status": "ATTEMPTED",
                "latency_seconds": 0.0,
                "error_message": None
            }

            try:
                headers = {
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self.api_key}"
                }
                payload = {
                    "model": "gpt-4o-mini",
                    "messages": [
                        {"role": "system", "content": "You are a CAD drawing spec generator. Return JSON only."},
                        {"role": "user", "content": full_prompt}
                    ],
                    "temperature": 0.0
                }
                req = urllib.request.Request(
                    safe_endpoint,
                    data=json.dumps(payload).encode("utf-8"),
                    headers=headers
                )
                with urllib.request.urlopen(req, timeout=45) as resp:
                    attempt_record["latency_seconds"] = round(time.perf_counter() - t_start_all, 4)
                    attempt_record["http_status"] = getattr(resp, "status", 200)
                    attempt_record["status"] = "SUCCESS"
                    trace["attempts"].append(attempt_record)
                    trace["succeeded_model"] = "gpt-4o-mini"
                    trace["total_latency_seconds"] = attempt_record["latency_seconds"]

                    data = json.loads(resp.read().decode("utf-8"))
                    trace["raw_response_envelope"] = data
                    trace["raw_envelope_captured"] = True

                    trace["response_metadata"]["model_version"] = data.get("model")
                    trace["response_metadata"]["response_id"] = data.get("id")
                    trace["response_metadata"]["usage_metadata"] = data.get("usage")

                    choices = data.get("choices", [])
                    if choices:
                        first_choice = choices[0]
                        trace["response_metadata"]["finish_reason"] = first_choice.get("finish_reason")
                        raw_text = first_choice.get("message", {}).get("content", "")
                        trace["unstripped_text"] = raw_text
                        trace["unstripped_text_captured"] = True

                        return _strip_code_fences(raw_text)
                    else:
                        raise ValueError("OpenAI response contained no choices")
            except Exception as e:
                attempt_record["latency_seconds"] = round(time.perf_counter() - t_start_all, 4)
                trace["total_latency_seconds"] = attempt_record["latency_seconds"]
                err_msg = _sanitize_text(str(e), [self.api_key])
                attempt_record["status"] = "EXCEPTION"
                attempt_record["error_message"] = err_msg
                trace["attempts"].append(attempt_record)
                raise RuntimeError(f"Real OpenAI LLM call failed: {err_msg}")


_SCHEMA_SKELETON = {
    "metadata": {"version": "1.0", "part_name": "<part name from evidence>", "units": "mm",
                 "material_assumption": "<material_assumption from evidence metadata>"},
    "title_block": {"part_name": "<part name>", "drawing_number": "<from request>", "revision": "<from request>",
                    "units": "mm", "status": "PROTOTYPE"},
    "views": [
        {"view_id": "TOP", "view_type": "orthographic", "direction": [0.0, 0.0, 1.0], "required": True},
        {"view_id": "FRONT", "view_type": "orthographic", "direction": [0.0, -1.0, 0.0], "required": True},
        {"view_id": "ISO", "view_type": "isometric", "direction": [1.0, -1.0, 1.0], "required": False}
    ],
    "dimensions": [
        {
            "dimension_id": "DIM-001",
            "dimension_type": "linear",
            "target_view": "TOP",
            "source_reference": {"type": "semantic", "semantic": "<one of the ALLOWED dimension ids>"},
            "expected_value": 0.0,
            "units": "mm"
        }
    ],
    "callouts": [
        {
            "callout_id": "CALL-001",
            "feature_id": "<one of ALLOWED HOLE FEATURE IDS, e.g. HOLE-H1>",
            "callout_type": "hole_diameter",
            "target_view": "TOP",
            "nominal_size": 0.0,
            "displayed_text": "<N>x \u00d8<diameter> THRU",
            "position_hint": {"center_x": 0.0, "center_y": 0.0},
            "requires_engineer_review": False
        }
    ],
    "notes": [
        {"note_id": "NOTE-001", "note_type": "<from ALLOWED DRAWING NOTES>", "feature_id": "<evidence feature key>",
         "size": 0.0, "count": 0, "displayed_text": "<text listed in ALLOWED DRAWING NOTES>"}
    ],
    "validation_requirements": {
        "required_views": ["TOP", "FRONT"],
        "required_title_block_fields": ["revision", "drawing_number", "part_name"]
    },
    "automation_metadata": {"generated_by": "real_llm", "confidence_score": 0.0, "requires_engineer_review": False}
}


def build_real_llm_prompt(system_rules, context, request):
    """
    Build the constrained prompt. The allowed vocabulary (feature IDs,
    semantic dimension IDs and their trusted values, ambiguity groups) is
    derived from the trusted evidence in the context, so the prompt is
    correct for whichever part is being drawn rather than only the A4 plate.
    """
    context = context or {}
    reference_spec = context.get("trusted_reference_spec") or {}
    vocab = evidence_vocabulary(reference_spec)

    lines = ["## ALLOWED SEMANTIC DIMENSIONS (semantic id = trusted value in mm):"]
    if vocab["semantic_dimensions"]:
        for sem, val in vocab["semantic_dimensions"].items():
            lines.append(f"- {sem} = {val}")
    else:
        lines.append("- (none available: emit no dimensions)")

    lines.append("")
    lines.append("## ALLOWED HOLE FEATURE IDS (always use the full 'HOLE-' prefixed id):")
    if vocab["holes"]:
        for h in vocab["holes"]:
            lines.append(
                f"- {h['feature_id']}: diameter {h['diameter']} mm, type {h['type']}, "
                f"center ({h['center_x']}, {h['center_y']})"
            )
        lines.append("")
        lines.append("## REQUIRED HOLE CALLOUTS (one callout per group of identical holes; feature_id = the first "
                     "hole of the group, nominal_size = its diameter, position_hint = that hole's centre; every "
                     "number in displayed_text must be a trusted value, and depth / counterbore / countersink / "
                     "PCD values must be stated):")
        for g in vocab["callout_groups"]:
            lines.append(f"- feature_id={g['anchor']} covers {', '.join(g['feature_ids'])}: "
                         f"displayed_text='{g['displayed_text']}'")
    else:
        lines.append("- (none: emit no callouts)")

    if vocab["positions"]:
        lines.append("")
        lines.append("## ALLOWED POSITION DIMENSIONS (edge-to-feature distance, trusted value in mm):")
        lines.append("Use source_reference {\"type\": \"semantic\", \"semantic\": <id>, \"feature_id\": <feature>, "
                     "\"datum\": \"MIN\"|\"MAX\"} (MIN = part edge at the smallest coordinate). "
                     "Include all of these so every hole, boss and slot is located:")
        for pos in vocab["positions"]:
            lines.append(f"- {pos['semantic']} feature_id={pos['feature_id']} datum={pos['datum']} = {pos['value']}")
    if vocab["pitch_options"]:
        lines.append("")
        lines.append("## OPTIONAL HOLE PITCH DIMENSIONS (hole-to-hole; source_reference needs feature_id and "
                     "to_feature_id; may replace the edge position of the second hole):")
        for p in vocab["pitch_options"]:
            lines.append(f"- {p['semantic']} feature_id={p['feature_id']} to_feature_id={p['to_feature_id']} = {p['value']}")
    if vocab["feature_dimensions"]:
        lines.append("")
        lines.append("## ALLOWED BOSS / SLOT SIZE DIMENSIONS (trusted value in mm; source_reference needs feature_id):")
        for fd in vocab["feature_dimensions"]:
            lines.append(f"- {fd['semantic']} feature_id={fd['feature_id']} = {fd['value']} (view {fd['view']})")
    if vocab["notes"]:
        lines.append("")
        lines.append("## ALLOWED DRAWING NOTES (top-level 'notes' list; size must equal the evidence value):")
        for n in vocab["notes"]:
            lines.append(f"- note_type={n['note_type']} feature_id={n['feature_id']} size={n['size']} "
                         f"count={n['count']} displayed_text='{n['displayed_text']}'")

    if vocab["step_dimensions"]:
        lines.append("")
        lines.append("## ALLOWED STEP DIMENSIONS (trusted value in mm; source_reference needs feature_id):")
        for st in vocab["step_dimensions"]:
            lines.append(f"- {st['semantic']} feature_id={st['feature_id']} = {st['value']}")

    ambiguous = {d: f for d, f in vocab["holes_by_diameter"].items() if len(f) > 1}
    if ambiguous:
        lines.append("")
        lines.append("## AMBIGUITY RULE:")
        for d, fids in ambiguous.items():
            lines.append(
                f"- {len(fids)} holes share diameter {d} mm ({', '.join(fids)}). A callout referencing any "
                "of them MUST include a position_hint with that hole's exact trusted center_x/center_y, "
                "or set requires_engineer_review: true. Its displayed_text count must be "
                f"'{len(fids)}x'."
            )

    feedback = context.get("validator_feedback")
    feedback_block = ""
    if feedback:
        feedback_block = (
            "\n## PREVIOUS PROPOSAL WAS REJECTED BY THE DETERMINISTIC VALIDATOR:\n"
            f"Rejection reason: {feedback.get('rejection_reason')}\n"
            "Correct ONLY what the rejection reason identifies and return the full corrected DrawingSpec.\n"
        )

    # The evidence context is sent without the validator feedback block (already summarised above).
    context_for_prompt = {k: v for k, v in context.items() if k != "validator_feedback"}

    return (
        f"{system_rules}\n\n"
        "## REQUIRED FIELD NAMES:\n"
        "Use exactly these keys: requires_engineer_review (never engineer_review_required), "
        "feature_id, target_view, source_reference.semantic, expected_value, nominal_size, displayed_text.\n"
        "Every target_view must be the view_id of a view you declare in 'views'.\n"
        "Numeric fields (expected_value, nominal_size, position_hint.center_x/center_y, note size/count) "
        "must be JSON numbers such as 120.0, never strings such as \"120.0\".\n"
        "Declare the TOP, FRONT and ISO views. Leave out 'notes' or 'callouts' only if nothing is listed for them.\n\n"
        "## DRAWINGSPEC SCHEMA SKELETON (replace <> placeholders and the 0.0 / 0 example numbers with evidence values):\n"
        f"{json.dumps(_SCHEMA_SKELETON, indent=2)}\n\n"
        + "\n".join(lines) + "\n"
        + feedback_block + "\n"
        "## INPUT EVIDENCE CONTEXT:\n"
        f"{json.dumps(context_for_prompt, indent=2)}\n\n"
        "## USER REQUEST:\n"
        f"{json.dumps(request, indent=2)}\n\n"
        "Return ONLY valid JSON matching the schema."
    )


def get_llm_provider(provider_type="auto", mode="valid_output", model_name="gemini-3.5-flash"):
    """
    Factory function to obtain an LLM provider.
    - 'real': Enforces real model call; fails if key is missing.
    - 'mock': Enforces MockLLMProvider in requested mode.
    - 'auto': Uses real model if key is present, otherwise falls back to MockLLMProvider.
    """
    if provider_type == "real":
        p = RealLLMProvider(model_name=model_name)
        if not p.is_available():
            raise RuntimeError(
                "Real LLM requested but no API key is present in environment. "
                "To run with real LLM, export GEMINI_API_KEY. To run reproducibility demo, use provider='mock'."
            )
        return p
    elif provider_type == "auto":
        p = RealLLMProvider(model_name=model_name)
        if p.is_available():
            return p
        return MockLLMProvider(mode=mode)
    else:
        return MockLLMProvider(mode=mode)

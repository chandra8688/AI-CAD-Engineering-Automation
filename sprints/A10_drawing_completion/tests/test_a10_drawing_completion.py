"""
test_a10_drawing_completion.py — Sprint A10 regression tests
=============================================================

Covers the A10 "final drawing" work:
  1. EvidenceValidator hardening: callout size / instance count, position hints,
     unsupported semantics, undeclared views, gate ordering.
  2. Evidence-driven mock provider: proposals derived from the trusted evidence
     pass validation for both the A4 plate and the A9 stepped block.
  3. Evidence/geometry consistency gate (Phase 3b) fails closed before the LLM.
  4. Bounded repair loop: a rejected proposal is returned with the validator reason.
  5. End-to-end drawings: every annotation numerically VERIFIED, layout QA PASS,
     section view present, sheet preview (SVG/PDF/PNG) written, DXF leaders repaired.
  6. Preview helpers: DXF text cleanup and section hatching.
  7. Hole-position dimensions: edge-to-centre semantics (datum MIN/MAX) are
     validated against evidence, proposed by the mock, measured on the drawing
     and packed into shared dimension rows.
  8. Step dimensions: step height and length of stepped parts, validated against
     evidence steps and measured on the step face.
  9. Feature plate (bosses, slots, chamfers): boss/slot size and position
     semantics, boss-vs-hole classification, and the end-to-end drawing.
 10. Hole pitch: hole-to-hole dimensions validated and measured on the drawing.
 11. Edge-treatment notes: corner fillet/chamfer notes validated against the
     evidence and verified on the model.

End-to-end tests run FreeCAD through a subprocess (like the A8 demo tests) and are
skipped when the FreeCAD 1.1 interpreter cannot be located.
"""

import json
import os
import sys

import pytest

WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
A4_STEP = os.path.join(WORKSPACE_ROOT, "sprints", "A4_reference_drawing_workflow", "outputs", "reference_part.step")
A4_EVIDENCE = os.path.join(WORKSPACE_ROOT, "sprints", "A4_reference_drawing_workflow", "examples", "reference_part_spec.json")
A8_REQUEST = os.path.join(WORKSPACE_ROOT, "sprints", "A8_constrained_llm_drawingspec", "examples", "engineering_request.json")
A9_FIXTURES = os.path.join(WORKSPACE_ROOT, "sprints", "A9_generalization", "fixtures")
A9_STEP = os.path.join(A9_FIXTURES, "stepped_block.step")
A9_EVIDENCE = os.path.join(A9_FIXTURES, "stepped_block_spec.json")
A9_REQUEST = os.path.join(A9_FIXTURES, "engineering_request_stepped_block.json")
A10_FIXTURES = os.path.join(WORKSPACE_ROOT, "sprints", "A10_drawing_completion", "fixtures")
FP_STEP = os.path.join(A10_FIXTURES, "feature_plate.step")
FP_EVIDENCE = os.path.join(A10_FIXTURES, "feature_plate_spec.json")
FP_REQUEST = os.path.join(A10_FIXTURES, "engineering_request_feature_plate.json")
RENDERER = os.path.join(WORKSPACE_ROOT, "sprints", "A7_deterministic_renderer", "scripts", "renderer.py")

for sub in ("", os.path.join("sprints", "A8_constrained_llm_drawingspec", "scripts"),
            os.path.join("sprints", "A10_drawing_completion", "scripts")):
    path = os.path.join(WORKSPACE_ROOT, sub)
    if path not in sys.path:
        sys.path.insert(0, path)

import run_mvp_demo  # noqa: E402
from evidence_validator import EvidenceValidator  # noqa: E402
from llm_provider import (  # noqa: E402
    MockLLMProvider, build_drawingspec_from_evidence, build_real_llm_prompt, evidence_vocabulary,
    feature_dimension_plan, hole_position_plan, note_plan, pitch_options, step_dimension_plan,
)
from drawing_preview import _clean_text, _hatch  # noqa: E402

FREECAD_PY = run_mvp_demo.find_freecad_python()
needs_freecad = pytest.mark.skipif(not FREECAD_PY, reason="FreeCAD 1.1 interpreter not found")


def _load(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _a4_spec(**changes):
    """Evidence-derived A4 DrawingSpec (dict) with optional top-level overrides."""
    spec = build_drawingspec_from_evidence(_load(A4_EVIDENCE), _load(A8_REQUEST))
    spec.update(changes)
    return spec


# ----------------------------------------------------------------------------------
# 1. EvidenceValidator hardening
# ----------------------------------------------------------------------------------
class TestValidatorHardening:
    def setup_method(self):
        self.validator = EvidenceValidator(A4_EVIDENCE)

    def test_evidence_derived_spec_passes(self):
        result = self.validator.validate(json.dumps(_a4_spec()))
        assert result["status"] == "PASS", result

    @pytest.mark.parametrize("value", ["120.0", "120 mm", None, True])
    def test_non_numeric_expected_value_rejected_with_clear_reason(self, value):
        """Seen in the live Gemini run: a quoted value must not be reported as '120.0 != 120.0'."""
        spec = _a4_spec()
        spec["dimensions"][0]["expected_value"] = value
        result = self.validator.validate(json.dumps(spec))
        assert result["status"] == "REJECT"
        assert "expected_value must be a JSON number" in result["reason"], result["reason"]

    def test_wrong_nominal_size_rejected(self):
        spec = _a4_spec()
        spec["callouts"][0]["nominal_size"] = 12.0
        result = self.validator.validate(json.dumps(spec))
        assert result["status"] == "REJECT"
        assert "Wrong callout size" in result["reason"]

    def test_displayed_diameter_must_match_evidence(self):
        spec = _a4_spec()
        spec["callouts"][0]["displayed_text"] = spec["callouts"][0]["displayed_text"].replace("10.0", "12.0")
        result = self.validator.validate(json.dumps(spec))
        assert result["status"] == "REJECT"
        assert "Wrong callout" in result["reason"]

    def test_wrong_instance_count_rejected(self):
        spec = _a4_spec()
        spec["callouts"][0]["displayed_text"] = spec["callouts"][0]["displayed_text"].replace("4x", "3x")
        result = self.validator.validate(json.dumps(spec))
        assert result["status"] == "REJECT"
        assert "Wrong callout count" in result["reason"]

    def test_position_hint_mismatch_rejected(self):
        spec = _a4_spec()
        spec["callouts"][0]["position_hint"] = {"x": 999.0, "y": 999.0}
        result = self.validator.validate(json.dumps(spec))
        assert result["status"] == "REJECT"
        assert "POSITION_HINT" in result["reason"]

    def test_unsupported_semantic_rejected(self):
        spec = _a4_spec()
        spec["dimensions"][0]["source_reference"]["semantic"] = "FILLET_RADIUS_MAX"
        result = self.validator.validate(json.dumps(spec))
        assert result["status"] == "REJECT"
        assert "Unsupported semantic reference" in result["reason"]

    def test_undeclared_target_view_rejected(self):
        spec = _a4_spec()
        spec["dimensions"][0]["target_view"] = "LEFT_SIDE"
        result = self.validator.validate(json.dumps(spec))
        assert result["status"] == "REJECT"
        assert "LEFT_SIDE" in result["reason"]

    def test_non_object_json_rejected(self):
        result = self.validator.validate("[1, 2, 3]")
        assert result["status"] == "REJECT"
        assert "Malformed" in result["reason"]

    def test_dimension_error_reported_before_callout_error(self):
        """Gate order: a wrong dimension is the reported reason even if a callout is also wrong."""
        spec = _a4_spec()
        spec["dimensions"][0]["expected_value"] = 130.0
        spec["callouts"][0]["nominal_size"] = 12.0
        result = self.validator.validate(json.dumps(spec))
        assert result["status"] == "REJECT"
        assert result["reason"].startswith("Wrong dimension OVERALL_BOUNDING_DIMENSION_X")


# ----------------------------------------------------------------------------------
# 2. Evidence-driven mock provider
# ----------------------------------------------------------------------------------
class TestEvidenceDrivenMock:
    @pytest.mark.parametrize("evidence,request_path", [(A4_EVIDENCE, A8_REQUEST), (A9_EVIDENCE, A9_REQUEST)])
    def test_mock_valid_output_passes_for_each_part(self, evidence, request_path):
        context = {"trusted_reference_spec": _load(evidence)}
        spec_json = MockLLMProvider(mode="valid_output").generate_drawingspec(context, _load(request_path))
        assert EvidenceValidator(evidence).validate(spec_json)["status"] == "PASS"

    def test_mock_wrong_dimension_still_rejected(self):
        context = {"trusted_reference_spec": _load(A4_EVIDENCE)}
        spec_json = MockLLMProvider(mode="wrong_dimension").generate_drawingspec(context, _load(A8_REQUEST))
        result = EvidenceValidator(A4_EVIDENCE).validate(spec_json)
        assert result["status"] == "REJECT"
        assert "Wrong dimension" in result["reason"]

    def test_mock_ambiguous_without_review_rejected(self):
        context = {"trusted_reference_spec": _load(A4_EVIDENCE)}
        spec_json = MockLLMProvider(mode="ambiguous_hole").generate_drawingspec(context, _load(A8_REQUEST))
        result = EvidenceValidator(A4_EVIDENCE).validate(spec_json)
        assert result["status"] == "REJECT"
        assert "AMBIGUOUS_FEATURE" in result["reason"]

    def test_spec_uses_request_title_block(self):
        request = _load(A9_REQUEST)
        spec = build_drawingspec_from_evidence(_load(A9_EVIDENCE), request)
        for key in ("drawing_number", "revision"):
            if key in request:
                assert spec["title_block"][key] == request[key]


# ----------------------------------------------------------------------------------
# 3. Evidence / geometry consistency gate
# ----------------------------------------------------------------------------------
class TestEvidenceConsistency:
    def test_consistent_geometry_passes(self):
        geo = {
            "bounding_box": {"length_x": 120.0, "width_y": 80.0, "thickness_z": 20.0},
        }
        evidence = _load(A4_EVIDENCE)
        result = run_mvp_demo.check_evidence_consistency(dict(geo, holes=[
            {"diameter": h["diameter"], "center": [h["center_x"], h["center_y"], 20.0]}
            for h in evidence["geometry"]["features"]["holes"]
        ]), evidence)
        assert result["status"] == "CONSISTENT", result

    def test_bbox_mismatch_detected(self):
        geo = {"bounding_box": {"length_x": 100.0, "width_y": 60.0, "thickness_z": 40.0}, "holes": []}
        result = run_mvp_demo.check_evidence_consistency(geo, _load(A4_EVIDENCE))
        assert result["status"] == "MISMATCH"
        assert result["mismatches"]

    @needs_freecad
    def test_pipeline_fails_closed_on_wrong_evidence(self, tmp_path):
        code, run_data = run_mvp_demo.run_pipeline(
            step_path=A9_STEP, evidence_path=A4_EVIDENCE, request_path=A8_REQUEST,
            output_dir=str(tmp_path),
        )
        assert code == 1
        assert run_data["execution_status"] == "EVIDENCE_MISMATCH"
        assert not os.path.exists(tmp_path / "proposed_drawingspec.json"), "LLM must not be invoked"
        assert not os.path.exists(tmp_path / "mechanical_drawing.FCStd"), "Renderer must not be invoked"


# ----------------------------------------------------------------------------------
# 4. Bounded repair loop
# ----------------------------------------------------------------------------------
class _ScriptedProvider:
    """Returns a wrong proposal first, then a correct one once it sees validator feedback."""

    def __init__(self):
        self.contexts = []

    def get_provider_status(self):
        return {"provider_name": "scripted", "type": "test", "is_real_model": True, "note": "test double"}

    def get_last_trace(self):
        return None

    def generate_drawingspec(self, context, request):
        self.contexts.append(context)
        spec = build_drawingspec_from_evidence(context["trusted_reference_spec"], request)
        if "validator_feedback" not in context:
            spec["dimensions"][0]["expected_value"] += 10.0
        return json.dumps(spec)


@needs_freecad
class TestRepairLoop:
    def test_rejection_is_fed_back_and_repaired(self, tmp_path, monkeypatch):
        provider = _ScriptedProvider()
        monkeypatch.setattr(run_mvp_demo, "get_llm_provider", lambda **kw: provider)
        code, run_data = run_mvp_demo.run_pipeline(step_path=A4_STEP, output_dir=str(tmp_path))
        assert code == 0, run_data.get("validation_result")
        attempts = run_data["validation_attempts"]
        assert [a["status"] for a in attempts] == ["REJECT", "PASS"]
        feedback = provider.contexts[1]["validator_feedback"]
        assert "Wrong dimension" in feedback["rejection_reason"]
        assert os.path.exists(tmp_path / "validation_attempts.json")

    def test_zero_repair_attempts_fails_closed(self, tmp_path, monkeypatch):
        provider = _ScriptedProvider()
        monkeypatch.setattr(run_mvp_demo, "get_llm_provider", lambda **kw: provider)
        code, run_data = run_mvp_demo.run_pipeline(step_path=A4_STEP, output_dir=str(tmp_path),
                                                   max_repair_attempts=0)
        assert code == 1
        assert run_data["execution_status"] == "VALIDATION_REJECTED"
        assert len(provider.contexts) == 1
        assert not os.path.exists(tmp_path / "mechanical_drawing.FCStd")


# ----------------------------------------------------------------------------------
# 5. End-to-end drawings
# ----------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def a4_run(tmp_path_factory):
    if not FREECAD_PY:
        pytest.skip("FreeCAD 1.1 interpreter not found")
    out = tmp_path_factory.mktemp("a10_a4")
    code, run_data = run_mvp_demo.run_pipeline(step_path=A4_STEP, output_dir=str(out))
    return code, run_data, out


@pytest.fixture(scope="module")
def a9_run(tmp_path_factory):
    if not FREECAD_PY:
        pytest.skip("FreeCAD 1.1 interpreter not found")
    out = tmp_path_factory.mktemp("a10_a9")
    code, run_data = run_mvp_demo.run_pipeline(step_path=A9_STEP, evidence_path=A9_EVIDENCE,
                                               request_path=A9_REQUEST, output_dir=str(out))
    return code, run_data, out


def _annotations(run_data):
    return [r for r in run_data["render_validation"] if r["requirement_id"].startswith(("DIM-", "CALL-"))]


class TestEndToEndA4:
    def test_complete_and_verified(self, a4_run):
        code, run_data, _ = a4_run
        assert code == 0
        assert run_data["execution_status"] == "SUCCESS"
        assert run_data["drawing_completeness"] == "COMPLETE_VERIFIED"
        anns = _annotations(run_data)
        assert len(anns) == 11
        assert all(a["status"] == "VERIFIED" for a in anns), [(a["requirement_id"], a["status"]) for a in anns]

    def test_measured_values_match_evidence(self, a4_run):
        _, run_data, _ = a4_run
        measured = sorted(a["measured_value"] for a in _annotations(run_data) if a["requirement_id"].startswith("DIM-"))
        assert measured == pytest.approx(sorted([120.0, 80.0, 20.0, 60.0, 40.0, 10.0, 15.0, 15.0, 15.0, 15.0]), abs=1e-3)
        call = [a for a in _annotations(run_data) if a["requirement_id"].startswith("CALL-")][0]
        assert "4x" in call["rendered_text"] and "10" in call["rendered_text"]

    def test_pocket_depth_shown_in_section_view(self, a4_run):
        _, run_data, _ = a4_run
        summary = run_data["drawing_summary"]
        assert summary["section_lines"], "A section line must be drawn for the pocket depth"
        titles = [v.get("title", "") for v in summary["views"]]
        assert any(t.startswith("SECTION") for t in titles), titles

    def test_layout_qa_passes(self, a4_run):
        _, run_data, _ = a4_run
        layout = [r for r in run_data["render_validation"] if r["requirement_id"] == "LAYOUT_SHEET_CLEARANCE"]
        assert layout and layout[0]["status"] == "PASS", layout
        assert not run_data["drawing_summary"]["layout_issues"]

    def test_title_block_populated(self, a4_run):
        _, run_data, _ = a4_run
        tb = run_data["drawing_summary"]["title_block"]
        request = _load(A8_REQUEST)
        values = json.dumps(tb)
        assert run_data["drawing_summary"]["scale"] in values or "1:1" in values
        assert request["drawing_number"] in values
        assert request["revision"] in values

    def test_sheet_preview_written(self, a4_run):
        _, run_data, out = a4_run
        preview = run_data["rendered_artifacts"]["sheet_preview"]
        assert preview["status"] == "GENERATED", preview
        for key in ("svg", "pdf", "png"):
            assert preview[key] and os.path.getsize(preview[key]) > 1000, key
        with open(preview["pdf"], "rb") as f:
            assert f.read(5) == b"%PDF-"

    def test_dxf_diameter_symbol_and_leader(self, a4_run):
        _, run_data, out = a4_run
        ezdxf = pytest.importorskip("ezdxf")
        dxf_path = run_data["rendered_artifacts"]["dxf_export"]
        with open(dxf_path, "rb") as f:
            raw = f.read()
        assert "⌀".encode("utf-8") not in raw and "Ø".encode("utf-8") not in raw
        doc = ezdxf.readfile(dxf_path)
        dims = list(doc.modelspace().query("DIMENSION"))
        texts = [d.dxf.text for d in dims]
        assert "120" in texts and any("%%c10" in t for t in texts), texts
        callout = [d for d in dims if "%%c" in d.dxf.text][0]
        block = doc.blocks.get(callout.dxf.geometry)
        lines = [e for e in block if e.dxftype() == "LINE"]
        assert lines, "Hole callout leader must have line geometry"
        assert any(e.dxf.start.distance(e.dxf.end) > 1.0 for e in lines), "Leader must not be degenerate"

    def test_dxf_linear_text_parallel_and_clear_of_line(self, a4_run):
        _, run_data, _ = a4_run
        ezdxf = pytest.importorskip("ezdxf")
        doc = ezdxf.readfile(run_data["rendered_artifacts"]["dxf_export"])
        checked = 0
        for dim in doc.modelspace().query("DIMENSION"):
            if dim.dxf.dimtype & 0x0F not in (0, 1):
                continue
            p2, line = dim.dxf.defpoint2, dim.dxf.defpoint
            vertical = abs(dim.dxf.get("angle", 0.0) - 90.0) < 1e-6
            text = [t for t in doc.blocks.get(dim.dxf.geometry) if t.dxftype() == "TEXT"][0]
            pos = text.dxf.align_point
            if vertical:
                assert text.dxf.rotation == pytest.approx(90.0), dim.dxf.text
                assert line.x - pos.x == pytest.approx(1.0), dim.dxf.text
                # Dimension line sits 10 mm (first row) or more off the extension origin
                assert abs(line.x - p2.x) >= 10.0 - 1e-6 or dim.dxf.text == "10"
            else:
                assert text.dxf.get("rotation", 0.0) == pytest.approx(0.0), dim.dxf.text
                assert pos.y - line.y == pytest.approx(1.0), dim.dxf.text
                assert abs(line.y - p2.y) >= 10.0 - 1e-6, dim.dxf.text
            checked += 1
        assert checked == 10

    def test_reports_written(self, a4_run):
        _, _, out = a4_run
        for name in ("mvp_demo_report.json", "mvp_demo_report.md", "evidence_validation_result.json",
                     "validation_attempts.json", "render_validation.json", "geometry_observations.json"):
            assert os.path.exists(out / name), name
        md = (out / "mvp_demo_report.md").read_text(encoding="utf-8")
        assert "COMPLETE_VERIFIED" in md


class TestEndToEndA9:
    def test_stepped_block_complete_and_verified(self, a9_run):
        code, run_data, _ = a9_run
        assert code == 0
        assert run_data["drawing_completeness"] == "COMPLETE_VERIFIED"
        anns = _annotations(run_data)
        assert len(anns) == 8
        assert all(a["status"] == "VERIFIED" for a in anns), [(a["requirement_id"], a["status"]) for a in anns]

    def test_hole_on_lower_step_resolved(self, a9_run):
        _, run_data, _ = a9_run
        call = [a for a in _annotations(run_data) if a["requirement_id"].startswith("CALL-")][0]
        assert call["status"] == "VERIFIED"
        assert run_data["geometry_observations"]["hole_sample_centers"] == [[25.0, 30.0, 20.0]]


# ----------------------------------------------------------------------------------
# 6. Preview helpers
# ----------------------------------------------------------------------------------
class TestPreviewHelpers:
    def test_clean_text_repairs_mojibake_and_dxf_codes(self):
        mojibake = "⌀10".encode("utf-8").decode("cp1252", errors="replace")
        assert _clean_text("4x %%c10 THRU") == "4x Ø10 THRU"
        assert "Ø" in _clean_text(mojibake) or "⌀" not in _clean_text(mojibake)
        assert _clean_text(None) == ""

    def test_hatch_lines_stay_inside_polygon(self):
        square = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
        lines = _hatch([square], spacing=2.0)
        assert len(lines) > 3
        for line in lines:
            (x1, y1), (x2, y2) = line["pts"]
            for x, y in ((x1, y1), (x2, y2)):
                assert -1e-6 <= x <= 10 + 1e-6 and -1e-6 <= y <= 10 + 1e-6
            assert abs(abs(x2 - x1) - abs(y2 - y1)) < 1e-6, "hatch lines are at 45 degrees"

    def test_hatch_empty(self):
        assert _hatch([]) == []


# ----------------------------------------------------------------------------------
# 7. Hole-position dimensions
# ----------------------------------------------------------------------------------
def _hole_pos_dims(spec):
    return [d for d in spec["dimensions"]
            if d["source_reference"]["semantic"].startswith("HOLE_POSITION_")]


class TestHolePositionValidation:
    def setup_method(self):
        self.validator = EvidenceValidator(A4_EVIDENCE)

    def test_trusted_values_from_both_datums(self):
        v = self.validator
        assert v.hole_position_value("HOLE_POSITION_X", "HOLE-H2", "MIN") == (105.0, None)
        assert v.hole_position_value("HOLE_POSITION_X", "HOLE-H2", "MAX") == (15.0, None)
        assert v.hole_position_value("HOLE_POSITION_Y", "HOLE-H3", "MAX") == (15.0, None)

    def test_wrong_hole_position_rejected(self):
        spec = _a4_spec()
        _hole_pos_dims(spec)[0]["expected_value"] = 20.0
        result = self.validator.validate(json.dumps(spec))
        assert result["status"] == "REJECT"
        assert result["reason"].startswith("Wrong dimension HOLE_POSITION_")

    def test_swapped_datum_rejected(self):
        """15 mm from the MAX edge is 105 mm from the MIN edge: the datum is part of the claim."""
        spec = _a4_spec()
        dim = [d for d in _hole_pos_dims(spec) if d["source_reference"]["datum"] == "MAX"][0]
        dim["source_reference"]["datum"] = "MIN"
        result = self.validator.validate(json.dumps(spec))
        assert result["status"] == "REJECT"
        assert "Wrong dimension" in result["reason"]

    @pytest.mark.parametrize("change,needle", [
        ({"feature_id": "HOLE-H9"}, "Nonexistent feature: HOLE-H9"),
        ({"feature_id": None}, "requires source_reference.feature_id"),
        ({"datum": "CENTER"}, "Invalid datum"),
    ])
    def test_malformed_hole_position_rejected(self, change, needle):
        spec = _a4_spec()
        _hole_pos_dims(spec)[0]["source_reference"].update(change)
        result = self.validator.validate(json.dumps(spec))
        assert result["status"] == "REJECT"
        assert needle in result["reason"]


class TestHolePositionPlan:
    def test_a4_pattern_located_from_nearest_edges(self):
        spec = _a4_spec()
        got = sorted((d["source_reference"]["semantic"], d["source_reference"]["feature_id"],
                      d["source_reference"]["datum"], d["expected_value"]) for d in _hole_pos_dims(spec))
        # X positions anchored to the upper holes (dimensioned above the plan view),
        # Y positions to the left-hand holes (dimensioned to its left).
        assert got == [
            ("HOLE_POSITION_X", "HOLE-H3", "MIN", 15.0),
            ("HOLE_POSITION_X", "HOLE-H4", "MAX", 15.0),
            ("HOLE_POSITION_Y", "HOLE-H1", "MIN", 15.0),
            ("HOLE_POSITION_Y", "HOLE-H3", "MAX", 15.0),
        ]
        assert all(d["target_view"] == "TOP" for d in _hole_pos_dims(spec))

    def test_every_hole_centre_is_fixed(self):
        """Each hole's X and Y coordinate is covered by some position dimension."""
        ev = _load(A4_EVIDENCE)
        holes = ev["geometry"]["features"]["holes"]
        overall = ev["geometry"]["overall"]
        plan = hole_position_plan(overall, [{"feature_id": f"HOLE-{h['id']}", **h} for h in holes])
        by_id = {f"HOLE-{h['id']}": h for h in holes}
        for axis, key, ext in (("X", "center_x", "length_x"), ("Y", "center_y", "width_y")):
            located = set()
            for p in plan:
                if p["semantic"] == f"HOLE_POSITION_{axis}":
                    c = by_id[p["feature_id"]][key]
                    located.add(c)
                    assert p["value"] == (c if p["datum"] == "MIN" else overall[ext] - c)
            assert located == {h[key] for h in holes}

    def test_single_hole_part(self):
        spec = build_drawingspec_from_evidence(_load(A9_EVIDENCE), _load(A9_REQUEST))
        got = sorted((d["source_reference"]["semantic"], d["source_reference"]["datum"], d["expected_value"])
                     for d in _hole_pos_dims(spec))
        assert got == [("HOLE_POSITION_X", "MIN", 25.0), ("HOLE_POSITION_Y", "MIN", 30.0)]

    def test_real_llm_prompt_lists_hole_positions(self):
        context = {"trusted_reference_spec": _load(A4_EVIDENCE)}
        prompt = build_real_llm_prompt("RULES", context, _load(A8_REQUEST))
        assert "ALLOWED POSITION DIMENSIONS" in prompt
        assert "HOLE_POSITION_X feature_id=HOLE-H4 datum=MAX = 15.0" in prompt


class TestHolePositionRendering:
    def test_a4_hole_positions_verified_with_trace(self, a4_run):
        _, run_data, _ = a4_run
        pos = [a for a in _annotations(run_data) if a.get("source", "").startswith("HOLE_POSITION_")]
        assert len(pos) == 4
        for a in pos:
            assert a["status"] == "VERIFIED", a
            assert a["measured_value"] == pytest.approx(15.0, abs=1e-3)
            assert a["feature_id"].startswith("HOLE-") and a["datum"] in ("MIN", "MAX")
            assert a["rendered_in_view"] == "TOP"

    def test_short_dimensions_share_a_row(self, a4_run):
        """Hole X positions sit on the same row as the pocket length; hole Y positions share the left row."""
        _, run_data, _ = a4_run
        ezdxf = pytest.importorskip("ezdxf")
        doc = ezdxf.readfile(run_data["rendered_artifacts"]["dxf_export"])
        lines = {}
        for dim in doc.modelspace().query("DIMENSION"):
            if dim.dxf.dimtype & 0x0F in (0, 1):
                vertical = abs(dim.dxf.get("angle", 0.0) - 90.0) < 1e-6
                lines.setdefault((dim.dxf.text, vertical), []).append(dim.dxf.defpoint)
        top_row = {round(p.y, 3) for p in lines[("15", False)] + lines[("60", False)]}
        left_row = {round(p.x, 3) for p in lines[("15", True)]}
        assert len(lines[("15", False)]) == 2 and len(lines[("15", True)]) == 2
        assert len(top_row) == 1, top_row
        assert len(left_row) == 1, left_row

    def test_stepped_block_hole_located(self, a9_run):
        _, run_data, _ = a9_run
        pos = {a["source"]: a for a in _annotations(run_data) if a.get("source", "").startswith("HOLE_POSITION_")}
        assert pos["HOLE_POSITION_X"]["measured_value"] == pytest.approx(25.0, abs=1e-3)
        assert pos["HOLE_POSITION_Y"]["measured_value"] == pytest.approx(30.0, abs=1e-3)
        assert all(a["status"] == "VERIFIED" for a in pos.values())


# ----------------------------------------------------------------------------------
# 8. Step dimensions
# ----------------------------------------------------------------------------------
def _a9_spec():
    return build_drawingspec_from_evidence(_load(A9_EVIDENCE), _load(A9_REQUEST))


def _step_dims(spec):
    return [d for d in spec["dimensions"] if d["source_reference"]["semantic"].startswith("STEP_")]


class TestStepDimensions:
    def setup_method(self):
        self.validator = EvidenceValidator(A9_EVIDENCE)

    def test_plan_dimensions_only_the_lower_step(self):
        ev = _load(A9_EVIDENCE)["geometry"]
        plan = step_dimension_plan(ev["overall"], ev["features"])
        assert plan == [
            {"semantic": "STEP_HEIGHT_Z", "feature_id": "STEP-1", "value": 20.0},
            {"semantic": "STEP_LENGTH_X", "feature_id": "STEP-1", "value": 50.0},
        ]

    def test_plate_has_no_step_dimensions(self):
        assert _step_dims(_a4_spec()) == []

    def test_step_spec_passes_and_values_checked(self):
        spec = _a9_spec()
        assert self.validator.validate(json.dumps(spec))["status"] == "PASS"
        _step_dims(spec)[0]["expected_value"] = 25.0
        result = self.validator.validate(json.dumps(spec))
        assert result["status"] == "REJECT"
        assert result["reason"].startswith("Wrong dimension STEP_HEIGHT_Z STEP-1")

    @pytest.mark.parametrize("fid,needle", [("STEP-9", "Nonexistent feature: STEP-9"),
                                            (None, "requires source_reference.feature_id")])
    def test_bad_step_reference_rejected(self, fid, needle):
        spec = _a9_spec()
        _step_dims(spec)[1]["source_reference"]["feature_id"] = fid
        result = self.validator.validate(json.dumps(spec))
        assert result["status"] == "REJECT"
        assert needle in result["reason"]

    def test_step_semantic_unsupported_without_steps(self):
        spec = _a4_spec()
        spec["dimensions"].append({
            "dimension_id": "DIM-099", "target_view": "FRONT",
            "source_reference": {"type": "semantic", "semantic": "STEP_HEIGHT_Z", "feature_id": "STEP-1"},
            "expected_value": 20.0,
        })
        result = EvidenceValidator(A4_EVIDENCE).validate(json.dumps(spec))
        assert result["status"] == "REJECT"
        assert "Nonexistent feature: STEP-1" in result["reason"]

    def test_prompt_lists_step_dimensions(self):
        prompt = build_real_llm_prompt("RULES", {"trusted_reference_spec": _load(A9_EVIDENCE)}, _load(A9_REQUEST))
        assert "ALLOWED STEP DIMENSIONS" in prompt
        assert "STEP_HEIGHT_Z feature_id=STEP-1 = 20.0" in prompt

    def test_stepped_block_steps_measured(self, a9_run):
        _, run_data, _ = a9_run
        steps = {a["source"]: a for a in _annotations(run_data) if a.get("source", "").startswith("STEP_")}
        assert steps["STEP_HEIGHT_Z"]["measured_value"] == pytest.approx(20.0, abs=1e-3)
        assert steps["STEP_LENGTH_X"]["measured_value"] == pytest.approx(50.0, abs=1e-3)
        for a in steps.values():
            assert a["status"] == "VERIFIED" and a["feature_id"] == "STEP-1"
            assert a["rendered_in_view"] == "FRONT"
        layout = [r for r in run_data["render_validation"] if r["requirement_id"] == "LAYOUT_SHEET_CLEARANCE"]
        assert layout[0]["status"] == "PASS"


# ----------------------------------------------------------------------------------
# 9. Feature plate: bosses, slots, chamfers
# ----------------------------------------------------------------------------------
def _fp_spec():
    return build_drawingspec_from_evidence(_load(FP_EVIDENCE), _load(FP_REQUEST))


def _dims_by_sem(spec, prefix):
    return [d for d in spec["dimensions"] if d["source_reference"]["semantic"].startswith(prefix)]


@pytest.fixture(scope="module")
def fp_run(tmp_path_factory):
    if not FREECAD_PY:
        pytest.skip("FreeCAD 1.1 interpreter not found")
    out = tmp_path_factory.mktemp("a10_fp")
    code, run_data = run_mvp_demo.run_pipeline(step_path=FP_STEP, evidence_path=FP_EVIDENCE,
                                               request_path=FP_REQUEST, output_dir=str(out))
    return code, run_data, out


class TestFeaturePlateValidation:
    def setup_method(self):
        self.validator = EvidenceValidator(FP_EVIDENCE)

    def test_mock_spec_passes(self):
        spec = _fp_spec()
        assert self.validator.validate(json.dumps(spec))["status"] == "PASS"
        sems = sorted(d["source_reference"]["semantic"] for d in spec["dimensions"])
        assert sems == sorted([
            "OVERALL_BOUNDING_DIMENSION_X", "OVERALL_BOUNDING_DIMENSION_Y", "OVERALL_BOUNDING_DIMENSION_Z",
            "BOSS_DIAMETER", "BOSS_HEIGHT_Z", "SLOT_CENTER_DISTANCE", "SLOT_WIDTH",
            "SLOT_POSITION_X", "SLOT_POSITION_Y", "HOLE_POSITION_X", "HOLE_POSITION_Y", "HOLE_POSITION_Y",
        ])

    @pytest.mark.parametrize("sem,fid,extra,expected", [
        ("BOSS_DIAMETER", "BOSS-B1", {}, 24.0),
        ("BOSS_HEIGHT_Z", "BOSS-B1", {}, 10.0),
        ("SLOT_WIDTH", "SLOT-S1", {}, 8.0),
        ("SLOT_CENTER_DISTANCE", "SLOT-S1", {}, 16.0),
        # Along the slot the locating point is the end-arc centre nearer the datum.
        ("SLOT_POSITION_X", "SLOT-S1", {"datum": "MIN"}, 18.0),
        ("SLOT_POSITION_X", "SLOT-S1", {"datum": "MAX"}, 66.0),
        ("SLOT_POSITION_Y", "SLOT-S1", {"datum": "MIN"}, 30.0),
        ("BOSS_POSITION_X", "BOSS-B1", {"datum": "MAX"}, 30.0),
        ("BOSS_POSITION_Y", "BOSS-B1", {"datum": "MIN"}, 30.0),
    ])
    def test_trusted_feature_values(self, sem, fid, extra, expected):
        value, reason = self.validator.feature_dimension_value(sem, dict({"feature_id": fid}, **extra))
        assert reason is None
        assert value == pytest.approx(expected)

    @pytest.mark.parametrize("sem,value,needle", [
        ("BOSS_DIAMETER", 25.0, "Wrong dimension BOSS_DIAMETER BOSS-B1"),
        ("BOSS_HEIGHT_Z", 20.0, "Wrong dimension BOSS_HEIGHT_Z BOSS-B1"),
        ("SLOT_WIDTH", 10.0, "Wrong dimension SLOT_WIDTH SLOT-S1"),
        ("SLOT_CENTER_DISTANCE", 24.0, "Wrong dimension SLOT_CENTER_DISTANCE SLOT-S1"),
        ("SLOT_POSITION_X", 14.0, "Wrong dimension SLOT_POSITION_X SLOT-S1"),
    ])
    def test_wrong_feature_values_rejected(self, sem, value, needle):
        spec = _fp_spec()
        _dims_by_sem(spec, sem)[0]["expected_value"] = value
        result = self.validator.validate(json.dumps(spec))
        assert result["status"] == "REJECT"
        assert result["reason"].startswith(needle), result["reason"]

    @pytest.mark.parametrize("sem,fid,needle", [
        ("BOSS_DIAMETER", "BOSS-B9", "Nonexistent feature: BOSS-B9"),
        ("SLOT_WIDTH", "HOLE-H1", "Nonexistent feature: HOLE-H1"),
        ("BOSS_HEIGHT_Z", None, "requires source_reference.feature_id"),
    ])
    def test_bad_feature_reference_rejected(self, sem, fid, needle):
        spec = _fp_spec()
        _dims_by_sem(spec, sem)[0]["source_reference"]["feature_id"] = fid
        result = self.validator.validate(json.dumps(spec))
        assert result["status"] == "REJECT"
        assert needle in result["reason"]

    def test_boss_semantic_on_part_without_bosses_rejected(self):
        spec = _a4_spec()
        spec["dimensions"].append({
            "dimension_id": "DIM-099", "target_view": "FRONT",
            "source_reference": {"type": "semantic", "semantic": "BOSS_DIAMETER", "feature_id": "BOSS-B1"},
            "expected_value": 24.0,
        })
        result = EvidenceValidator(A4_EVIDENCE).validate(json.dumps(spec))
        assert result["status"] == "REJECT"
        assert "Nonexistent feature: BOSS-B1" in result["reason"]


class TestFeaturePlatePlan:
    def test_feature_dimension_plan(self):
        plan = feature_dimension_plan(_load(FP_EVIDENCE)["geometry"]["features"])
        assert plan == [
            {"semantic": "BOSS_DIAMETER", "feature_id": "BOSS-B1", "value": 24.0, "view": "FRONT"},
            {"semantic": "BOSS_HEIGHT_Z", "feature_id": "BOSS-B1", "value": 10.0, "view": "FRONT"},
            {"semantic": "SLOT_CENTER_DISTANCE", "feature_id": "SLOT-S1", "value": 16.0, "view": "TOP"},
            {"semantic": "SLOT_WIDTH", "feature_id": "SLOT-S1", "value": 8.0, "view": "TOP"},
        ]

    def test_positions_deduplicated_across_feature_types(self):
        """The boss shares X=70 with the holes and Y=30 with the slot: no duplicate dimension for it."""
        positions = evidence_vocabulary(_load(FP_EVIDENCE))["positions"]
        got = [(p["semantic"], p["feature_id"], p["datum"], p["value"]) for p in positions]
        assert got == [
            ("SLOT_POSITION_X", "SLOT-S1", "MIN", 18.0),
            ("HOLE_POSITION_X", "HOLE-H2", "MAX", 30.0),
            ("HOLE_POSITION_Y", "HOLE-H1", "MIN", 10.0),
            ("SLOT_POSITION_Y", "SLOT-S1", "MIN", 30.0),
            ("HOLE_POSITION_Y", "HOLE-H2", "MAX", 10.0),
        ]
        assert not any(p["semantic"].startswith("BOSS_POSITION") for p in positions)

    def test_parts_without_new_features_unchanged(self):
        assert feature_dimension_plan(_load(A4_EVIDENCE)["geometry"]["features"]) == []
        assert feature_dimension_plan(_load(A9_EVIDENCE)["geometry"]["features"]) == []

    def test_prompt_lists_feature_vocabulary(self):
        prompt = build_real_llm_prompt("RULES", {"trusted_reference_spec": _load(FP_EVIDENCE)}, _load(FP_REQUEST))
        assert "ALLOWED BOSS / SLOT SIZE DIMENSIONS" in prompt
        assert "BOSS_DIAMETER feature_id=BOSS-B1 = 24.0 (view FRONT)" in prompt
        assert "SLOT_POSITION_X feature_id=SLOT-S1 datum=MIN = 18.0" in prompt
        assert "ALLOWED DRAWING NOTES" in prompt and "note_type=corner_chamfer" in prompt


class TestFeaturePlateConsistency:
    def _geo(self, bosses):
        ev = _load(FP_EVIDENCE)
        return {
            "bounding_box": {"length_x": 100.0, "width_y": 60.0, "thickness_z": 20.0},
            "holes": [{"diameter": h["diameter"], "center": [h["center_x"], h["center_y"], 10.0]}
                      for h in ev["geometry"]["features"]["holes"]],
            "bosses": bosses,
        }

    def test_boss_matches(self):
        result = run_mvp_demo.check_evidence_consistency(
            self._geo([{"diameter": 24.0, "center": [70.0, 30.0, 20.0]}]), _load(FP_EVIDENCE))
        assert result["status"] == "CONSISTENT", result

    @pytest.mark.parametrize("bosses", [[], [{"diameter": 20.0, "center": [70.0, 30.0, 20.0]}],
                                        [{"diameter": 24.0, "center": [50.0, 30.0, 20.0]}]])
    def test_boss_mismatch_detected(self, bosses):
        result = run_mvp_demo.check_evidence_consistency(self._geo(bosses), _load(FP_EVIDENCE))
        assert result["status"] == "MISMATCH"
        assert any("BOSS" in m or "boss" in m for m in result["mismatches"])

    def test_unexpected_boss_in_step_detected(self):
        geo = {"bounding_box": {"length_x": 120.0, "width_y": 80.0, "thickness_z": 20.0},
               "holes": [{"diameter": h["diameter"], "center": [h["center_x"], h["center_y"], 20.0]}
                         for h in _load(A4_EVIDENCE)["geometry"]["features"]["holes"]],
               "bosses": [{"diameter": 24.0, "center": [60.0, 40.0, 30.0]}]}
        result = run_mvp_demo.check_evidence_consistency(geo, _load(A4_EVIDENCE))
        assert result["status"] == "MISMATCH"
        assert "boss count: evidence 0 != STEP 1" in result["mismatches"]


class TestEndToEndFeaturePlate:
    def test_complete_and_verified(self, fp_run):
        code, run_data, _ = fp_run
        assert code == 0
        assert run_data["drawing_completeness"] == "COMPLETE_VERIFIED"
        anns = _annotations(run_data)
        assert len(anns) == 13
        assert all(a["status"] == "VERIFIED" for a in anns), [(a["requirement_id"], a["status"]) for a in anns]
        layout = [r for r in run_data["render_validation"] if r["requirement_id"] == "LAYOUT_SHEET_CLEARANCE"]
        assert layout[0]["status"] == "PASS"
        assert run_data["drawing_summary"]["scale"] == "1:1"

    def test_round_features_classified(self, fp_run):
        """The D24 boss is not mistaken for a hole; the two D6 holes are."""
        _, run_data, _ = fp_run
        geo = run_data["geometry_observations"]
        assert [h["diameter"] for h in geo["holes"]] == [6.0, 6.0]
        assert [b["diameter"] for b in geo["bosses"]] == [24.0]
        assert run_data["evidence_consistency"]["status"] == "CONSISTENT"

    def test_feature_dimensions_measured(self, fp_run):
        _, run_data, _ = fp_run
        got = {(a["source"], a.get("feature_id")): a for a in _annotations(run_data)}
        expect = {
            ("BOSS_DIAMETER", "BOSS-B1"): (24.0, "FRONT"),
            ("BOSS_HEIGHT_Z", "BOSS-B1"): (10.0, "FRONT"),
            ("SLOT_WIDTH", "SLOT-S1"): (8.0, "TOP"),
            ("SLOT_CENTER_DISTANCE", "SLOT-S1"): (16.0, "TOP"),
            ("SLOT_POSITION_X", "SLOT-S1"): (18.0, "TOP"),
            ("SLOT_POSITION_Y", "SLOT-S1"): (30.0, "TOP"),
            ("HOLE_POSITION_X", "HOLE-H2"): (30.0, "TOP"),
        }
        for key, (value, view) in expect.items():
            a = got[key]
            assert a["status"] == "VERIFIED", a
            assert a["measured_value"] == pytest.approx(value, abs=1e-3), a
            assert a["rendered_in_view"] == view
        assert "⌀" in got[("BOSS_DIAMETER", "BOSS-B1")]["rendered_text"]

    def test_chamfer_note_verified_and_on_sheet(self, fp_run):
        _, run_data, _ = fp_run
        notes = [r for r in run_data["render_validation"] if r["requirement_id"].startswith("NOTE-")]
        assert len(notes) == 1
        assert notes[0]["status"] == "VERIFIED"
        assert notes[0]["measured_value"] == pytest.approx(4.0, abs=1e-3)
        sheet_notes = " ".join(run_data["drawing_summary"]["notes"] or [])
        assert "CHAMFER 4 x 45" in sheet_notes


# ----------------------------------------------------------------------------------
# 10. Hole pitch
# ----------------------------------------------------------------------------------
def _a4_pitch_spec():
    """A4 spec with the MAX-edge hole positions replaced by hole-to-hole pitch dimensions."""
    spec = _a4_spec()
    dims = [d for d in spec["dimensions"] if d["source_reference"].get("datum") != "MAX"]
    for sem, a, b, value in (("HOLE_PITCH_X", "HOLE-H3", "HOLE-H4", 90.0),
                             ("HOLE_PITCH_Y", "HOLE-H1", "HOLE-H3", 50.0)):
        dims.append({"dimension_id": f"DIM-{len(dims) + 1:03d}", "dimension_type": sem.lower(),
                     "target_view": "TOP",
                     "source_reference": {"type": "semantic", "semantic": sem, "feature_id": a, "to_feature_id": b},
                     "expected_value": value, "units": "mm"})
    spec["dimensions"] = dims
    return spec


class TestHolePitch:
    def setup_method(self):
        self.validator = EvidenceValidator(A4_EVIDENCE)

    def test_pitch_options(self):
        holes = [{"feature_id": f"HOLE-{h['id']}", **h} for h in _load(A4_EVIDENCE)["geometry"]["features"]["holes"]]
        got = [(o["semantic"], o["feature_id"], o["to_feature_id"], o["value"]) for o in pitch_options(holes)]
        assert got == [
            ("HOLE_PITCH_X", "HOLE-H1", "HOLE-H2", 90.0),
            ("HOLE_PITCH_X", "HOLE-H3", "HOLE-H4", 90.0),
            ("HOLE_PITCH_Y", "HOLE-H1", "HOLE-H3", 50.0),
            ("HOLE_PITCH_Y", "HOLE-H2", "HOLE-H4", 50.0),
        ]

    def test_pitch_spec_passes(self):
        assert self.validator.validate(json.dumps(_a4_pitch_spec()))["status"] == "PASS"

    @pytest.mark.parametrize("change,needle", [
        ({"expected_value": 80.0}, "Wrong dimension HOLE_PITCH_X HOLE-H3 to HOLE-H4"),
        ({"source_reference": {"type": "semantic", "semantic": "HOLE_PITCH_X", "feature_id": "HOLE-H3"}},
         "requires source_reference.to_feature_id"),
        ({"source_reference": {"type": "semantic", "semantic": "HOLE_PITCH_X", "feature_id": "HOLE-H3",
                               "to_feature_id": "HOLE-H7"}}, "Nonexistent feature: HOLE-H7"),
    ])
    def test_bad_pitch_rejected(self, change, needle):
        spec = _a4_pitch_spec()
        _dims_by_sem(spec, "HOLE_PITCH_X")[0].update(change)
        result = self.validator.validate(json.dumps(spec))
        assert result["status"] == "REJECT"
        assert needle in result["reason"], result["reason"]

    @needs_freecad
    def test_pitch_rendered_and_measured(self, tmp_path):
        import subprocess
        spec_path = tmp_path / "pitch_spec.json"
        spec = _a4_pitch_spec()
        # Like the live Gemini proposals: no material and the review flag off.
        spec["metadata"].pop("material_assumption", None)
        spec["automation_metadata"]["requires_engineer_review"] = False
        spec_path.write_text(json.dumps(spec), encoding="utf-8")
        report = tmp_path / "render_validation.json"
        proc = subprocess.run([FREECAD_PY, RENDERER, str(spec_path), A4_STEP, str(tmp_path / "pitch.FCStd"),
                               str(report), A4_EVIDENCE], capture_output=True, text=True, timeout=180)
        assert proc.returncode == 0, proc.stderr[-2000:] + proc.stdout[-2000:]
        results = _load(report)["render_validation"]
        pitch = {r["source"]: r for r in results if r.get("source", "").startswith("HOLE_PITCH_")}
        assert pitch["HOLE_PITCH_X"]["measured_value"] == pytest.approx(90.0, abs=1e-3)
        assert pitch["HOLE_PITCH_Y"]["measured_value"] == pytest.approx(50.0, abs=1e-3)
        assert all(r["status"] == "VERIFIED" for r in pitch.values()), pitch
        assert pitch["HOLE_PITCH_X"]["to_feature_id"] == "HOLE-H4"
        notes = _load(report)["drawing_summary"]["notes"]
        assert "3. MATERIAL: Aluminum 6061-T6 (ASSUMED)." in notes, notes      # from the trusted evidence
        assert notes[-1].endswith("AI-PROPOSED: ENGINEER REVIEW REQUIRED."), notes
        layout = [r for r in results if r["requirement_id"] == "LAYOUT_SHEET_CLEARANCE"]
        assert layout[0]["status"] == "PASS", layout


# ----------------------------------------------------------------------------------
# 11. Edge-treatment notes
# ----------------------------------------------------------------------------------
class TestNotes:
    def test_note_plan_for_each_part(self):
        assert note_plan(_load(A4_EVIDENCE)["geometry"]["features"]) == [{
            "note_type": "corner_fillet", "feature_id": "corner_fillets", "size": 10.0, "count": 4,
            "displayed_text": "ALL 4 OUTER VERTICAL CORNERS R10", "note_id": "NOTE-001"}]
        fp = note_plan(_load(FP_EVIDENCE)["geometry"]["features"])
        assert [(n["note_type"], n["size"], n["count"]) for n in fp] == [("corner_chamfer", 4.0, 4)]
        assert note_plan(_load(A9_EVIDENCE)["geometry"]["features"]) == []

    @pytest.mark.parametrize("change,needle", [
        ({"size": 8.0}, "Wrong note size NOTE-001"),
        ({"count": 2}, "Wrong note count NOTE-001"),
        ({"displayed_text": "ALL 4 OUTER VERTICAL CORNERS R12"}, "does not state the evidence radius"),
        ({"displayed_text": "ALL 4 OUTER VERTICAL CORNERS R10 x 3"}, "contains values not in evidence"),
        ({"displayed_text": ""}, "needs displayed_text"),
        ({"note_type": "corner_chamfer"}, "Nonexistent feature: corner_fillets"),
        ({"note_type": "thread"}, "Unsupported note_type"),
        ({"feature_id": "holes"}, "Nonexistent feature: holes"),
    ])
    def test_bad_note_rejected(self, change, needle):
        spec = _a4_spec()
        spec["notes"][0].update(change)
        result = EvidenceValidator(A4_EVIDENCE).validate(json.dumps(spec))
        assert result["status"] == "REJECT"
        assert needle in result["reason"], result["reason"]

    def test_notes_must_be_a_list(self):
        result = EvidenceValidator(A4_EVIDENCE).validate(json.dumps(_a4_spec(notes={"x": 1})))
        assert result["status"] == "REJECT"
        assert "'notes' must be a list" in result["reason"]

    def test_a4_fillet_note_verified_on_model(self, a4_run):
        _, run_data, _ = a4_run
        notes = [r for r in run_data["render_validation"] if r["requirement_id"].startswith("NOTE-")]
        assert [(n["status"], n["source"]) for n in notes] == [("VERIFIED", "corner_fillet")]
        assert notes[0]["measured_value"] == pytest.approx(10.0, abs=1e-3)
        assert "R10" in " ".join(run_data["drawing_summary"]["notes"] or [])


class TestProviderTimeout:
    @pytest.mark.parametrize("env,expected", [(None, 60.0), ("180", 180.0), ("abc", 60.0), ("0", 60.0)])
    def test_request_timeout_from_env(self, monkeypatch, env, expected):
        from llm_provider import _request_timeout
        if env is None:
            monkeypatch.delenv("GEMINI_REQUEST_TIMEOUT", raising=False)
        else:
            monkeypatch.setenv("GEMINI_REQUEST_TIMEOUT", env)
        assert _request_timeout() == expected


class TestLiveRunFindings:
    """Regressions from the live Gemini evaluation (A10): string-typed numbers and missing views/notes."""

    def test_string_nominal_size_reason_names_the_type(self):
        spec = _a4_spec()
        spec["callouts"][0]["nominal_size"] = "10.0"
        result = EvidenceValidator(A4_EVIDENCE).validate(json.dumps(spec))
        assert result["status"] == "REJECT"
        assert "nominal_size must be a JSON number, got str '10.0'" in result["reason"]

    def test_string_position_hint_reason_names_the_values(self):
        spec = _a4_spec()
        spec["callouts"][0]["position_hint"] = {"center_x": "15.0", "center_y": "15.0"}
        result = EvidenceValidator(A4_EVIDENCE).validate(json.dumps(spec))
        assert result["status"] == "REJECT"
        assert "as JSON numbers, got '15.0' and '15.0'" in result["reason"]

    def test_prompt_skeleton_uses_numbers_and_full_view_set(self):
        prompt = build_real_llm_prompt("RULES", {"trusted_reference_spec": _load(FP_EVIDENCE)}, _load(FP_REQUEST))
        assert "must be JSON numbers" in prompt
        assert '"expected_value": 0.0' in prompt and '"nominal_size": 0.0' in prompt
        assert '"center_x": 0.0' in prompt
        assert '"view_id": "ISO"' in prompt
        assert '"material_assumption"' in prompt and '"notes"' in prompt
        assert '"<the exact trusted value' not in prompt

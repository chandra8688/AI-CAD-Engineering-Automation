"""
test_a11_automatic_evidence.py — Sprint A11 regression tests
=============================================================

Covers the A11 work:
  1. Hole callout wording (hole_callouts.py): counterbore, countersink, blind,
     bolt-circle texts, grouping of identical holes, and the text checks.
  2. EvidenceValidator on the hole plate: correct callouts pass; a callout that
     drops a counterbore/countersink value, calls a blind hole THRU, invents a
     number or claims a PCD fails closed.
  3. Bolt circles: holes of a pattern centred on another feature are located
     through that feature, not one by one.
  4. Feature-level consistency gate (evidence_compare.py).
  5. Renderer helpers: A3 sheet table, general-tolerance note, leader geometry.
  6. Sheet preview follows the template page size; evaluation harness guard and
     aggregation.
  7. FreeCAD: the extractor reproduces every hand-written evidence file; the
     hole plate renders end to end from extracted evidence on A3 at 1:1; wrong
     hand-written evidence is rejected before the LLM.

FreeCAD tests run through a subprocess / the pipeline and are skipped when the
FreeCAD 1.1 interpreter cannot be located.
"""

import copy
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET

import pytest

WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
SPRINTS = os.path.join(WORKSPACE_ROOT, "sprints")
A11 = os.path.join(SPRINTS, "A11_automatic_evidence")
HP_STEP = os.path.join(A11, "fixtures", "hole_plate.step")
HP_EVIDENCE = os.path.join(A11, "fixtures", "hole_plate_spec.json")
HP_REQUEST = os.path.join(A11, "fixtures", "engineering_request_hole_plate.json")
EXTRACTOR = os.path.join(A11, "scripts", "extract_evidence.py")
A3_TEMPLATE = os.path.join(SPRINTS, "A7_deterministic_renderer", "templates", "A3_Landscape_MVP.svg")
A4_TEMPLATE = os.path.join(SPRINTS, "A7_deterministic_renderer", "templates", "A4_Landscape_MVP.svg")

PARTS = {
    "reference_plate": (os.path.join(SPRINTS, "A4_reference_drawing_workflow", "outputs", "reference_part.step"),
                        os.path.join(SPRINTS, "A4_reference_drawing_workflow", "examples", "reference_part_spec.json")),
    "stepped_block": (os.path.join(SPRINTS, "A9_generalization", "fixtures", "stepped_block.step"),
                      os.path.join(SPRINTS, "A9_generalization", "fixtures", "stepped_block_spec.json")),
    "feature_plate": (os.path.join(SPRINTS, "A10_drawing_completion", "fixtures", "feature_plate.step"),
                      os.path.join(SPRINTS, "A10_drawing_completion", "fixtures", "feature_plate_spec.json")),
    "hole_plate": (HP_STEP, HP_EVIDENCE),
}

for sub in ("", os.path.join("sprints", "A8_constrained_llm_drawingspec", "scripts"),
            os.path.join("sprints", "A10_drawing_completion", "scripts"),
            os.path.join("sprints", "A11_automatic_evidence", "scripts"),
            os.path.join("sprints", "A7_deterministic_renderer", "scripts")):
    path = os.path.join(WORKSPACE_ROOT, sub)
    if path not in sys.path:
        sys.path.insert(0, path)

import run_mvp_demo  # noqa: E402
import drawing_preview  # noqa: E402
import run_eval_harness  # noqa: E402
from evidence_compare import compare_evidence  # noqa: E402
from evidence_validator import EvidenceValidator  # noqa: E402
from hole_callouts import callout_text, callout_text_problem, hole_groups  # noqa: E402
from llm_provider import _centred_bolt_circle_holes, build_drawingspec_from_evidence  # noqa: E402
from renderer import DEFAULT_GENERAL_TOLERANCE, SHEETS, DeterministicRenderer  # noqa: E402

FREECAD_PY = run_mvp_demo.find_freecad_python()
needs_freecad = pytest.mark.skipif(not FREECAD_PY, reason="FreeCAD 1.1 interpreter not found")


def _load(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _holes():
    return {h["id"]: h for h in _load(HP_EVIDENCE)["geometry"]["features"]["holes"]}


def _hp_spec():
    return build_drawingspec_from_evidence(_load(HP_EVIDENCE), _load(HP_REQUEST))


def _callout(spec, feature_id):
    return next(c for c in spec["callouts"] if c["feature_id"] == feature_id)


# ----------------------------------------------------------------------------------
# 1. Hole callout wording
# ----------------------------------------------------------------------------------
class TestHoleCallouts:
    BC = {"diameter": 44.0}

    @pytest.mark.parametrize("hid,count,bc,text", [
        ("H1", 2, None, "2x Ø6.6 THRU, CBORE Ø11.0 x 6.5 DEEP"),
        ("H2", 2, None, "2x Ø4.5 THRU, CSK Ø9.0 x 90°"),
        ("H7", 1, None, "1x Ø8.0 x 6.0 DEEP"),
        ("H5", 1, None, "1x Ø20.0 THRU"),
        ("H3", 4, BC, "4x Ø5.5 THRU EQ SP ON Ø44.0 PCD"),
    ])
    def test_text_forms(self, hid, count, bc, text):
        assert callout_text(_holes()[hid], count, bc) == text

    def test_identical_holes_grouped(self):
        groups = sorted(hole_groups(_holes().values()).values())
        assert groups == sorted([["HOLE-H1", "HOLE-H9"], ["HOLE-H2", "HOLE-H10"],
                                 ["HOLE-H3", "HOLE-H4", "HOLE-H6", "HOLE-H8"], ["HOLE-H5"], ["HOLE-H7"]])

    @pytest.mark.parametrize("hid,count,bc,text,needle", [
        ("H1", 2, None, "2x Ø6.6 THRU, CBORE Ø11.0", "does not state the counterbore depth"),
        ("H2", 2, None, "2x Ø4.5 THRU, CSK Ø9.0", "does not state the countersink angle"),
        ("H7", 1, None, "1x Ø8.0 THRU 6.0", "says THRU but the hole is blind"),
        ("H5", 1, None, "1x Ø20.0 x 12.0 DEEP", "gives a depth but the hole is through"),
        ("H5", 1, None, "1x Ø20.0 THRU H7", "contains values not in evidence"),
        ("H5", 1, None, "1x Ø20.0 THRU ON Ø44.0 PCD", "contains values not in evidence"),
        ("H3", 4, BC, "4x Ø5.5 THRU EQ SP ON Ø40.0 PCD", "contains values not in evidence"),
    ])
    def test_text_problems(self, hid, count, bc, text, needle):
        problem = callout_text_problem(f"HOLE-{hid}", _holes()[hid], count, text, bc)
        assert problem and needle in problem, problem

    def test_pcd_claim_without_bolt_circle(self):
        problem = callout_text_problem("HOLE-H5", _holes()["H5"], 1, "1x Ø20.0 THRU PCD", None)
        assert "not on a bolt circle" in problem

    def test_correct_texts_have_no_problem(self):
        for hid, count, bc in (("H1", 2, None), ("H2", 2, None), ("H7", 1, None), ("H3", 4, self.BC)):
            hole = _holes()[hid]
            assert callout_text_problem(f"HOLE-{hid}", hole, count, callout_text(hole, count, bc), bc) is None


# ----------------------------------------------------------------------------------
# 2. Validator on the hole plate
# ----------------------------------------------------------------------------------
class TestHolePlateValidation:
    def test_evidence_derived_spec_passes(self):
        result = EvidenceValidator(HP_EVIDENCE).validate(json.dumps(_hp_spec()))
        assert result["status"] == "PASS", result["reason"]

    def test_one_callout_per_identical_group(self):
        texts = sorted(c["displayed_text"] for c in _hp_spec()["callouts"])
        assert texts == sorted(["1x Ø20.0 THRU", "1x Ø8.0 x 6.0 DEEP", "2x Ø4.5 THRU, CSK Ø9.0 x 90°",
                                "2x Ø6.6 THRU, CBORE Ø11.0 x 6.5 DEEP", "4x Ø5.5 THRU EQ SP ON Ø44.0 PCD"])

    @pytest.mark.parametrize("fid,text,needle", [
        ("HOLE-H1", "2x Ø6.6 THRU", "does not state the counterbore diameter"),
        ("HOLE-H2", "2x Ø4.5 THRU, CSK Ø9.0", "does not state the countersink angle"),
        ("HOLE-H7", "1x Ø8.0 THRU", "does not state the depth"),
        ("HOLE-H7", "1x Ø8.0 x 6.0 DEEP THRU", "says THRU but the hole is blind"),
        ("HOLE-H5", "1x Ø20.0 THRU ON Ø44.0 PCD", "contains values not in evidence"),
        ("HOLE-H3", "4x Ø5.5 THRU EQ SP ON Ø45.0 PCD", "contains values not in evidence"),
    ])
    def test_wrong_callout_text_rejected(self, fid, text, needle):
        spec = _hp_spec()
        _callout(spec, fid)["displayed_text"] = text
        result = EvidenceValidator(HP_EVIDENCE).validate(json.dumps(spec))
        assert result["status"] == "REJECT"
        assert needle in result["reason"], result["reason"]

    def test_counterbore_size_is_not_the_hole_size(self):
        spec = _hp_spec()
        _callout(spec, "HOLE-H1")["nominal_size"] = 11.0
        result = EvidenceValidator(HP_EVIDENCE).validate(json.dumps(spec))
        assert result["status"] == "REJECT"


# ----------------------------------------------------------------------------------
# 3. Bolt circles
# ----------------------------------------------------------------------------------
class TestBoltCirclePositions:
    def test_pattern_centred_on_bore_is_not_located_hole_by_hole(self):
        features = _load(HP_EVIDENCE)["geometry"]["features"]
        assert _centred_bolt_circle_holes(features) == {"H3", "H4", "H6", "H8"}
        located = {d["source_reference"].get("feature_id") for d in _hp_spec()["dimensions"]
                   if d["source_reference"].get("semantic", "").startswith("HOLE_POSITION")}
        assert "HOLE-H5" in located
        assert not located & {"HOLE-H3", "HOLE-H4", "HOLE-H6", "HOLE-H8"}

    def test_pattern_without_centre_feature_is_located(self):
        features = copy.deepcopy(_load(HP_EVIDENCE)["geometry"]["features"])
        features["holes"] = [h for h in features["holes"] if h["id"] != "H5"]
        assert _centred_bolt_circle_holes(features) == set()


# ----------------------------------------------------------------------------------
# 4. Feature-level consistency gate
# ----------------------------------------------------------------------------------
class TestEvidenceCompare:
    @pytest.mark.parametrize("part", sorted(PARTS))
    def test_identical_evidence_has_no_mismatch(self, part):
        ev = _load(PARTS[part][1])
        checks, mismatches = compare_evidence(ev, copy.deepcopy(ev))
        assert checks and mismatches == []

    def test_stated_pocket_corner_radius_absent_from_step(self):
        """The wrong corner_radius once in the A4 evidence file is caught."""
        extracted = _load(PARTS["reference_plate"][1])
        provided = copy.deepcopy(extracted)
        provided["geometry"]["features"]["pocket_1"]["corner_radius"] = 5.0
        _, mismatches = compare_evidence(extracted, provided)
        assert any("pocket_1.corner_radius" in m for m in mismatches), mismatches

    def test_missing_pocket(self):
        extracted = _load(PARTS["reference_plate"][1])
        provided = copy.deepcopy(extracted)
        del provided["geometry"]["features"]["pocket_1"]
        _, mismatches = compare_evidence(extracted, provided)
        assert any(m.startswith("pocket count") for m in mismatches), mismatches

    def test_wrong_counterbore_depth_and_hole_type(self):
        extracted = _load(HP_EVIDENCE)
        provided = copy.deepcopy(extracted)
        holes = {h["id"]: h for h in provided["geometry"]["features"]["holes"]}
        holes["H1"]["counterbore_depth"] = 5.0
        holes["H7"]["type"] = "through_hole"
        _, mismatches = compare_evidence(extracted, provided)
        assert any("HOLE-H1.counterbore_depth" in m for m in mismatches), mismatches
        assert any("HOLE-H7.type" in m for m in mismatches), mismatches

    def test_wrong_bolt_circle(self):
        extracted = _load(HP_EVIDENCE)
        provided = copy.deepcopy(extracted)
        provided["geometry"]["features"]["bolt_circles"][0]["diameter"] = 40.0
        _, mismatches = compare_evidence(extracted, provided)
        assert any("bolt circle BC1.diameter" in m for m in mismatches), mismatches

    def test_unstated_attributes_are_not_checked(self):
        extracted = _load(HP_EVIDENCE)
        provided = copy.deepcopy(extracted)
        for h in provided["geometry"]["features"]["holes"]:
            h.pop("depth_z", None)
        _, mismatches = compare_evidence(extracted, provided)
        assert mismatches == []


# ----------------------------------------------------------------------------------
# 5. Renderer helpers
# ----------------------------------------------------------------------------------
def _bare_renderer(evidence=None):
    r = DeterministicRenderer.__new__(DeterministicRenderer)
    r.evidence = evidence
    return r


class TestRendererHelpers:
    def test_sheet_table(self):
        assert SHEETS["A4"]["size"] == (297.0, 210.0) and SHEETS["A3"]["size"] == (420.0, 297.0)
        for name, sheet in SHEETS.items():
            w, h = sheet["size"]
            x0, y0, x1, y1 = sheet["inner"]
            assert (x0, y0, w - x1, h - y1) == (15.0, 15.0, 15.0, 15.0), name
            assert sheet["title"][2] == x1 and sheet["notes"][1] > sheet["title"][3]
            template = os.path.join(SPRINTS, "A7_deterministic_renderer", "templates", sheet["template"])
            assert os.path.exists(template)

    @pytest.mark.parametrize("stated,expected", [
        ("ISO 2768-m", ("ISO 2768-m", True)),
        ("iso 2768-mK", ("ISO 2768-mK", True)),
        ("2768-f", ("ISO 2768-f", True)),
        ("+/- 0.01 everywhere", (DEFAULT_GENERAL_TOLERANCE, False)),
        (None, (DEFAULT_GENERAL_TOLERANCE, False)),
    ])
    def test_general_tolerance(self, stated, expected):
        meta = {} if stated is None else {"general_tolerance": stated}
        assert _bare_renderer({"metadata": meta})._general_tolerance() == expected

    def test_general_tolerance_without_evidence_is_assumed(self):
        assert _bare_renderer(None)._general_tolerance() == (DEFAULT_GENERAL_TOLERANCE, False)

    def test_segment_box_and_crossing(self):
        box = (0.0, 0.0, 10.0, 4.0)
        assert DeterministicRenderer._segment_hits_box(((-5, 2), (15, 2)), box)
        assert DeterministicRenderer._segment_hits_box(((5, -10), (5, 10)), box)
        assert not DeterministicRenderer._segment_hits_box(((-5, 6), (15, 6)), box)
        assert not DeterministicRenderer._segment_hits_box(((11, -5), (11, 9)), box)
        assert DeterministicRenderer._segments_cross(((0, 0), (10, 10)), ((0, 10), (10, 0)))
        assert not DeterministicRenderer._segments_cross(((0, 0), (10, 0)), ((0, 1), (10, 1)))


# ----------------------------------------------------------------------------------
# 6. Preview page size, evaluation harness
# ----------------------------------------------------------------------------------
class TestPreviewAndHarness:
    @pytest.mark.parametrize("template,size", [(A4_TEMPLATE, (297.0, 210.0)), (A3_TEMPLATE, (420.0, 297.0))])
    def test_preview_page_size_from_template(self, template, size):
        drawing_preview._set_page_size(ET.parse(template).getroot())
        assert (drawing_preview.PAGE_W, drawing_preview.PAGE_H) == size
        drawing_preview._set_page_size(ET.parse(A4_TEMPLATE).getroot())

    def test_a3_template_has_the_a4_title_block_fields(self):
        def fields(path):
            key = "{https://www.freecad.org/wiki/index.php?title=Svg_Namespace}editable"
            return {el.get(key) for el in ET.parse(path).getroot().iter() if el.get(key)}
        assert fields(A3_TEMPLATE) == fields(A4_TEMPLATE)
        assert len(fields(A3_TEMPLATE)) >= 5

    def test_live_run_needs_confirmation(self, capsys):
        assert run_eval_harness.main(["--provider", "real", "--samples", "1"]) == 2
        assert "--confirm-live" in capsys.readouterr().out

    def test_aggregate(self):
        def s(rc, comp, rounds, first, lat, ver, tot):
            return {"exit_code": rc, "completeness": comp, "validator_rounds": rounds, "first_round_pass": first,
                    "llm_latency_seconds": lat, "wall_seconds": 1.0, "annotations_verified": ver,
                    "annotations_total": tot, "model": "m", "rejection_reasons": [] if first else ["r"]}
        agg = run_eval_harness.aggregate([s(0, "COMPLETE_VERIFIED", 1, True, 10.0, 12, 12),
                                          s(0, "PARTIAL_REQUIRES_ENGINEER_REVIEW", 3, False, 30.0, 10, 12),
                                          s(1, None, 0, False, None, None, None),
                                          s(0, "COMPLETE_VERIFIED", 2, False, 20.0, 12, 12)])
        assert agg["samples"] == 4
        assert agg["pipeline_success_pct"] == 75.0
        assert agg["complete_verified_pct"] == 50.0
        assert agg["first_round_pass_pct"] == 25.0
        assert agg["mean_validator_rounds"] == 2.0 and agg["max_validator_rounds"] == 3
        assert agg["llm_latency_mean_s"] == 20.0 and agg["llm_latency_p95_s"] == 30.0
        assert agg["rejection_reasons"] == ["r"]


# ----------------------------------------------------------------------------------
# 7. FreeCAD: extraction and end-to-end
# ----------------------------------------------------------------------------------
def _extract(step):
    proc = subprocess.run([FREECAD_PY, EXTRACTOR, step], capture_output=True, text=True, timeout=180)
    assert proc.returncode == 0, proc.stderr[-2000:]
    line = [ln for ln in proc.stdout.splitlines() if ln.startswith('{"status"')][-1]
    out = json.loads(line)
    assert out["status"] == "SUCCESS"
    return out["evidence"]


@needs_freecad
class TestExtractor:
    @pytest.mark.parametrize("part", sorted(PARTS))
    def test_reproduces_hand_written_evidence(self, part):
        step, evidence = PARTS[part]
        extracted = _extract(step)
        assert extracted["extraction"]["complete"], extracted["extraction"]["unexplained_faces"]
        checks, mismatches = compare_evidence(extracted, _load(evidence))
        assert mismatches == [], mismatches
        assert len(checks) >= 15

    def test_hole_plate_details(self):
        ev = _extract(HP_STEP)
        holes = {h["id"]: h for h in ev["geometry"]["features"]["holes"]}
        assert holes["H1"]["counterbore_diameter"] == pytest.approx(11.0)
        assert holes["H1"]["counterbore_depth"] == pytest.approx(6.5)
        assert holes["H2"]["countersink_diameter"] == pytest.approx(9.0)
        assert holes["H2"]["countersink_angle"] == pytest.approx(90.0)
        assert holes["H7"]["type"] == "blind_hole" and holes["H7"]["depth_z"] == pytest.approx(6.0)
        bc = ev["geometry"]["features"]["bolt_circles"]
        assert len(bc) == 1 and bc[0]["diameter"] == pytest.approx(44.0)
        assert sorted(bc[0]["hole_ids"]) == ["H3", "H4", "H6", "H8"]


@pytest.fixture(scope="module")
def hp_auto_run(tmp_path_factory):
    if not FREECAD_PY:
        pytest.skip("FreeCAD 1.1 interpreter not found")
    out = tmp_path_factory.mktemp("a11_hp_auto")
    code, run_data = run_mvp_demo.run_pipeline(step_path=HP_STEP, request_path=HP_REQUEST,
                                               output_dir=str(out), auto_evidence=True)
    return code, run_data, out


class TestEndToEndHolePlate:
    def test_complete_on_a3_at_full_scale(self, hp_auto_run):
        code, run_data, out = hp_auto_run
        assert code == 0
        assert run_data["evidence_source"] == "extracted_from_step"
        assert run_data["drawing_completeness"] == "COMPLETE_VERIFIED"
        summary = run_data["drawing_summary"]
        assert summary["sheet_size"] == "A3" and summary["scale"] == "1:1"
        assert summary["template"].endswith("A3_Landscape_MVP.svg")
        assert summary["annotations_verified"] == summary["annotations_total"] == 15
        assert os.path.exists(out / "extracted_evidence.json")

    def test_layout_and_notes(self, hp_auto_run):
        _, run_data, _ = hp_auto_run
        layout = [r for r in run_data["render_validation"] if r["requirement_id"].startswith("LAYOUT")]
        assert layout and all(r["status"] == "PASS" for r in layout), layout
        notes = run_data["drawing_summary"]["notes"]
        assert "GENERAL TOLERANCES: ISO 2768-m." in " ".join(notes)
        assert notes[-1].endswith("AI-PROPOSED: ENGINEER REVIEW REQUIRED.")

    def test_preview_is_a3(self, hp_auto_run):
        _, run_data, _ = hp_auto_run
        svg = run_data["rendered_artifacts"]["sheet_preview"]["svg"]
        root = ET.parse(svg).getroot()
        assert root.get("viewBox") == "0 0 420.0 297.0"


RENDERER = os.path.join(SPRINTS, "A7_deterministic_renderer", "scripts", "renderer.py")


def _render_callout_anchors(spec, tmp_path, name):
    spec_path = tmp_path / f"{name}.json"
    spec_path.write_text(json.dumps(spec), encoding="utf-8")
    report = tmp_path / f"{name}_report.json"
    proc = subprocess.run([FREECAD_PY, RENDERER, str(spec_path), HP_STEP, str(tmp_path / f"{name}.FCStd"),
                           str(report), HP_EVIDENCE], capture_output=True, text=True, timeout=180)
    assert proc.returncode == 0, proc.stderr[-2000:] + proc.stdout[-2000:]
    data = _load(report)
    assert data["drawing_summary"]["all_annotations_verified"]
    return {r["source"]: tuple(r["page_geometry"]["text_anchor"]) for r in data["render_validation"]
            if r["requirement_id"].startswith("CALL-")}


@needs_freecad
def test_callout_placement_independent_of_proposal_order(tmp_path):
    """Live Gemini listed the callouts in another order than the mock; the sheet must not change."""
    spec = _hp_spec()
    reordered = copy.deepcopy(spec)
    reordered["callouts"] = list(reversed(reordered["callouts"]))
    assert _render_callout_anchors(spec, tmp_path, "a") == _render_callout_anchors(reordered, tmp_path, "b")


@needs_freecad
def test_wrong_hand_evidence_rejected_before_llm(tmp_path):
    step, evidence = PARTS["reference_plate"]
    bad = _load(evidence)
    bad["geometry"]["features"]["pocket_1"]["corner_radius"] = 5.0
    bad_path = tmp_path / "bad_evidence.json"
    bad_path.write_text(json.dumps(bad), encoding="utf-8")
    code, run_data = run_mvp_demo.run_pipeline(step_path=step, evidence_path=str(bad_path),
                                               output_dir=str(tmp_path / "out"))
    assert run_data["execution_status"] == "EVIDENCE_MISMATCH"
    assert run_data["llm_provider"]["type"] == "NOT_INVOKED"
    assert any("corner_radius" in m for m in run_data["evidence_consistency"]["mismatches"])

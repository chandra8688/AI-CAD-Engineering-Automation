"""
test_a8_llm_telemetry.py — Unit and integration tests for LLM provider telemetry
==================================================================================

Verifies telemetry collection and raw model output preservation:
  1. Successful first-attempt model execution captures envelope, unstripped text, and metadata.
  2. Fallback progression correctly tracks attempted models, statuses, and final succeeded model.
  3. Failure across all candidate models records attempt history without crashing trace capture.
  4. Secret sanitization guarantees API keys are never leaked to traces, error messages, or artifacts.
  5. End-to-end pipeline outputs separate provider_execution_trace.json and raw_model_response.json.
  6. Mock provider produces consistent trace artifacts for deterministic runs.
"""

import os
import sys
import json
import shutil
import tempfile
import unittest
from unittest.mock import patch, MagicMock

WORKSPACE_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
if WORKSPACE_ROOT not in sys.path:
    sys.path.insert(0, WORKSPACE_ROOT)

A8_SCRIPTS = os.path.join(WORKSPACE_ROOT, "sprints", "A8_constrained_llm_drawingspec", "scripts")
if A8_SCRIPTS not in sys.path:
    sys.path.insert(0, A8_SCRIPTS)

from llm_provider import RealLLMProvider, MockLLMProvider, get_llm_provider
import run_mvp_demo


class TestA8LLMTelemetry(unittest.TestCase):
    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix="ai_cad_telemetry_test_")
        self.dummy_context = {
            "metadata": {"source_step_file": "test.step"},
            "geometry_observations": {"bounding_box": {"length_x": 120.0, "width_y": 80.0, "thickness_z": 20.0}}
        }
        self.dummy_request = {
            "request_id": "REQ-TEST-001",
            "intent": "Generate test drawing specification"
        }

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    @patch.dict(os.environ, {"GEMINI_API_KEY": "test_secret_gemini_key_12345"})
    @patch("requests.post")
    def test_01_first_model_success_telemetry(self, mock_post):
        """Successful first model captures model identity, unstripped text, envelope, and metadata."""
        raw_text_payload = '```json\n{\n  "metadata": {"version": "1.0", "part_name": "TestPart"}\n}\n```'
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "modelVersion": "gemini-3.5-flash-001",
            "responseId": "resp-smoke-001",
            "usageMetadata": {
                "promptTokenCount": 240,
                "candidatesTokenCount": 110,
                "totalTokenCount": 350
            },
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {
                        "parts": [{"text": raw_text_payload}]
                    }
                }
            ]
        }
        mock_post.return_value = mock_response

        provider = RealLLMProvider(model_name="gemini-3.5-flash")
        result_text = provider.generate_drawingspec(self.dummy_context, self.dummy_request)

        # 1. Output string should be normalized/fence-stripped
        self.assertTrue(result_text.startswith("{"))
        self.assertFalse(result_text.startswith("```"))

        # 2. Trace verification
        trace = provider.get_last_trace()
        self.assertIsNotNone(trace)
        self.assertEqual(trace["requested_model"], "gemini-3.5-flash")
        self.assertEqual(trace["succeeded_model"], "gemini-3.5-flash")
        self.assertEqual(len(trace["attempts"]), 1)

        attempt = trace["attempts"][0]
        self.assertEqual(attempt["attempt"], 1)
        self.assertEqual(attempt["model"], "gemini-3.5-flash")
        self.assertEqual(attempt["http_status"], 200)
        self.assertEqual(attempt["status"], "SUCCESS")
        self.assertGreaterEqual(attempt["latency_seconds"], 0.0)
        self.assertGreaterEqual(trace["total_latency_seconds"], 0.0)

        # 3. Raw preservation verification
        self.assertTrue(trace["raw_envelope_captured"])
        self.assertTrue(trace["unstripped_text_captured"])
        self.assertEqual(trace["unstripped_text"], raw_text_payload)
        self.assertIn("usageMetadata", trace["raw_response_envelope"])

        # 4. Response metadata
        resp_meta = trace["response_metadata"]
        self.assertEqual(resp_meta["model_version"], "gemini-3.5-flash-001")
        self.assertEqual(resp_meta["response_id"], "resp-smoke-001")
        self.assertEqual(resp_meta["finish_reason"], "STOP")
        self.assertEqual(resp_meta["usage_metadata"]["totalTokenCount"], 350)

        # 5. Hashes
        self.assertEqual(len(trace["prompt_sha256"]), 64)
        self.assertEqual(len(trace["request_sha256"]), 64)

    @patch.dict(os.environ, {"GEMINI_API_KEY": "test_secret_gemini_key_12345"})
    @patch("time.sleep", return_value=None)
    @patch("requests.post")
    def test_02_fallback_success_telemetry(self, mock_post, mock_sleep):
        """When primary model returns 429, fallback succeeds and both attempts are recorded."""
        # Attempt 1: 429 busy
        resp_429 = MagicMock()
        resp_429.status_code = 429
        resp_429.text = "Resource exhausted (quota limit reached)"

        # Attempt 2: 200 success from fallback model
        resp_200 = MagicMock()
        resp_200.status_code = 200
        resp_200.json.return_value = {
            "modelVersion": "gemini-3.6-flash-002",
            "responseId": "resp-fallback-002",
            "usageMetadata": {"totalTokenCount": 200},
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {
                        "parts": [{"text": '{"metadata": {"version": "1.0"}}'}]
                    }
                }
            ]
        }
        mock_post.side_effect = [resp_429, resp_200]

        provider = RealLLMProvider(model_name="gemini-3.5-flash")
        result = provider.generate_drawingspec(self.dummy_context, self.dummy_request)

        trace = provider.get_last_trace()
        self.assertEqual(trace["requested_model"], "gemini-3.5-flash")
        self.assertEqual(trace["succeeded_model"], "gemini-3.6-flash")
        self.assertEqual(len(trace["attempts"]), 2)

        self.assertEqual(trace["attempts"][0]["model"], "gemini-3.5-flash")
        self.assertEqual(trace["attempts"][0]["http_status"], 429)
        self.assertEqual(trace["attempts"][0]["status"], "BUSY_429")

        self.assertEqual(trace["attempts"][1]["model"], "gemini-3.6-flash")
        self.assertEqual(trace["attempts"][1]["http_status"], 200)
        self.assertEqual(trace["attempts"][1]["status"], "SUCCESS")

        self.assertEqual(trace["response_metadata"]["model_version"], "gemini-3.6-flash-002")
        mock_sleep.assert_called_once()

    @patch.dict(os.environ, {"GEMINI_API_KEY": "test_secret_gemini_key_12345"})
    @patch("time.sleep", return_value=None)
    @patch("requests.post")
    def test_03_all_fallbacks_failed_telemetry(self, mock_post, mock_sleep):
        """When all candidate models fail, exception is raised and attempt history is preserved."""
        resp_503 = MagicMock()
        resp_503.status_code = 503
        resp_503.text = "Service temporarily unavailable"
        mock_post.return_value = resp_503

        provider = RealLLMProvider(model_name="gemini-3.5-flash")
        with self.assertRaises(RuntimeError) as ctx:
            provider.generate_drawingspec(self.dummy_context, self.dummy_request)

        self.assertIn("Real Gemini LLM call failed across candidate models", str(ctx.exception))

        trace = provider.get_last_trace()
        self.assertIsNotNone(trace)
        self.assertIsNone(trace["succeeded_model"])
        self.assertFalse(trace["raw_envelope_captured"])
        self.assertFalse(trace["unstripped_text_captured"])
        self.assertEqual(len(trace["attempts"]), 4)

        for attempt in trace["attempts"]:
            self.assertEqual(attempt["http_status"], 503)
            self.assertEqual(attempt["status"], "BUSY_503")

    @patch.dict(os.environ, {"GEMINI_API_KEY": "sk_sensitive_credential_99999_xyz"})
    @patch("requests.post")
    def test_04_secret_sanitization_guarantee(self, mock_post):
        """API keys are never written to attempt records, traces, or sanitized error snippets."""
        secret = "sk_sensitive_credential_99999_xyz"

        # Simulate error text that echoes the secret back
        resp_err = MagicMock()
        resp_err.status_code = 400
        resp_err.text = f"Bad request for key {secret}: invalid param"

        resp_ok = MagicMock()
        resp_ok.status_code = 200
        resp_ok.json.return_value = {
            "candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": '{"metadata": {}}'}]}}]
        }
        mock_post.side_effect = [resp_err, resp_ok]

        provider = RealLLMProvider(model_name="gemini-3.5-flash")
        provider.generate_drawingspec(self.dummy_context, self.dummy_request)

        trace = provider.get_last_trace()
        trace_json_str = json.dumps(trace)

        # Assert secret is strictly absent
        self.assertNotIn(secret, trace_json_str, "Secret API key leaked into trace JSON string!")
        self.assertIn("[REDACTED]", trace_json_str, "Sanitized redaction placeholder not found!")

        # Verify endpoint does not have credentials in query string
        for att in trace["attempts"]:
            self.assertNotIn("?key=", att["endpoint"])
            self.assertNotIn(secret, att["endpoint"])

    @patch.dict(os.environ, {"GEMINI_API_KEY": "dummy_pipeline_key_777"})
    @patch("requests.post")
    def test_05_pipeline_trace_artifact_generation(self, mock_post):
        """End-to-end pipeline run writes separate trace and raw response artifacts."""
        valid_spec = {
            "metadata": {"version": "1.0", "part_name": "A4_Prototype_Reference_Plate"},
            "title_block": {"revision": "B", "drawing_number": "DWG-A8-001", "part_name": "A4_Prototype_Reference_Plate"},
            "views": [{"view_id": "TOP", "view_type": "orthographic", "direction": [0.0, 0.0, 1.0], "required": True}],
            "dimensions": [{"dimension_id": "DIM-001", "dimension_type": "linear", "target_view": "TOP", "source_reference": {"type": "semantic", "semantic": "OVERALL_BOUNDING_DIMENSION_X"}, "expected_value": 120.0}],
            "callouts": [{"callout_id": "CALL-001", "feature_id": "HOLE-H1", "callout_type": "hole_diameter", "target_view": "TOP", "nominal_size": 10.0, "displayed_text": "4x \u00d810.0 THRU", "automation_status": "PROVEN_IN_A5"}],
            "validation_requirements": {"required_views": ["TOP"], "required_title_block_fields": ["revision", "drawing_number", "part_name"]},
            "automation_metadata": {"generated_by": "real_llm", "confidence_score": 0.95, "requires_engineer_review": True}
        }
        unstripped = f"```json\n{json.dumps(valid_spec, indent=2)}\n```"

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "modelVersion": "gemini-3.5-flash-test",
            "responseId": "resp-pipeline-test-01",
            "usageMetadata": {"promptTokenCount": 500, "candidatesTokenCount": 250, "totalTokenCount": 750},
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {"parts": [{"text": unstripped}]}
                }
            ]
        }
        mock_post.return_value = mock_resp

        step_path = os.path.join(WORKSPACE_ROOT, "sprints", "A4_reference_drawing_workflow", "outputs", "reference_part.step")
        code, run_data = run_mvp_demo.run_pipeline(
            step_path=step_path,
            mode="valid_output",
            provider_type="real",
            output_dir=self.test_dir
        )

        trace_file = os.path.join(self.test_dir, "provider_execution_trace.json")
        raw_file = os.path.join(self.test_dir, "raw_model_response.json")
        spec_file = os.path.join(self.test_dir, "proposed_drawingspec.json")
        report_json = os.path.join(self.test_dir, "mvp_demo_report.json")
        report_md = os.path.join(self.test_dir, "mvp_demo_report.md")

        # Verify all artifacts exist
        self.assertTrue(os.path.exists(trace_file), "provider_execution_trace.json must exist")
        self.assertTrue(os.path.exists(raw_file), "raw_model_response.json must exist")
        self.assertTrue(os.path.exists(spec_file), "proposed_drawingspec.json must exist")
        self.assertTrue(os.path.exists(report_json), "mvp_demo_report.json must exist")
        self.assertTrue(os.path.exists(report_md), "mvp_demo_report.md must exist")

        with open(trace_file, "r") as f:
            trace_data = json.load(f)
        self.assertEqual(trace_data["succeeded_model"], "gemini-3.5-flash")
        self.assertTrue(trace_data["raw_envelope_captured"])
        self.assertTrue(trace_data["unstripped_text_captured"])
        self.assertIn("reproducibility_disclaimer", trace_data)

        with open(raw_file, "r") as f:
            raw_data = json.load(f)
        self.assertTrue(raw_data["captured"])
        self.assertEqual(raw_data["unstripped_text"], unstripped)
        self.assertEqual(raw_data["response_envelope"]["responseId"], "resp-pipeline-test-01")

        with open(spec_file, "r") as f:
            spec_data = json.load(f)
        self.assertEqual(spec_data["metadata"]["part_name"], "A4_Prototype_Reference_Plate")

        with open(report_json, "r") as f:
            rep_data = json.load(f)
        self.assertIn("llm_execution_trace", rep_data)
        self.assertEqual(rep_data["llm_execution_trace"]["succeeded_model"], "gemini-3.5-flash")

        with open(report_md, "r") as f:
            md_content = f.read()
        self.assertIn("provider_execution_trace.json", md_content)
        self.assertIn("raw_model_response.json", md_content)
        self.assertNotIn("dummy_pipeline_key_777", md_content)

    def test_06_mock_provider_trace_generation(self):
        """MockLLMProvider generates execution trace and marks raw envelope as not applicable."""
        mock_p = MockLLMProvider("valid_output")
        res = mock_p.generate_drawingspec(self.dummy_context, self.dummy_request)
        self.assertTrue(isinstance(res, str))

        trace = mock_p.get_last_trace()
        self.assertIsNotNone(trace)
        self.assertEqual(trace["provider_type"], "MOCK")
        self.assertEqual(trace["succeeded_model"], "mock")
        self.assertFalse(trace["raw_envelope_captured"])
        self.assertTrue(trace["unstripped_text_captured"])

    @patch.dict(os.environ, {"GEMINI_API_KEY": "sk_supersecret_pipeline_failure_token_888"})
    @patch("time.sleep", return_value=None)
    @patch("requests.post")
    def test_07_pipeline_provider_failure_persists_trace(self, mock_post, mock_sleep):
        """When all candidate models fail, pipeline records PROVIDER_FAILED and writes trace to disk."""
        secret_key = "sk_supersecret_pipeline_failure_token_888"
        resp_503 = MagicMock()
        resp_503.status_code = 503
        resp_503.text = f"Backend unavailable for key {secret_key}"
        mock_post.return_value = resp_503

        step_path = os.path.join(WORKSPACE_ROOT, "sprints", "A4_reference_drawing_workflow", "outputs", "reference_part.step")
        code, run_data = run_mvp_demo.run_pipeline(
            step_path=step_path,
            mode="valid_output",
            provider_type="real",
            output_dir=self.test_dir
        )

        # 1. Non-zero exit code and PROVIDER_FAILED status
        self.assertEqual(code, 2, "Pipeline should return 2 on provider failure")
        self.assertEqual(run_data["execution_status"], "PROVIDER_FAILED")
        self.assertEqual(run_data["failure_details"]["category"], "PROVIDER_GENERATION_FAILED")
        self.assertIn("attempted_models_summary", run_data["failure_details"])
        self.assertEqual(len(run_data["failure_details"]["attempted_models_summary"]), 4)

        # 2. Provider trace is written to disk with all attempts
        trace_file = os.path.join(self.test_dir, "provider_execution_trace.json")
        self.assertTrue(os.path.exists(trace_file), "provider_execution_trace.json must exist even on failure")

        with open(trace_file, "r") as f:
            trace_data = json.load(f)
        self.assertIsNone(trace_data["succeeded_model"])
        self.assertEqual(len(trace_data["attempts"]), 4)
        for att in trace_data["attempts"]:
            self.assertEqual(att["http_status"], 503)
            self.assertEqual(att["status"], "BUSY_503")

        # 3. No DrawingSpec fabricated; raw response marked uncaptured
        spec_file = os.path.join(self.test_dir, "proposed_drawingspec.json")
        self.assertFalse(os.path.exists(spec_file), "proposed_drawingspec.json must NOT be fabricated on failure")

        raw_file = os.path.join(self.test_dir, "raw_model_response.json")
        self.assertTrue(os.path.exists(raw_file))
        with open(raw_file, "r") as f:
            raw_data = json.load(f)
        self.assertFalse(raw_data["captured"])
        self.assertIsNone(raw_data["unstripped_text"])
        self.assertIsNone(raw_data["response_envelope"])

        # 4. Renderer was NOT invoked
        fcstd_file = os.path.join(self.test_dir, "mechanical_drawing.FCStd")
        dxf_file = os.path.join(self.test_dir, "mechanical_drawing.dxf")
        self.assertFalse(os.path.exists(fcstd_file), "Renderer FCStd drawing must not be created")
        self.assertFalse(os.path.exists(dxf_file), "Renderer DXF export must not be created")

        # 5. Validation was not invoked
        self.assertEqual(run_data["validation_result"]["status"], "NOT_EVALUATED")

        # 6. No credentials appear in any saved artifact
        for fname in os.listdir(self.test_dir):
            fpath = os.path.join(self.test_dir, fname)
            if os.path.isfile(fpath):
                with open(fpath, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read()
                self.assertNotIn(
                    secret_key,
                    content,
                    f"Secret credential leaked into artifact: {fname}"
                )


if __name__ == "__main__":
    unittest.main()

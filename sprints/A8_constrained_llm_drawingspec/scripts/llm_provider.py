import os
import json

class BaseLLMProvider:
    """Base interface for all LLM providers in the CAD harness."""
    def generate_drawingspec(self, context, request):
        raise NotImplementedError

    def get_provider_status(self):
        raise NotImplementedError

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

    def generate_drawingspec(self, context, request):
        if self.mode == "malformed_json":
            return "{ invalid json"

        spec = {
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
                    "view_id": "FRONT",
                    "view_type": "orthographic",
                    "direction": [0.0, 0.0, 1.0],
                    "required": True
                }
            ],
            "dimensions": [
                {
                    "dimension_id": "DIM-001",
                    "dimension_type": "linear",
                    "target_view": "FRONT",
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
                    "target_view": "FRONT",
                    "nominal_size": 10.0,
                    "displayed_text": "4x \u00d810.0 THRU",
                    "automation_status": "PROVEN_IN_A5"
                }
            ],
            "validation_requirements": {
                "required_views": ["FRONT"],
                "required_title_block_fields": ["revision", "drawing_number", "part_name"]
            },
            "automation_metadata": {
                "generated_by": "mock_llm",
                "confidence_score": 0.95,
                "requires_engineer_review": False
            }
        }

        if self.mode == "wrong_dimension":
            spec["dimensions"][0]["expected_value"] = 130.0
            # Allow callout through Gate 2 so Gate 3 (dimension check) fires
            spec["callouts"][0]["requires_engineer_review"] = True

        if self.mode == "nonexistent_feature":
            spec["callouts"][0]["feature_id"] = "HOLE-H99"
            # Gate 1 (existence) fires before Gate 2; no change needed.

        if self.mode == "unsupported_tolerance":
            spec["dimensions"][0]["tolerance"] = {"type": "symmetric", "value": 0.1}
            # Allow callout through Gate 2 so Gate 4 (tolerance guard) fires
            spec["callouts"][0]["requires_engineer_review"] = True

        if self.mode == "invalid_reference":
            spec["dimensions"][0]["source_reference"] = {"type": "implementation", "value": "Edge99"}
            # Allow callout through Gate 2 so Gate 5 (topology reference guard) fires
            spec["callouts"][0]["requires_engineer_review"] = True

        if self.mode == "valid_assumption":
            spec["automation_metadata"]["requires_engineer_review"] = True
            spec["metadata"]["datum_assumption"] = "Assumed Datum A is bottom face"

        # valid_output: HOLE-H1 has 3 siblings at D=10 → ambiguous by diameter.
        # Correct LLM behaviour: flag for engineer review.
        if self.mode == "valid_output":
            spec["automation_metadata"]["requires_engineer_review"] = True

        # ambiguous_no_review / ambiguous_hole:
        # HOLE-H1 exists in evidence but has 3 diameter-siblings.
        # No engineer review flag → EvidenceValidator must REJECT.
        if self.mode in ("ambiguous_hole", "ambiguous_no_review"):
            spec["automation_metadata"]["requires_engineer_review"] = False

        # ambiguous_with_review:
        # HOLE-H1 exists and is ambiguous, but LLM correctly escalates.
        # EvidenceValidator must PASS.
        if self.mode == "ambiguous_with_review":
            spec["automation_metadata"]["requires_engineer_review"] = True

        # unique_hole:
        # Hypothetical single D=12 hole (not in reference spec, used only in
        # validator unit tests that build a custom evidence dict).
        # This mode generates a callout for HOLE-H99 to simulate the concept;
        # actual uniqueness tests use the EvidenceValidator directly with custom evidence.
        if self.mode == "unique_hole":
            # For the reference spec, use HOLE-H1 with review flag as a safe stand-in.
            spec["automation_metadata"]["requires_engineer_review"] = True

        return json.dumps(spec, indent=2)

    def get_provider_status(self):
        return {
            "type": "MOCK",
            "provider_name": "MockLLMProvider",
            "mode": self.mode,
            "is_real_model": False,
            "note": "Deterministic simulation for pipeline validation. No external API calls made."
        }


class RealLLMProvider(BaseLLMProvider):
    """
    Real LLM provider integration stub (A8.1 integration point).
    Attempts to connect to Gemini/OpenAI using standard environment variables.
    Fails closed if unconfigured without blocking the rest of the harness.
    """
    def __init__(self, model_name="gemini-1.5-pro"):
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

    def is_available(self):
        return bool(self.api_key)

    def get_provider_status(self):
        return {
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

    def generate_drawingspec(self, context, request):
        if not self.is_available():
            raise RuntimeError(
                "Real LLM access unavailable: No API key found in environment. "
                "Set GEMINI_API_KEY or GOOGLE_API_KEY, or use MockLLMProvider for deterministic execution."
            )
        
        # When an API key is available, we construct the prompt adhering to drawingspec_generation_prompt.md
        prompt_content = f"Context:\n{json.dumps(context, indent=2)}\n\nRequest:\n{json.dumps(request, indent=2)}"
        
        if self.provider_kind == "gemini":
            try:
                import google.generativeai as genai
                genai.configure(api_key=self.api_key)
                model = genai.GenerativeModel(self.model_name)
                response = model.generate_content(prompt_content)
                text = response.text.strip()
                # Strip markdown code blocks if wrapped
                if text.startswith("```json"):
                    text = text[7:]
                if text.startswith("```"):
                    text = text[3:]
                if text.endswith("```"):
                    text = text[:-3]
                return text.strip()
            except Exception as e:
                raise RuntimeError(f"Real Gemini LLM call failed: {e}")
        elif self.provider_kind == "openai":
            try:
                import urllib.request
                headers = {
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self.api_key}"
                }
                payload = {
                    "model": "gpt-4o-mini",
                    "messages": [
                        {"role": "system", "content": "You are a CAD drawing spec generator. Return JSON only."},
                        {"role": "user", "content": prompt_content}
                    ],
                    "temperature": 0.0
                }
                req = urllib.request.Request(
                    "https://api.openai.com/v1/chat/completions",
                    data=json.dumps(payload).encode("utf-8"),
                    headers=headers
                )
                with urllib.request.urlopen(req, timeout=30) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    text = data["choices"][0]["message"]["content"].strip()
                    if text.startswith("```json"):
                        text = text[7:]
                    if text.startswith("```"):
                        text = text[3:]
                    if text.endswith("```"):
                        text = text[:-3]
                    return text.strip()
            except Exception as e:
                raise RuntimeError(f"Real OpenAI LLM call failed: {e}")


def get_llm_provider(provider_type="auto", mode="valid_output", model_name="gemini-1.5-pro"):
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



"""Mocked generation and independently checked verification."""

import json
from json import dumps

import pytest
import httpx

from app.core.config import settings
from app.services import baseline_generation as generation
from app.services.ai.ai_service import (
    AIProviderResponseError, GeminiAIService, GeminiAuthenticationError, MalformedAIJSONError, MockAIService,
)
from app.services.technology_catalogue import TEMPLATES
from test_baseline_allocation import allocate, template_skills


class Provider:
    model = "fixture"

    def __init__(self, mode="normal"):
        self.mode = mode
        self.calls = []

    async def generate_json(self, prompt, instructions):
        data = json.loads(prompt)
        self.calls.append(data)
        if self.mode == "timeout":
            raise TimeoutError
        if self.mode == "authentication":
            raise GeminiAuthenticationError("Provider fixture reason")
        if "questions" in data:
            approve = self.mode != "inconclusive" and not (self.mode == "retry" and len(self.calls) == 2)
            return {"verdict": "APPROVED" if approve else "INCONCLUSIVE", "findings": [
                {"slot_id": row["allocation_slot_id"], "verdict": "APPROVED", "correct_option_id": "A", "reason": "Fixture"}
                for row in data["questions"]
            ]}
        questions = [
            {"slot_id": slot["slot_id"], "prompt": f"Fixture question number {slot['order']}",
             "options": [{"id": key, "text": f"Fixture option {key}"} for key in "ABCD"],
             "correct_option_id": "A", "explanation": "Fixture explanation"}
            | ({"target_level": slot["target_level"]} if slot.get("target_level") is not None else {})
            | ({"primary_skill_id": slot["skill"]["skill_id"]} if slot.get("self_rating") is not None else {})
            for slot in data["context"]["slots"]
        ]
        if self.mode == "duplicate":
            questions[0]["prompt"] = questions[-1]["prompt"]
        if self.mode == "short":
            questions.pop()
        if self.mode == "metadata":
            questions[0]["weight"] = 1
        if self.mode == "bad_key":
            questions[0]["correct_option_id"] = "Z"
        return {"questions": questions}


@pytest.mark.asyncio
@pytest.mark.parametrize("fault", [
    "missing_field", "wrong_type", "too_many", "repeated_slot", "missing_option",
    "extra_option", "duplicate_option", "missing_key", "unknown_skill",
    "wrong_level", "boolean_level", "malformed_option",
])
async def test_weighted_response_rejects_invalid_questions_before_independent_review(monkeypatch, fault):
    from test_weighted_baseline import allocation, entries

    plan = allocation(entries(3, 1))

    class Invalid(Provider):
        async def generate_json(self, prompt, instructions):
            response = await super().generate_json(prompt, instructions)
            questions = response["questions"]
            first = questions[0]
            if fault == "missing_field":
                first.pop("prompt")
            elif fault == "wrong_type":
                first["prompt"] = 42
            elif fault == "too_many":
                questions.append(first)
            elif fault == "repeated_slot":
                questions[-1]["slot_id"] = first["slot_id"]
            elif fault == "missing_option":
                first["options"].pop()
            elif fault == "extra_option":
                first["options"].append(first["options"][0])
            elif fault == "duplicate_option":
                first["options"][1]["text"] = first["options"][0]["text"]
            elif fault == "missing_key":
                first.pop("correct_option_id")
            elif fault == "unknown_skill":
                first["primary_skill_id"] = "unapproved-skill"
            elif fault == "wrong_level":
                first["target_level"] = 4
            elif fault == "boolean_level":
                next(question for question in questions if question["target_level"] == 1)["target_level"] = True
            else:
                first["options"][0] = ["A", "bad"]
            return response

    provider = Invalid()
    monkeypatch.setattr(generation, "get_ai_service", lambda: provider)
    with pytest.raises(generation.GenerationFailure, match="invalid_generation"):
        await generation.generate_verified(plan, "web_development", [])
    assert len(provider.calls) == 3
    assert all("questions" not in call for call in provider.calls)


@pytest.mark.asyncio
@pytest.mark.parametrize("message", [
    "empty provider response", "Structured response is not valid JSON",
    "Structured response reached its output limit",
])
async def test_malformed_provider_output_never_publishes(message, monkeypatch):
    class Malformed:
        calls = 0

        async def generate_json(self, prompt, instructions):
            Malformed.calls += 1
            raise MalformedAIJSONError(message)

    monkeypatch.setattr(generation, "get_ai_service", Malformed)
    with pytest.raises(generation.GenerationFailure, match="invalid_generation") as exc:
        await generation.generate_verified(plan(), "web_development", [])
    assert exc.value.cycles == 3 and Malformed.calls == 3


@pytest.mark.asyncio
async def test_missing_provider_candidate_is_a_sanitized_failure(monkeypatch):
    class Empty:
        calls = 0

        async def generate_json(self, prompt, instructions):
            Empty.calls += 1
            raise AIProviderResponseError("provider returned no candidate")

    monkeypatch.setattr(generation, "get_ai_service", Empty)
    with pytest.raises(generation.GenerationFailure) as exc:
        await generation.generate_verified(plan(), "web_development", [])
    assert str(exc.value) == "invalid_provider_response" and exc.value.cycles == 1
    assert Empty.calls == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(("status", "code"), [
    (404, "provider_model_unavailable"), (400, "provider_configuration_error"),
    (429, "provider_rate_limited"), (500, "provider_unavailable"), (503, "provider_unavailable"),
    (None, "provider_network_error"),
])
async def test_baseline_preserves_sanitized_provider_category(monkeypatch, status, code):
    class Failure:
        async def generate_json(self, prompt, instructions):
            request = httpx.Request("POST", "https://example.invalid")
            if status is None:
                raise httpx.ConnectError("private transport diagnostics", request=request)
            httpx.Response(status, request=request).raise_for_status()

    monkeypatch.setattr(generation, "get_ai_service", Failure)
    with pytest.raises(generation.GenerationFailure) as exc:
        await generation.generate_verified(plan(), "web_development", [])
    assert str(exc.value) == code and exc.value.cycles == 1


def plan():
    return allocate(TEMPLATES[0], template_skills(TEMPLATES[0]))


@pytest.mark.asyncio
@pytest.mark.parametrize("mode,calls", [("normal", 2), ("retry", 4)])
async def test_complete_verified_attempt(mode, calls, monkeypatch):
    provider = Provider(mode)
    monkeypatch.setattr(generation, "get_ai_service", lambda: provider)
    snapshot = await generation.generate_verified(plan(), "web_development", [])
    assert len(snapshot.questions) == 24 and len(provider.calls) == calls
    assert snapshot.questions[0].verification_metadata["verdict"] == "APPROVED"
    assert not any("self_rating" in json.dumps(call) for call in provider.calls)


@pytest.mark.asyncio
@pytest.mark.parametrize("mode,error,calls", [
    ("timeout", "provider_timeout", 1), ("duplicate", "invalid_generation", 3), ("short", "invalid_generation", 3),
    ("metadata", "invalid_generation", 3), ("bad_key", "invalid_generation", 3),
    ("inconclusive", "verification_inconclusive", 6),
])
async def test_generation_fails_closed(mode, error, calls, monkeypatch):
    provider = Provider(mode)
    monkeypatch.setattr(generation, "get_ai_service", lambda: provider)
    with pytest.raises(generation.GenerationFailure, match=error):
        await generation.generate_verified(plan(), "web_development", [])
    assert len(provider.calls) == calls


@pytest.mark.asyncio
async def test_mock_rejected(monkeypatch):
    monkeypatch.setattr(generation, "get_ai_service", MockAIService)
    with pytest.raises(generation.GenerationFailure, match="provider_unavailable"):
        await generation.generate_verified(plan(), "web_development", [])


@pytest.mark.asyncio
async def test_real_provider_wire_shape_keeps_student_data_out_of_system_instruction(monkeypatch):
    captured = []

    class Transport:
        def __init__(self, timeout):
            assert timeout == 45.0

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        async def post(self, url, *, headers, json):
            captured.append(json)
            return httpx.Response(200, request=httpx.Request("POST", url), json={
                "candidates": [{"content": {"parts": [{"text": '{"questions":[]}' }]}}],
            })

    monkeypatch.setattr(httpx, "AsyncClient", Transport)
    provider = GeminiAIService("fixture-key", "fixture-model")
    assert await provider.generate_json("untrusted fixture", generation._GENERATOR) == {"questions": []}
    body = captured[0]
    assert body["contents"] == [{"role": "user", "parts": [{"text": "untrusted fixture"}]}]
    assert "untrusted fixture" not in body["systemInstruction"]["parts"][0]["text"]
    assert body["generationConfig"]["maxOutputTokens"] == settings.GEMINI_BASELINE_MAX_OUTPUT_TOKENS == 16384


@pytest.mark.asyncio
async def test_non_baseline_native_structured_request_keeps_8192_budget(monkeypatch):
    captured = []

    class Transport:
        def __init__(self, timeout):
            assert timeout == 45.0

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        async def post(self, url, *, headers, json):
            captured.append(json)
            return httpx.Response(200, request=httpx.Request("POST", url), json={
                "candidates": [{"content": {"parts": [{"text": '{"questions":[]}' }]}}],
            })

    monkeypatch.setattr(httpx, "AsyncClient", Transport)
    provider = GeminiAIService("fixture-key", "fixture-model")
    await provider.generate_json("fixture", "Internship workflow v2. Generate a blueprint.")
    assert captured[0]["generationConfig"]["maxOutputTokens"] == 8192


@pytest.mark.asyncio
async def test_truncated_baseline_is_logged_and_cannot_pass_as_valid_json(monkeypatch, caplog):
    def truncate(request):
        return httpx.Response(200, json={"candidates": [{
            "finishReason": "MAX_TOKENS", "content": {"parts": [{"text": '{"questions":[]}'}]},
        }]})

    client = httpx.AsyncClient(transport=httpx.MockTransport(truncate))
    monkeypatch.setattr(httpx, "AsyncClient", lambda **_: client)
    provider = GeminiAIService("fixture-key", "fixture-model")
    with pytest.raises(MalformedAIJSONError, match="output limit"):
        await provider.generate_json("fixture", generation._GENERATOR)
    assert "reached maxOutputTokens" in caplog.text and "limit=16384" in caplog.text


@pytest.mark.asyncio
@pytest.mark.parametrize("failed_stage", [1, 2])
async def test_native_401_is_safe_and_not_retried(failed_stage, monkeypatch, caplog):
    fixture = Provider()
    calls = []

    class Transport:
        def __init__(self, **_):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        async def post(self, url, *, headers, json):
            assert headers["x-goog-api-key"] == "credential-fixture"
            assert "credential-fixture" not in url
            calls.append(url)
            request = httpx.Request("POST", url)
            if len(calls) == failed_stage:
                return httpx.Response(401, request=request, json={"error": {"message": "provider-body-fixture"}})
            output = await fixture.generate_json(json["contents"][0]["parts"][0]["text"], "")
            return httpx.Response(200, request=request, json={
                "candidates": [{"content": {"parts": [{"text": dumps(output)}]}}],
            })

    monkeypatch.setattr(httpx, "AsyncClient", Transport)
    monkeypatch.setattr(generation, "get_ai_service", lambda: GeminiAIService("credential-fixture", "fixture-model"))
    with pytest.raises(generation.GenerationFailure, match="provider_authentication_failed"):
        await generation.generate_verified(plan(), "web_development", [])
    assert len(calls) == failed_stage
    assert "credential-fixture" not in caplog.text and "provider-body-fixture" not in caplog.text

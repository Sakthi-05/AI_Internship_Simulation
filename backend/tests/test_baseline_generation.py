"""Mocked generation and independently checked verification."""

import json
from json import dumps

import pytest
import httpx

from app.services import baseline_generation as generation
from app.services.ai.ai_service import GeminiAIService, GeminiAuthenticationError, MockAIService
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
    assert body["generationConfig"]["maxOutputTokens"] == 8192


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

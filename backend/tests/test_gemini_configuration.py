"""Verify dotenv discovery, process precedence and rotating the cached provider."""

import httpx
import pytest

from app.core.config import Settings
from app.services.ai import ai_service
from app.services import internship_telemetry as telemetry


def test_dotenv_location_and_environment_precedence(monkeypatch, tmp_path):
    configured_path = Settings.model_config["env_file"]
    assert configured_path.is_absolute() and configured_path.parent.name == "backend"
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setitem(Settings.model_config, "env_file", tmp_path / "fixture.env")
    (tmp_path / "fixture.env").write_text("GEMINI_API_KEY=fixture-configured\n", encoding="utf-8")
    assert Settings().GEMINI_API_KEY == "fixture-configured"
    monkeypatch.setenv("GEMINI_API_KEY", "fixture-override")
    assert Settings().GEMINI_API_KEY == "fixture-override"


@pytest.mark.parametrize("key", ["fixture-first", "fixture-second"])
def test_gemini_client_uses_current_resolved_key(monkeypatch, key):
    monkeypatch.setattr(ai_service.settings, "GEMINI_API_KEY", "fixture-initial")
    initial = ai_service.get_ai_service()
    monkeypatch.setattr(ai_service.settings, "GEMINI_API_KEY", key)
    provider = ai_service.get_ai_service()
    assert provider is not initial and ai_service.get_ai_service() is provider
    assert provider.api_key == key


@pytest.mark.parametrize(("status", "body", "category"), [
    (429, {}, "provider_rate_limited"),
    (429, {"error": {"details": [{"reason": "QUOTA_EXCEEDED"}]}}, "provider_quota_exhausted"),
    (503, {}, "provider_unavailable"),
    (401, {}, "provider_authentication_failed"),
    (400, {}, "provider_configuration_error"),
])
def test_generation_provider_failure_categories(status, body, category):
    request = httpx.Request("POST", "https://example.invalid")
    response = httpx.Response(status, request=request, json=body, headers={"Retry-After": "17"})
    with pytest.raises(httpx.HTTPStatusError) as failure:
        response.raise_for_status()
    assert ai_service.generation_provider_failure(failure.value) == category
    assert ai_service._retry_after(response) == 17


def test_generation_timeout_is_reported_separately_from_network_errors():
    assert ai_service.generation_provider_failure(httpx.ReadTimeout("private")) == "provider_timeout"
    assert ai_service.generation_provider_failure(httpx.ConnectError("private")) == "provider_network_error"


@pytest.mark.asyncio
async def test_task_transport_diagnostics_link_retries_to_the_pipeline(monkeypatch):
    statuses = iter([503, 200])

    def reply(request):
        if next(statuses) == 503:
            return httpx.Response(503, json={"error": {"status": "UNAVAILABLE", "message": "private"}})
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "{}"}]}}]})

    client = httpx.AsyncClient(transport=httpx.MockTransport(reply), trust_env=False)
    monkeypatch.setattr(ai_service.httpx, "AsyncClient", lambda **kwargs: client)
    provider = ai_service.GeminiAIService("fixture", "gemini-3.5-flash-lite")
    monkeypatch.setattr(provider, "OVERLOAD_RETRY_DELAYS_SECONDS", (0, 0))
    observation = telemetry.Observation()
    token = telemetry.current.set(observation)
    try:
        with telemetry.provider_phase("independent_verification", 2, True):
            await provider._call("synthetic fixture", None, json_mode=True)
        telemetry.validation_failed("verification_rejected", detail={"missing_criteria": ["scope"]})
    finally:
        telemetry.current.reset(token)

    first, second = observation.requests
    assert first["http_status"] == 503
    assert first["usage"]["diagnostic"] == {
        "stage": "independent_verification", "cycle": 2, "corrective": True,
        "transport_attempt": 1, "retry_decision": "retry_transport",
        "provider_status": "UNAVAILABLE", "provider_category": "provider_unavailable",
    }
    assert second["outcome"] == "verification_rejected"
    assert second["usage"]["diagnostic"]["transport_attempt"] == 2
    assert second["usage"]["diagnostic"]["validation"] == {"missing_criteria": ["scope"]}
    assert "private" not in repr(observation.requests)


@pytest.mark.asyncio
@pytest.mark.parametrize("stage", ["technical_evaluation", "defence_questions", "defence_evaluation",
                                   "sprint_assessment", "adaptive_task", "workplace_event",
                                   "workplace_response", "final_synthesis"])
async def test_provider_overload_is_bounded_and_recovers_on_next_operation(monkeypatch, stage):
    statuses = iter([503, 503, 503, 200])
    requests = []
    def reply(request):
        status = next(statuses)
        requests.append(status)
        if status == 503:
            return httpx.Response(status, json={"error": {"status": "UNAVAILABLE"}})
        return httpx.Response(status, json={"candidates": [{"content": {"parts": [{"text": "{}"}]}}]})
    original_client = httpx.AsyncClient
    monkeypatch.setattr(ai_service.httpx, "AsyncClient",
                        lambda **kwargs: original_client(transport=httpx.MockTransport(reply), trust_env=False))
    provider = ai_service.GeminiAIService("fixture", "gemini-3.5-flash-lite")
    monkeypatch.setattr(provider, "OVERLOAD_RETRY_DELAYS_SECONDS", (0, 0))
    with telemetry.provider_phase(stage, 1, False):
        with pytest.raises(httpx.HTTPStatusError) as exc:
            await provider._call("synthetic fixture", "Internship workflow v2.", json_mode=True)
        assert ai_service.generation_provider_failure(exc.value) == "provider_unavailable"
        assert requests == [503, 503]
        assert await provider._call("synthetic fixture", "Internship workflow v2.", json_mode=True) == "{}"
    assert requests == [503, 503, 503, 200]


@pytest.mark.asyncio
async def test_invalid_native_configuration_is_not_retried_and_diagnostics_are_sanitized(monkeypatch):
    requests = []
    def respond(request):
        requests.append(request)
        return httpx.Response(400, json={"error": {
            "code": 400, "status": "INVALID_ARGUMENT",
            "message": "The specified schema produces a constraint that has too many states for serving. private input",
            "details": [{"fieldViolations": [
                {"field": "generationConfig.responseJsonSchema", "description": "private input"},
                {"field": "private input", "description": "private input"},
            ]}],
        }})
    client = httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)
    monkeypatch.setattr(ai_service.httpx, "AsyncClient", lambda **kwargs: client)
    provider = ai_service.GeminiAIService("fixture", "gemini-3.5-flash-lite")
    observation = telemetry.Observation()
    token = telemetry.current.set(observation)
    try:
        with telemetry.provider_phase("defence_evaluation", 1, False):
            with pytest.raises(httpx.HTTPStatusError) as failure:
                await provider._call("synthetic", None, json_mode=True, response_schema={"type": "object"})
        assert ai_service.generation_provider_failure(failure.value) == "provider_configuration_error"
    finally:
        telemetry.current.reset(token)
    assert len(requests) == 1
    diagnostic = observation.requests[0]["usage"]["diagnostic"]
    assert diagnostic["retry_decision"] == "stop_non_transient"
    assert diagnostic["provider_error_code"] == 400
    assert diagnostic["provider_parameter"] == "generationConfig.responseJsonSchema"
    assert diagnostic["provider_field_violations"] == [{"field": "generationConfig.responseJsonSchema"}]
    assert "private input" not in repr(diagnostic)

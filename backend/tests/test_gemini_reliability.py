import asyncio

import httpx
import pytest

from app.services.ai import ai_service


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("status", "error", "category", "recover"),
    [
        (400, {"details": [{"reason": "API_KEY_INVALID"}]}, "provider_authentication_failed", False),
        (400, {"details": [{}]}, "provider_configuration_error", False),
        (401, {}, "provider_authentication_failed", False),
        (403, {}, "provider_authentication_failed", False),
        (404, {}, "provider_model_unavailable", False),
        (408, {}, "provider_timeout", True),
        (429, {"details": [{"violations": [{"quotaId": "GenerateRequestsPerDay"}]}]}, "provider_quota_exhausted", False),
        (429, {"details": [{"violations": [{"quotaValue": "0"}]}]}, "provider_quota_exhausted", False),
        (429, {"details": [{"reason": "API_KEY_SERVICE_BLOCKED"}]}, "provider_authentication_failed", False),
        (429, {"details": [{"reason": []}]}, "provider_rate_limited", True),
        (500, {}, "provider_unavailable", True),
        (502, {}, "provider_unavailable", True),
        (503, {}, "provider_unavailable", True),
        (504, {}, "provider_unavailable", True),
    ],
)
async def test_gemini_status_recovery(monkeypatch, status, error, category, recover):
    attempts, waits = [], []

    def response(request):
        attempts.append(request)
        if len(attempts) == 1:
            return httpx.Response(status, json={"error": error}, headers={"Retry-After": "2"})
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": '{"result": true}'}]}}]})

    async def sleep(delay):
        waits.append(delay)

    client = httpx.AsyncClient(transport=httpx.MockTransport(response))
    monkeypatch.setattr(ai_service.httpx, "AsyncClient", lambda **_: client)
    monkeypatch.setattr(ai_service.asyncio, "sleep", sleep)
    provider = ai_service.GeminiAIService("synthetic-key", "test-model")
    if recover:
        assert await provider.generate_json("Synthetic prompt") == {"result": True}
        assert waits == [2]
    else:
        with pytest.raises(httpx.HTTPStatusError) as exc:
            await provider.generate_json("Synthetic prompt")
        assert ai_service.generation_provider_failure(exc.value) == category
        assert waits == []
    assert len(attempts) == (2 if recover else 1)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("body", "expected"),
    [
        (b"not json", ai_service.MalformedAIJSONError),
        (b'{"candidates": {}, "promptFeedback": {"blockReason": "SAFETY"}}', ai_service.AIProviderResponseError),
        (b'{"candidates": [{"content": {"parts": {"text": "bad"}}}]}', ai_service.AIProviderResponseError),
    ],
)
async def test_gemini_success_status_still_requires_valid_envelope(monkeypatch, body, expected):
    attempts = []

    def response(request):
        attempts.append(request)
        return httpx.Response(200, content=body)

    client = httpx.AsyncClient(transport=httpx.MockTransport(response))
    monkeypatch.setattr(ai_service.httpx, "AsyncClient", lambda **_: client)
    with pytest.raises(expected) as exc:
        await ai_service.GeminiAIService("synthetic-key", "test-model").generate_json("Synthetic prompt")
    assert ai_service.generation_provider_failure(exc.value) == "invalid_provider_response"
    assert len(attempts) == 1


@pytest.mark.asyncio
async def test_review_retry_backoff_is_exponential_with_bounded_jitter(monkeypatch):
    attempts, waits = [], []

    def response(request):
        attempts.append(request)
        return httpx.Response(503)

    async def sleep(delay):
        waits.append(delay)

    client = httpx.AsyncClient(transport=httpx.MockTransport(response))
    monkeypatch.setattr(ai_service.httpx, "AsyncClient", lambda **_: client)
    monkeypatch.setattr(ai_service.asyncio, "sleep", sleep)
    monkeypatch.setattr(ai_service.random, "uniform", lambda low, high: high)
    with pytest.raises(httpx.HTTPStatusError):
        await ai_service.GeminiAIService("synthetic-key", "test-model").generate_json(
            "Synthetic prompt", "You are a senior engineering reviewer",
        )
    assert len(attempts) == 3
    assert waits == [1.25, 2.5]


@pytest.mark.asyncio
async def test_retry_after_beyond_wait_budget_does_not_dispatch_again(monkeypatch):
    attempts = []

    def response(request):
        attempts.append(request)
        return httpx.Response(503, headers={"Retry-After": "30"})

    client = httpx.AsyncClient(transport=httpx.MockTransport(response))
    monkeypatch.setattr(ai_service.httpx, "AsyncClient", lambda **_: client)
    with pytest.raises(httpx.HTTPStatusError):
        await ai_service.GeminiAIService("synthetic-key", "test-model").generate_text("Synthetic prompt")
    assert len(attempts) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("outer_cancel", [False, True])
async def test_attempt_deadline_cancels_slow_transport_without_overriding_workflow_deadline(monkeypatch, outer_cancel):
    attempts = []
    blocked = asyncio.Event()

    async def response(request):
        attempts.append(request)
        if len(attempts) == 1:
            await blocked.wait()
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "Recovered"}]}}]})

    client = httpx.AsyncClient(transport=httpx.MockTransport(response))
    monkeypatch.setattr(ai_service.httpx, "AsyncClient", lambda **_: client)
    monkeypatch.setattr(ai_service.settings, "GEMINI_REQUEST_TIMEOUT_SECONDS", 0.01)
    provider = ai_service.GeminiAIService("synthetic-key", "test-model")
    monkeypatch.setattr(provider, "OVERLOAD_RETRY_DELAYS_SECONDS", (0, 0))
    if outer_cancel:
        async def stop_workflow():
            while not attempts:
                await asyncio.sleep(0)
            task.cancel()

        task = asyncio.create_task(provider.generate_text("Synthetic prompt"))
        await stop_workflow()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert len(attempts) == 1
    else:
        assert await provider.generate_text("Synthetic prompt") == "Recovered"
        assert len(attempts) == 2

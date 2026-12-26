import pytest

from phase5_integrated_runner import STAGES, StopVerification, VerificationBudget, verify_database


def test_order_and_unscoped_transport_fail_closed():
    with pytest.raises(StopVerification, match="out of order"):
        VerificationBudget().begin_call(STAGES[1])
    with pytest.raises(StopVerification, match="matching logical call"):
        with VerificationBudget().attempt():
            pytest.fail("transport should not start")


def test_shared_budget_preserves_thirteen_initial_calls():
    budget = VerificationBudget()
    for index, stage in enumerate(STAGES):
        with budget.logical(stage):
            with budget.attempt() as item:
                item.update(status=503, retryable=True)
            with budget.attempt() as item:
                item.update(status=200, tokens={"totalTokenCount": 12})
        if index in {1, 2, 4, 5, 7, 8, 9}:
            budget.validation(stage, "invalid_evidence")
            with budget.logical(stage):
                with budget.attempt() as item:
                    item.update(status=503, retryable=True)
                with budget.attempt() as item:
                    item.update(status=200, tokens={"totalTokenCount": 12})
    assert len(budget.calls) == 20 and budget.attempts() == 40
    budget.validation(STAGES[-1], "invalid_evidence")
    with pytest.raises(StopVerification, match="shared logical budget exhausted"):
        budget.begin_call(STAGES[-1])


@pytest.mark.parametrize("status", [400, 401, 403])
def test_provider_configuration_failure_stops(status):
    budget = VerificationBudget()
    with pytest.raises(StopVerification, match="non-retryable"):
        with budget.logical(STAGES[0]), budget.attempt() as item:
            item["status"] = status


def test_no_repair_for_valid_semantic_judgment():
    budget = VerificationBudget()
    with budget.logical(STAGES[0]):
        pass
    with pytest.raises(StopVerification, match="lacks a recorded"):
        budget.begin_call(STAGES[0])


def test_target_is_pinned_to_disposable_database():
    url = "postgresql+psycopg://phase16@127.0.0.1:55439/aiwse_phase16_test"
    verify_database(url, ("aiwse_phase16_test", "phase16", 55439))
    with pytest.raises(StopVerification):
        verify_database(url.replace("55439", "5432"), ("aiwse_phase16_test", "phase16", 5432))
    with pytest.raises(StopVerification):
        verify_database(url, ("ai_internship", "phase16", 55439))


@pytest.mark.asyncio
async def test_scripted_transport_and_publication_accounting():
    from collections import deque

    import httpx
    from phase5_integrated_runner import OfflineExecutor

    budget = VerificationBudget()
    executor = OfflineExecutor(None, {}, budget)
    script = deque([
        httpx.Response(503), httpx.Response(200, json={"usageMetadata": {"totalTokenCount": 17}}),
    ])

    async def script_next():
        return script.popleft()

    await executor.scripted_call(STAGES[0], script_next)
    budget.publication(STAGES[0], "candidate_only")
    assert not script
    assert budget.calls[0]["attempts"][1]["tokens"] == {"totalTokenCount": 17}
    assert budget.outcomes == [{"stage": STAGES[0], "publication": "candidate_only", "id": None}]


@pytest.mark.parametrize("suffix", ["/../workspaces", "//example.invalid", "/%2e%2e", "/task?foo=bar"])
def test_executor_refuses_to_route_outside_bound_workspace(suffix):
    from phase5_integrated_runner import OfflineExecutor

    executor = OfflineExecutor(None, {"A": ("/synthetic-A", {})}, VerificationBudget())
    with pytest.raises(StopVerification, match="unapproved"):
        executor.request("A", "POST", suffix)


def test_closed_phase5b_evidence_remains_frozen():
    from hashlib import sha256
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    manifest = json.loads((root / "phase5a_corpus_freeze_manifest.json").read_text(encoding="utf-8"))
    hashes = manifest["files"] | {
        "phase5b_live_pilot_result.json": "354663fd04d3090c2fa154e7ef960f019e410ba0cd42305a8796f2fe67b4d8cc",
        "phase5b_live_reverification_result.json": "1401ca2611119997915701dbc7a291a7f85d3cd517877796d0ec03f448fe21fe",
        "phase5b_live_fact_contract_result.json": "2101a5d821d49534f891ee152e77e9b29c797d1000f806c8b8f4e38c32efe9aa",
        "phase5b_live_band_placement_result.json": "b167a14d50ea4e02f3f05726aca319f73716881b36db490df793a832a089957d",
    }
    assert len(hashes) == 10
    for name, expected in hashes.items():
        assert sha256((root / name).read_bytes()).hexdigest() == expected, name


def test_light_verification_can_be_accounted_as_local_stage():
    budget = VerificationBudget()
    for stage in STAGES[:STAGES.index("B1.review")]:
        with budget.logical(stage):
            pass
    budget.local_verification("B1.review", "APPROVED")
    with budget.logical("B2.evaluate"):
        pass
    assert "B1.review" not in {call["stage"] for call in budget.calls}
    assert budget.outcomes[-1]["publication"] == "APPROVED"


@pytest.mark.asyncio
async def test_production_gemini_transport_is_guarded_through_retry(monkeypatch):
    import json

    import httpx
    from app.services.ai.ai_service import GeminiAIService, generate_structured_json
    from phase5_integrated_runner import production_dispatch

    budget = VerificationBudget()

    async def respond(request):
        if budget.attempts() == 1:
            return httpx.Response(503, request=request)
        return httpx.Response(200, request=request, json={
            "candidates": [{"content": {"parts": [{"text": '{"event": null}'}]}}],
            "usageMetadata": {"totalTokenCount": 18},
        })

    provider = GeminiAIService("offline-placeholder", "gemini-3.5-flash-lite")
    payload = {"schema": {"title": "OptionalEvent", "type": "object"}, "context": {}}
    with production_dispatch(budget, monkeypatch, respond) as operation:
        with operation("A1.generate"):
            assert await generate_structured_json(provider, payload, "Internship workflow v2.") == {"event": None}
        with pytest.raises(StopVerification, match="unbound"):
            await generate_structured_json(provider, payload, "Internship workflow v2.")
    assert len(budget.calls) == 1 and budget.attempts() == 2
    assert budget.calls[0]["attempts"][1]["tokens"] == {"totalTokenCount": 18}


def test_local_review_leaves_at_most_19_calls_and_38_attempts():
    budget = VerificationBudget()
    repairs = {"A1.review", "A2.evaluate", "A3.review", "A4.evaluate",
               "B2.evaluate", "B3.competencies", "B4.synthesis"}

    def call(stage):
        with budget.logical(stage):
            with budget.attempt() as item:
                item.update(status=503, retryable=True)
            with budget.attempt() as item:
                item.update(status=200)

    for stage in STAGES:
        if stage == "B1.review":
            budget.local_verification(stage, "APPROVED")
            continue
        call(stage)
        if stage in repairs:
            budget.validation(stage, "offline_fixture_invalid")
            call(stage)
    assert len(budget.calls) == 19
    assert budget.attempts() == 38
    budget.validation("B3.satisfaction", "offline_fixture_invalid")
    with pytest.raises(StopVerification, match="shared logical budget"):
        budget.begin_call("B3.satisfaction")


@pytest.mark.asyncio
async def test_unbound_background_http_never_reaches_script(monkeypatch):
    import asyncio

    import httpx
    from phase5_integrated_runner import production_dispatch

    async def respond(request):
        pytest.fail("unbound transport reached response script")

    budget = VerificationBudget()
    with production_dispatch(budget, monkeypatch, respond):
        async with httpx.AsyncClient() as client:
            with pytest.raises(StopVerification, match="unscoped"):
                await asyncio.create_task(client.post(
                    "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent",
                ))
    assert budget.attempts() == 0


def test_transport_mode_is_fail_closed_without_a_verified_target(monkeypatch):
    from sqlalchemy import create_engine
    from phase5_integrated_runner import production_dispatch

    with pytest.raises(StopVerification, match="transport mode"):
        with production_dispatch(VerificationBudget(), monkeypatch):
            pytest.fail("no transport should be enabled")
    unsafe = create_engine("postgresql+psycopg://phase16@localhost:5432/ai_internship")
    try:
        with pytest.raises(StopVerification, match="non-disposable"):
            with production_dispatch(VerificationBudget(), monkeypatch, live_target=unsafe):
                pytest.fail("unsafe database was accepted")
    finally:
        unsafe.dispose()


def test_interrupted_transport_cannot_restart_with_an_empty_budget(tmp_path):
    import json

    journal = tmp_path / "verification.json"
    budget = VerificationBudget(journal=journal)
    with pytest.raises(RuntimeError, match="interrupted"):
        with budget.logical(STAGES[0]), budget.attempt():
            raise RuntimeError("interrupted")
    evidence = json.loads(journal.read_text())
    assert len(evidence["calls"][0]["attempts"]) == 1
    assert "status" not in evidence["calls"][0]["attempts"][0]
    with pytest.raises(StopVerification, match="requires reconciliation"):
        VerificationBudget(journal=journal)

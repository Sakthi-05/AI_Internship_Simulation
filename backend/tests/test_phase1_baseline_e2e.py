"""Five-role authenticated acceptance against disposable PostgreSQL and AI fixtures."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Event

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AssessmentAttempt
from app.services import baseline_generation, baseline_lifecycle, baseline_scoring
from app.services.baseline_handoff import require_internship_eligibility
from test_baseline_generation import Provider
from test_technical_onboarding import (
    account, api, checked, complete_ratings, confirmation, postgres, prepare, validate,
)


BASE = "/api/baseline-v2"


def finalize_profile(client, headers, role):
    draft, _, candidate = prepare(client, headers, role)
    assert validate(client, headers, draft, candidate)["outcome"] == "ACCEPTED"
    projection = complete_ratings(client, headers, draft, candidate)
    return checked(client.post(draft + "/finalize", headers=headers, json=confirmation(projection)))


@pytest.mark.parametrize("role", [
    "frontend_developer", "backend_developer", "full_stack_developer", "data_analyst", "mobile_app_developer",
])
def test_five_role_baseline_workflows(api, postgres, role, monkeypatch):
    client, sessions = api
    headers, student = account(client)
    other, _ = account(client)
    failure = checked(client.post(BASE + "/prepare", headers=headers), 409)
    assert "FINALIZED_PROFILE_REQUIRED" in failure["detail"]["blockers"]
    profile = finalize_profile(client, headers, role)
    internships = "/api/internships-v2"
    checked(client.get(internships + "/eligibility", headers=headers), 409)
    definition = checked(client.get(internships + "/frameworks/" + role, headers=headers))
    assert len(definition["sprints"]) == 4
    assert all(len(sprint["slots"]) == 5 for sprint in definition["sprints"])
    checked(client.get(internships + "/frameworks/unknown", headers=headers), 404)
    with Session(postgres) as db, pytest.raises(HTTPException) as missing:
        require_internship_eligibility(db, student)
    assert missing.value.detail["code"] == "CURRENT_BASELINE_REQUIRED"
    fixture = Provider()

    def available_provider():
        assert not any(db.in_transaction() for db in sessions)
        return fixture

    monkeypatch.setattr(baseline_generation, "get_ai_service", available_provider)
    if role == "frontend_developer":
        with Session(postgres) as db, db.begin():
            db.add(AssessmentAttempt(student_id=student, status="in_progress", started_at=datetime.now(timezone.utc)))
            db.add(AssessmentAttempt(student_id=student, status="in_progress", started_at=datetime.now(timezone.utc)))
        assert len(checked(client.get(BASE + "/status", headers=headers))["legacy_unfinished_ids"]) == 2
        checked(client.post(BASE + "/prepare", headers=headers), 409)
        preserved = checked(client.post(BASE + "/legacy-acknowledgement", headers=headers, json={"acknowledge": True}))
        assert len(preserved["preserved_attempt_ids"]) == 2
    ready = checked(client.post(BASE + "/prepare", headers=headers))
    assert ready["status"] == "ready" and ready["questions"] == [] and ready["deadline_at"] is None
    assert len(fixture.calls) == 2
    path = BASE + "/" + ready["id"]
    assert checked(client.post(BASE + "/prepare", headers=headers))["id"] == ready["id"]
    checked(client.get(path, headers=other), 404)
    checked(client.get(path + "/result", headers=headers), 409)
    if role == "backend_developer":
        with ThreadPoolExecutor(max_workers=2) as pool:
            active, repeated = list(pool.map(lambda _: checked(client.post(path + "/start", headers=headers)), range(2)))
    else:
        active = checked(client.post(path + "/start", headers=headers))
        repeated = checked(client.post(path + "/start", headers=headers))
    assert active["deadline_at"] == repeated["deadline_at"]
    assert len(active["questions"]) == 24
    assert not any("correct_option_id" in question or "explanation" in question for question in active["questions"])
    questions = active["questions"]
    first = path + "/answers/" + questions[0]["id"]
    checked(client.put(first, headers=other, json={"option_id": "A", "expected_saved_at": None}), 404)
    checked(client.put(first, headers=headers, json={"option_id": "Z", "expected_saved_at": None}), 422)
    checked(client.put(path + "/answers/unknown", headers=headers, json={"option_id": "A", "expected_saved_at": None}), 404)
    saved = checked(client.put(first, headers=headers, json={"option_id": "B", "expected_saved_at": None}))
    checked(client.put(first, headers=headers, json={"option_id": "A", "expected_saved_at": None}), 409)
    cleared = checked(client.put(first, headers=headers, json={"option_id": None, "expected_saved_at": saved["saved_at"]}))
    if role == "frontend_developer":
        # Browser closes after autosave. A fresh backend session processes expiry.
        checked(client.put(first, headers=headers, json={"option_id": "A", "expected_saved_at": cleared["saved_at"]}))
        cutoff = datetime.fromisoformat(active["deadline_at"])
        monkeypatch.setattr(baseline_lifecycle, "now", lambda: cutoff)
        with Session(postgres) as db:
            baseline_lifecycle.reconcile_pending(db)
        checked(client.put(first, headers=headers, json={"option_id": "B", "expected_saved_at": cutoff.isoformat()}), 409)
        result = checked(client.get(path + "/result", headers=headers))
        assert result["submission_reason"] == "expired" and result["score"]["raw"]["unanswered"] == 23
        expected = "BEGINNER"
    else:
        if role == "backend_developer":
            budgets = {"FOUNDATIONAL": 7, "APPLICATION": 4, "ANALYTICAL": 1}
            selected = []
            for question in questions:
                if budgets[question["complexity"]]:
                    selected.append(question)
                    budgets[question["complexity"]] -= 1
            expected = "INTERMEDIATE"
        else:
            selected = questions
            expected = "ADVANCED"
        for question in selected:
            checked(client.put(path + "/answers/" + question["id"], headers=headers, json={
                "option_id": "A", "expected_saved_at": cleared["saved_at"] if question == questions[0] else None,
            }))
        assert checked(client.get(path, headers=headers))["answered_count"] == len(selected)
        result = checked(client.post(path + "/submit", headers=headers))
    assert result["score"]["initial_difficulty"] == expected
    assert result["profile_revision_id"] == profile["revision"]["id"]
    assert checked(client.post(path + "/submit", headers=headers))["score"] == result["score"]
    handoff = checked(client.get(BASE + "/handoff", headers=headers))
    assert handoff["phase2_generation_authorized"] is False
    assert handoff["result"] == result
    assert handoff["profile"]["confirmed_stack_id"] == result["confirmed_stack_id"]
    assert handoff["profile"]["snapshot_id"] == result["skill_snapshot_id"]
    with Session(postgres) as db:
        assert require_internship_eligibility(db, student).model_dump(mode="json") == handoff
    checked(client.get(BASE + "/handoff", headers=other), 409)
    eligibility = checked(client.get(internships + "/eligibility", headers=headers))
    assert eligibility["baseline_attempt_id"] == result["attempt_id"]
    assert eligibility["initial_difficulty"] == expected
    checked(client.get(internships + "/eligibility", headers=other), 409)
    checked(client.get(internships + "/eligibility"), 401)
    assert any(item["id"] == ready["id"] for item in checked(client.get(BASE + "/history", headers=headers)))
    assert not checked(client.get("/api/students/me/onboarding-status", headers=headers))["baseline_assessment_required"]


@pytest.mark.parametrize("mode,code", [
    ("timeout", "provider_timeout"), ("authentication", "provider_authentication_failed"),
])
def test_failed_generation_retry_and_frozen_submission_recovery(api, postgres, monkeypatch, mode, code):
    client, _ = api
    headers, student = account(client)
    finalize_profile(client, headers, "backend_developer")
    monkeypatch.setattr(baseline_generation, "get_ai_service", lambda: Provider(mode))
    failed = checked(client.post(BASE + "/prepare", headers=headers))
    assert failed["status"] == "generation_failed" and failed["failure_code"] == code
    path = BASE + "/" + failed["id"]
    checked(client.post(path + "/start", headers=headers), 409)
    monkeypatch.setattr(baseline_generation, "get_ai_service", Provider)
    assert checked(client.post(path + "/retry", headers=headers))["status"] == "ready"
    checked(client.post(path + "/start", headers=headers))
    original = baseline_scoring.finalize_attempt
    with monkeypatch.context() as patch:
        def interrupted(*args):
            raise RuntimeError("fixture interruption")

        patch.setattr(baseline_scoring, "finalize_attempt", interrupted)
        with Session(postgres) as db, pytest.raises(RuntimeError):
            baseline_lifecycle.reconcile(db, student, failed["id"], submit=True)
    assert baseline_scoring.finalize_attempt is original
    with Session(postgres) as db:
        assert db.scalar(select(AssessmentAttempt.status).where(AssessmentAttempt.id == failed["id"])) == "submitted"
    assert checked(client.get(path + "/result", headers=headers))["score"]["raw"]["unanswered"] == 24


def test_competing_preparation_and_stale_provider_publication(api, postgres, monkeypatch):
    client, _ = api
    headers, student = account(client)
    finalize_profile(client, headers, "data_analyst")
    entered, release = Event(), Event()

    class SlowProvider(Provider):
        async def generate_json(self, prompt, instructions):
            if not entered.is_set():
                entered.set()
                assert await asyncio.to_thread(release.wait, 10)
            return await super().generate_json(prompt, instructions)

    provider = SlowProvider()
    monkeypatch.setattr(baseline_generation, "get_ai_service", lambda: provider)
    with ThreadPoolExecutor() as pool:
        first = pool.submit(client.post, BASE + "/prepare", headers=headers)
        try:
            assert entered.wait(10)
            overlapping = checked(client.post(BASE + "/prepare", headers=headers))
            assert overlapping["status"] == "generating"
            cancelled = checked(client.post(f"{BASE}/{overlapping['id']}/cancel", headers=headers))
            assert cancelled["status"] == "cancelled"
        finally:
            release.set()
        assert checked(first.result(timeout=10))["status"] == "cancelled"
    with Session(postgres) as db:
        attempts = db.scalars(select(AssessmentAttempt).where(AssessmentAttempt.student_id == student)).all()
        assert len(attempts) == 1 and attempts[0].assessment_snapshot is None
    assert len(provider.calls) == 2


def test_concurrent_autosave_preserves_one_selection(api, monkeypatch):
    client, _ = api
    headers, _ = account(client)
    finalize_profile(client, headers, "mobile_app_developer")
    monkeypatch.setattr(baseline_generation, "get_ai_service", Provider)
    attempt = checked(client.post(BASE + "/prepare", headers=headers))
    path = BASE + "/" + attempt["id"]
    started = checked(client.post(path + "/start", headers=headers))
    answer_path = path + "/answers/" + started["questions"][0]["id"]
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(lambda option: client.put(answer_path, headers=headers, json={
            "option_id": option, "expected_saved_at": None,
        }), ["A", "B"]))
    assert sorted(response.status_code for response in responses) == [200, 409]
    accepted = next(response.json() for response in responses if response.status_code == 200)
    assert checked(client.get(path, headers=headers))["saved_answers"] == [accepted]

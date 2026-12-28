"""Five-role authenticated acceptance against disposable PostgreSQL and AI fixtures."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Event
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import AssessmentAttempt
from app.services import baseline_generation, baseline_lifecycle, baseline_scoring
from app.services.baseline_handoff import require_internship_eligibility
from app.schemas.stack_first_onboarding import GoalReview
from app.services.technical_domain_catalog import get_role
from app.services.technology_catalogue import templates_for_role
from test_baseline_generation import Provider
from test_p004_custom_onboarding import CUSTOM_SCOPES, finalize_custom_profile
from test_technical_onboarding import PROFILE, account, api, checked, postgres


BASE = "/api/baseline-v2"


def test_browser_countdown_against_disposable_backend(api, monkeypatch):
    import json
    import os
    from pathlib import Path
    import socket
    import subprocess
    from threading import Thread

    import uvicorn
    from app.main import app

    if not os.getenv("M1_BASE_URL"):
        pytest.skip("Set M1_BASE_URL to the running frontend to exercise the real browser countdown")
    client, _ = api
    headers, student = account(client)
    email = checked(client.get("/api/auth/me", headers=headers))["email"]
    finalize_profile(client, headers, "backend_developer")
    monkeypatch.setattr(baseline_generation, "get_ai_service", Provider)
    ready = checked(client.post(BASE + "/prepare", headers=headers))
    path = f'{BASE}/{ready["id"]}'
    active = checked(client.post(path + "/start", headers=headers))
    checked(client.put(f'{path}/answers/{active["questions"][0]["id"]}', headers=headers,
                       json={"option_id": "A", "expected_saved_at": None}))
    deadline = datetime.fromisoformat(active["deadline_at"])
    # Move the test server's clock near the persisted deadline, keeping its production duration.
    offset = deadline - datetime.now(timezone.utc) - timedelta(seconds=15)
    monkeypatch.setattr(baseline_lifecycle, "now", lambda: datetime.now(timezone.utc) + offset)
    frontend = Path(__file__).resolve().parents[2] / "frontend"
    launcher = frontend / "node_modules" / "@playwright" / "test" / "cli.js"
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, lifespan="off", log_level="error"))
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            subprocess.run(
                ["node", str(launcher), "test", "--config=playwright.module1.config.js",
                 "baseline-examination.spec.js", "-g", "disposable backend countdown", "--timeout=45000"],
                cwd=frontend, env=os.environ | {
                    "BASELINE_LIVE_TEST_URL": f"http://127.0.0.1:{port}",
                    "BASELINE_LIVE_TEST_EMAIL": email,
                    "BASELINE_LIVE_TEST_AUTH": json.dumps({
                        "token": headers["Authorization"].split()[1], "studentId": student, "role": "student",
                    }),
                }, check=True, timeout=60,
            )
        finally:
            server.should_exit = True
            thread.join(timeout=10)
    result = checked(client.get(path + "/result", headers=headers))
    assert result["submission_reason"] == "expired"
    assert result["score"]["raw"]["unanswered"] == 23
    assert checked(client.get("/api/students/me/technical-profile-v2/configuration", headers=headers))[
        "pending_baseline_result_id"
    ] is None


@pytest.mark.parametrize("answered", [0, 1, 24])
def test_natural_expiry_scores_only_saved_answers(api, monkeypatch, answered):
    client, _ = api
    headers, _ = account(client)
    finalize_profile(client, headers, "backend_developer")
    monkeypatch.setattr(baseline_generation, "get_ai_service", Provider)
    ready = checked(client.post(BASE + "/prepare", headers=headers))
    path = f'{BASE}/{ready["id"]}'
    active = checked(client.post(path + "/start", headers=headers))
    for question in active["questions"][:answered]:
        checked(client.put(f'{path}/answers/{question["id"]}', headers=headers,
                           json={"option_id": "A", "expected_saved_at": None}))
    cutoff = datetime.fromisoformat(active["deadline_at"])
    monkeypatch.setattr(baseline_lifecycle, "now", lambda: cutoff)
    status = checked(client.get(BASE + "/status", headers=headers))
    assert status["attempt"]["status"] == "finalized" and status["attempt"]["questions"] == []
    checked(client.put(f'{path}/answers/{active["questions"][0]["id"]}', headers=headers,
                       json={"option_id": "B", "expected_saved_at": None}), 409)
    result = checked(client.get(path + "/result", headers=headers))
    assert result["submission_reason"] == "expired"
    assert result["score"]["raw"]["unanswered"] == 24 - answered
    review = result["score"]["review"]
    assert result["score"]["weighted_earned"] == sum(
        question["weight"] for question in review if question["selected_option_id"] == question["correct_option_id"]
    )
    assert checked(client.post(path + "/submit", headers=headers)) == result


def test_preexisting_calibrated_attempt_starts_and_keeps_its_methodology(api, monkeypatch):
    from app.services.baseline_allocation import allocate_calibrated
    from app.services.simulation_capabilities import PERSONALIZED_ASSESSMENT, PERSONALIZED_SCORING

    client, _ = api
    headers, _ = account(client)
    finalize_profile(client, headers, "backend_developer")
    monkeypatch.setattr(baseline_generation, "get_ai_service", Provider)
    with monkeypatch.context() as historical:
        historical.setattr(baseline_lifecycle, "allocate_personalized", allocate_calibrated)
        historical.setattr(baseline_lifecycle, "WEIGHTED_ASSESSMENT", PERSONALIZED_ASSESSMENT)
        historical.setattr(baseline_lifecycle, "WEIGHTED_SCORING", PERSONALIZED_SCORING)
        ready = checked(client.post(BASE + "/prepare", headers=headers))

    path = BASE + "/" + ready["id"]
    started = checked(client.post(path + "/start", headers=headers))
    assert started["assessment_version"] == "baseline-v2.2"
    assert "calibration" in started["instructions"]
    for question in started["questions"][:12]:
        checked(client.put(path + "/answers/" + question["id"], headers=headers,
                           json={"option_id": "A", "expected_saved_at": None}))
    result = checked(client.post(path + "/submit", headers=headers))
    assert result["scoring_version"] == "2.0.0"
    assert result["score"]["initial_difficulty"] == "ADVANCED"
    assert result["score"]["raw"]["unanswered"] == 12
    assert checked(client.get(path + "/result", headers=headers)) == result
    assert checked(client.get("/api/internships-v2/eligibility", headers=headers))["initial_difficulty"] == "ADVANCED"


def finalize_profile(client, headers, role, template_id=None):
    from app.services import stack_first_onboarding

    async def approve(goal):
        return GoalReview(status="approved", feedback="Synthetic fixture goal approved")

    with patch.object(stack_first_onboarding, "career_review", approve):
        checked(client.post(PROFILE + "/career-goal/validate", headers=headers))
    config = PROFILE + "/configuration"
    selected_domain = checked(client.put(config + "/domain", headers=headers, json={"domain_id": get_role(role).domain_id}))
    stack = checked(client.post(config + "/stack", headers=headers, json={
        "template_id": template_id or templates_for_role(role)[0].id, "expected_version": selected_domain["expected_version"],
    }))
    binding = {key: stack[key] for key in ("candidate_id", "validation_id", "expected_version")}
    checked(client.post(config + "/stack/confirm", headers=headers, json=binding))
    rated = checked(client.put(config + "/ratings", headers=headers, json=binding | {
        "ratings": [{"skill_id": skill["id"], "rating": 1} for skill in stack["skills"]],
    }))
    return checked(client.post(config + "/finalize", headers=headers, json=binding | {
        "expected_version": rated["expected_version"],
    }))


@pytest.mark.parametrize("role", [
    "frontend_developer", "backend_developer", "full_stack_developer", "data_analyst", "mobile_app_developer",
])
@pytest.mark.parametrize("stack_mode", ["predefined", "custom"])
def test_five_role_baseline_workflows(api, postgres, role, monkeypatch, stack_mode):
    client, sessions = api
    headers, student = account(client)
    other, _ = account(client)
    failure = checked(client.post(BASE + "/prepare", headers=headers), 409)
    assert "FINALIZED_PROFILE_REQUIRED" in failure["detail"]["blockers"]
    if stack_mode == "custom":
        _, domain, template = next(case for case in CUSTOM_SCOPES if case[0] == role)
        profile, labels, ratings = finalize_custom_profile(client, headers, monkeypatch, role, domain, template)
    else:
        profile = finalize_profile(client, headers, role)
        labels = None
        ratings = {item["id"]: item["self_rating"] for item in profile["skills"]}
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
    context = fixture.calls[0]["context"]
    assert context["role_id"] == role
    if labels is not None:
        assert {item["technology_id"]: item["technology_label"] for item in context["technology_assignments"]} == labels
    assert {slot["skill"]["skill_id"]: slot["self_rating"] for slot in context["slots"]
            if slot["self_rating"] is not None} == ratings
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
            advanced = [question for question in questions if question["complexity"] == "ANALYTICAL"]
            selected = [question for question in questions if question["complexity"] != "ANALYTICAL"]
            selected += advanced[:(3 * len(advanced) - 1) // 5]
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
    configuration = "/api/students/me/technical-profile-v2/configuration"
    assert checked(client.get(configuration, headers=headers))["pending_baseline_result_id"] == ready["id"]
    checked(client.post(path + "/result/continue", headers=other), 404)
    for _ in range(2):
        assert client.post(path + "/result/continue", headers=headers).status_code == 204
    assert checked(client.get(configuration, headers=headers))["pending_baseline_result_id"] is None
    assert checked(client.get(path + "/result", headers=headers)) == result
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

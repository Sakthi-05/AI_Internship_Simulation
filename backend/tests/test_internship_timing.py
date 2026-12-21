"""Isolated clock, lifecycle, and administrator regression cases."""

from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_access_token
from app.models import InternshipAdminAction, User
from app.services import baseline_generation, internship_blueprint, internship_evaluator, internship_task_generation, internship_timing
from app.services.baseline_lifecycle import now
from test_baseline_generation import Provider
from test_internship_blueprints import BlueprintProvider
from test_internship_submissions import AdaptiveProvider, EvaluationProvider, bootstrap, zip_payload
from test_technical_onboarding import account, api, checked, postgres


@pytest.mark.parametrize("role", ["frontend_developer", "backend_developer", "full_stack_developer",
                                  "data_analyst", "mobile_app_developer"])
def test_lifecycle_clock(api, postgres, monkeypatch, role):
    client, sessions = api
    headers, _ = account(client)
    other, administrator = account(client)
    monkeypatch.setattr(baseline_generation, "get_ai_service", Provider)
    monkeypatch.setattr(internship_blueprint, "get_ai_service", lambda: BlueprintProvider(sessions))
    monkeypatch.setattr(internship_task_generation, "get_ai_service", lambda: AdaptiveProvider(sessions))
    workspace, _, _ = bootstrap(client, headers, role)
    path = workspace + "/timing"
    initial = checked(client.get(path, headers=headers))
    assert initial["sprints"][0]["elapsed_seconds"] is not None
    assert initial["sprints"][1]["elapsed_seconds"] is None
    checked(client.get(path, headers=other), 404)
    admin_path = "/api/admin/internships-v2"
    checked(client.get(admin_path, headers=other), 403)
    at = now()
    monkeypatch.setattr(internship_timing, "now", lambda: at)
    paused = checked(client.post(path, headers=headers, json={"action": "pause"}))
    assert paused["status"] == "paused"
    assert checked(client.get(workspace, headers=headers))["status"] == "paused"
    assert checked(client.get("/api/internships-v2/current", headers=headers))["status"] == "paused"
    assert not checked(client.get(workspace + "/workplace/chat", headers=headers))["can_send"]
    at += timedelta(days=3)
    assert checked(client.get(path, headers=headers))["elapsed_seconds"] == paused["elapsed_seconds"]
    assert checked(client.post(path, headers=headers, json={"action": "resume"}))["status"] == "active"
    assert checked(client.get(workspace, headers=headers))["status"] == "active"
    at += timedelta(days=8)
    assert checked(client.get(path, headers=headers))["sprints"][0]["overdue"]
    request = {"action": "extension", "reason": "Complete the task evidence and review.",
               "request_id": str(uuid4())}
    extended = checked(client.post(path, headers=headers, json=request))["sprints"][0]
    assert not extended["overdue"] and 0 < extended["remaining_seconds"] <= 7 * 86400
    assert len(checked(client.post(path, headers=headers, json=request))["sprints"][0]["extensions"]) == 1
    at += timedelta(days=8)
    second = checked(client.post(path, headers=headers, json=request | {"request_id": str(uuid4())}))
    assert len(second["sprints"][0]["extensions"]) == 2
    with Session(postgres) as db, db.begin():
        db.scalar(select(User).where(User.student_id == administrator)).role = "administrator"
    admin = {"Authorization": "Bearer " + create_access_token(student_id=administrator, role="administrator")}
    listing = checked(client.get(admin_path + "?status=active", headers=admin))
    assert any(item["id"] == workspace.rsplit("/", 1)[-1] for item in listing["items"])
    route = admin_path + "/" + workspace.rsplit("/", 1)[-1] + "/actions"
    checked(client.post(route, headers=headers, json={"action": "suspend", "reason": "Controlled case"}), 403)
    checked(client.post(route, headers=admin, json={"action": "suspend", "reason": "Controlled case"}))
    checked(client.get(path, headers=headers), 403)
    checked(client.post(route, headers=admin, json={"action": "restore", "reason": "Controlled resolution"}))
    assert checked(client.get(path, headers=headers))["status"] == "active"
    outcome = checked(client.post(path, headers=headers, json={"action": "discontinue", "reason": "Changing scope"}))
    assert outcome["status"] == "discontinued"
    assert checked(client.get(workspace, headers=headers))["status"] == "discontinued"
    assert checked(client.get("/api/internships-v2/current", headers=headers)) is None
    at += timedelta(days=2)
    assert checked(client.get(path, headers=headers))["elapsed_seconds"] == outcome["elapsed_seconds"]
    checked(client.get("/api/internships-v2/eligibility", headers=headers))
    with Session(postgres) as db:
        assert len(list(db.scalars(select(InternshipAdminAction).where(
            InternshipAdminAction.target == workspace.rsplit("/", 1)[-1])))) == 2


def test_exclusion_union_clips_intervals():
    start = now()
    later = lambda seconds: start + timedelta(seconds=seconds)
    assert internship_timing.actionable_seconds(start, later(100), [
        (later(-20), later(10)), (later(5), later(20)), (later(60), later(120)),
    ]) == 40


def test_pause_preserves_inflight_evaluation(api, postgres, monkeypatch):
    client, sessions = api
    headers, _ = account(client)
    monkeypatch.setattr(baseline_generation, "get_ai_service", Provider)
    monkeypatch.setattr(internship_blueprint, "get_ai_service", lambda: BlueprintProvider(sessions))
    monkeypatch.setattr(internship_task_generation, "get_ai_service", lambda: AdaptiveProvider(sessions))
    provider = EvaluationProvider(sessions)
    monkeypatch.setattr(internship_evaluator, "get_ai_service", lambda: provider)
    path, task, _ = bootstrap(client, headers, "frontend_developer")
    timing = path + "/timing"
    submission = checked(client.post(task + "/submissions/zip",
                                    headers=headers | {"Content-Type": "application/zip"},
                                    params={"request_id": str(uuid4())},
                                    content=zip_payload("README.md", "Setup reproduced with troubleshooting.")))

    def pause():
        assert checked(client.post(timing, headers=headers, json={"action": "pause"}))["status"] == "paused"

    provider.on_request = pause
    evaluated = checked(client.post(task + "/submissions/" + submission["id"] + "/evaluate", headers=headers))
    assert evaluated["failure_code"] == "publication_deferred"
    assert checked(client.post(timing, headers=headers, json={"action": "resume"}))["status"] == "active"
    state = checked(client.get(task + "/submissions", headers=headers))
    assert state["submissions"][0]["outcome"] == "APPROVED"
    assert len(provider.calls) == 1

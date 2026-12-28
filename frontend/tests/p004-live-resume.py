"""Resume only outstanding live checks on the original disposable P0-04 database."""

import json
import os
import time
from contextlib import closing
from pathlib import Path

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import engine
from app.main import app
from app.models import StudentProfile, User
from app.services.ai.ai_service import generation_provider_failure
from p004_live_check import CASES
from test_technical_onboarding import (
    CONFIG, PROFILE, account, bound_token, checked, confirm_and_rate, select_domain,
)

assert os.environ.get("P004_LIVE_RESUME") == "1"
target = make_url(settings.DATABASE_URL)
assert (target.host, target.port, target.username, target.database) == (
    "127.0.0.1", 55461, "phase16", "aiwse_phase16_test",
)
assert settings.GEMINI_API_KEY and settings.GEMINI_MODEL == "gemini-3.5-flash-lite"
previous = [json.loads(line) for line in Path("p004_live_requests.jsonl").read_text().splitlines()]
assert [row["request"] for row in previous if row.get("dispatch")] == list(range(1, 11))
output = Path("p004_live_resume_requests.jsonl")
output.touch(exist_ok=False)


class StopLive(BaseException):
    pass


total = 10
active = False
unavailable = 0
role = ""
stage = ""
deadline = time.monotonic() + 2650
send = httpx.AsyncClient.send


def record(**data):
    with output.open("a", encoding="utf-8") as stream:
        stream.write(json.dumps({"role": role, "stage": stage, **data}) + "\n")


async def guarded_send(client, request, **kwargs):
    global total, active, unavailable
    assert request.method == "POST" and str(request.url) == (
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent"
    )
    if active or total >= 40 or time.monotonic() >= deadline or unavailable >= 2:
        raise StopLive("Concurrency, budget, deadline or consecutive provider failure limit reached.")
    total += 1
    record(request=total, dispatch=True)
    active = True
    started = time.monotonic()
    row = {"request": total}
    try:
        response = await send(client, request, **kwargs)
        row["http_status"] = response.status_code
        unavailable = unavailable + 1 if response.status_code in {408, 429, 500, 502, 503, 504} else 0
        try:
            body = response.json()
            row["provider_status"] = body.get("error", {}).get("status")
            row["tokens"] = {key: value for key, value in body.get("usageMetadata", {}).items() if type(value) is int}
        except (ValueError, AttributeError):
            row["invalid_envelope"] = True
        if response.status_code in {400, 401, 403, 404, 429}:
            try:
                response.raise_for_status()
            except httpx.HTTPStatusError as error:
                category = generation_provider_failure(error)
                row["category"] = category
                if category != "provider_rate_limited":
                    raise StopLive(category) from None
        return response
    except httpx.RequestError as error:
        unavailable += 1
        row["transport_error"] = type(error).__name__
        raise
    finally:
        active = False
        record(**row, seconds=round(time.monotonic() - started, 3))


def review(client, target_path, headers, **kwargs):
    before = total
    response = client.post(target_path, headers=headers, **kwargs)
    payload = response.json()
    detail = payload.get("detail")
    record(http=response.status_code, result=payload.get("status"), requests=total - before,
           feedback=payload.get("feedback"), reason=payload.get("reason"), field=payload.get("field"),
           suggestions=payload.get("suggested_corrections"), suggested_stack=payload.get("suggested_stack"),
           problem_technologies=payload.get("problematic_technologies"),
           failure=detail.get("code") if isinstance(detail, dict) else None)
    if unavailable >= 2:
        raise StopLive("Provider remained unavailable after bounded requests.")
    return payload


def run(client):
    global role, stage
    with Session(engine) as db:
        users = db.execute(select(User.email, StudentProfile.career_goal, StudentProfile.career_goal_review).join(
            StudentProfile, StudentProfile.student_id == User.student_id
        )).all()
    credentials = {goal: (email, review) for email, goal, review in users}
    assert len(users) == 4 and all(email.startswith("phase16-") and email.endswith("@example.invalid")
                                   for email, _, _ in users)
    for known_role, _, goal, _, _ in CASES[:3]:
        assert credentials[goal][1]["status"] == "approved", known_role
    httpx.AsyncClient.send = guarded_send
    try:
        for role, domain, goal, valid, invalid in CASES:
            if role == "backend_developer":
                continue
            stage = "checkpoint"
            saved = credentials.get(goal)
            if saved:
                login = checked(client.post("/api/auth/login", json={"email": saved[0], "password": "Disposable-test-password"}))
                headers = {"Authorization": "Bearer " + login["access_token"]}
            else:
                headers, _ = account(client)
                checked(client.put("/api/students/me", headers=headers, json={"career_goal": goal, "domain": "Education"}))
            if not saved or not saved[1]:
                stage = "goal"
                if review(client, PROFILE + "/career-goal/validate", headers).get("status") != "approved":
                    continue
            before = total
            assert checked(client.post(PROFILE + "/career-goal/validate", headers=headers))["status"] == "approved"
            assert total == before
            record(approved_goal_reused=True)
            draft = checked(client.get(CONFIG, headers=headers))["draft"]
            if not draft:
                draft = select_domain(client, headers, domain)
            if role in {"data_analyst", "mobile_app_developer"}:
                stage = "incompatible"
                blocked = review(client, CONFIG + "/stack", headers, json={
                    "expected_version": draft["expected_version"], "description": invalid,
                })
                assert blocked["status"] in {"rejected", "requires_revision"}
                assert not checked(client.get(PROFILE, headers=headers))["finalized"]
            stage = "original_frontend" if role == "frontend_developer" else "custom"
            record(submitted=valid, domain=domain)
            result = review(client, CONFIG + "/stack", headers, json={
                "expected_version": draft["expected_version"], "description": valid,
            })
            if role == "frontend_developer" and result.get("status") == "requires_revision":
                assert not checked(client.get(PROFILE, headers=headers))["finalized"]
                stage = "clarified_frontend"
                # Preserve the selected technologies and make each purpose explicit.
                clarified = "HTML, CSS, TypeScript, Vue.js; use Vue components with TypeScript for accessible browser interfaces, HTML for page structure and CSS for responsive styling."
                record(submitted=clarified, domain=domain)
                result = review(client, CONFIG + "/stack", headers, json={
                    "expected_version": draft["expected_version"], "description": clarified,
                })
            if result.get("status") != "accepted" or result.get("role_id") != role:
                record(finalized=False)
                continue
            stage = "finalize"
            rated = confirm_and_rate(client, headers, result)
            final = checked(client.post(CONFIG + "/finalize", headers=headers, json=bound_token(rated)))
            assert set(rated["ratings"]) == {skill["id"] for skill in final["skills"]}
            assert checked(client.get(PROFILE, headers=headers))["finalized"] == final
            assert checked(client.get(CONFIG, headers=headers))["next_action"] == "prepare_baseline"
            record(finalized=True, baseline_eligible=True, technologies=result["technologies"], skills=final["skills"])
    finally:
        httpx.AsyncClient.send = send


with closing(TestClient(app)) as local:
    try:
        run(local)
    except StopLive as error:
        record(stop=str(error))
        print(str(error))

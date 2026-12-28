"""Opt-in live workflow verification on an isolated, disposable database."""

import json
import os
import time
from pathlib import Path
from uuid import uuid4

import httpx
import pytest

from app.core.config import settings
from test_technical_onboarding import (
    CONFIG, PROFILE, ROOT, account, api, bound_token, checked, confirm_and_rate,
    postgres, select_popular,
)


@pytest.mark.skipif(os.getenv("P003_LIVE_APPROVED") != "1", reason="Explicit live verification only")
def test_p003_live(api, monkeypatch):
    assert settings.GEMINI_MODEL == "gemini-3.5-flash-lite" and settings.GEMINI_API_KEY
    output = Path(os.environ["P003_LIVE_OUTPUT"])
    assert output.is_dir()
    client, _ = api
    rows = []
    stage = "setup"
    limits = {"career": 3, "baseline": 8, "blueprint": 8, "first_task": 6, "evaluation": 6}
    deadline = time.monotonic() + 2400
    active = False
    send = httpx.AsyncClient.send

    def record(item):
        with (output / "journal.jsonl").open("a", encoding="utf-8") as log:
            log.write(json.dumps(item, ensure_ascii=True) + "\n")

    async def guarded(instance, request, **kwargs):
        nonlocal active
        assert request.method == "POST" and str(request.url) == (
            "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent"
        )
        if (active or len(rows) >= 38 or stage not in limits or time.monotonic() >= deadline
                or rows.count(stage) >= limits[stage]):
            pytest.fail("P0-03 provider budget or scope exhausted")
        rows.append(stage)
        number = len(rows) + 2
        record({"request": number, "stage": stage, "dispatch": True})
        active = True
        start = time.monotonic()
        entry = {"request": number, "stage": stage}
        try:
            response = await send(instance, request, **kwargs)
            entry["http_status"] = response.status_code
            try:
                data = response.json()
                entry["provider_status"] = data.get("error", {}).get("status")
                entry["tokens"] = {k: v for k, v in data.get("usageMetadata", {}).items() if type(v) is int}
            except (ValueError, AttributeError):
                entry["invalid_envelope"] = True
            return response
        except httpx.RequestError as exc:
            entry["failure"] = type(exc).__name__
            raise
        finally:
            active = False
            entry["seconds"] = round(time.monotonic() - start, 3)
            record(entry)

    monkeypatch.setattr(httpx.AsyncClient, "send", guarded)
    headers, _ = account(client)
    checked(client.put(ROOT, headers=headers, json={
        "career_goal": "I want to become a frontend developer and build accessible web interfaces for community libraries.",
        "domain": "Education",
    }))
    stage = "career"
    goal_response = client.post(PROFILE + "/career-goal/validate", headers=headers)
    goal = goal_response.json()
    record({"stage": stage, "http_status": goal_response.status_code, "result": goal.get("status"),
            "failure_code": goal.get("detail", {}).get("code") if isinstance(goal.get("detail"), dict) else None})
    assert goal_response.status_code == 200 and goal["status"] == "approved"
    count = len(rows)
    assert checked(client.post(PROFILE + "/career-goal/validate", headers=headers)) == goal
    assert len(rows) == count
    record({"stage": stage, "persisted_and_reused": True})

    stage = "setup"
    candidate = select_popular(client, headers, "frontend_developer")
    rated = confirm_and_rate(client, headers, candidate)
    checked(client.post(CONFIG + "/finalize", headers=headers, json=bound_token(rated)))
    stage = "baseline"
    base = "/api/baseline-v2"
    attempt = checked(client.post(base + "/prepare", headers=headers))
    record({"stage": stage, "result": attempt["status"], "failure_code": attempt.get("failure_code")})
    assert attempt["status"] == "ready" and not attempt["questions"]
    count = len(rows)
    assert checked(client.post(base + "/prepare", headers=headers))["id"] == attempt["id"]
    assert len(rows) == count
    path = base + "/" + attempt["id"]
    questions = checked(client.post(path + "/start", headers=headers))["questions"]
    assert len({question["id"] for question in questions}) == len(questions) == 24
    assert all(len(question["options"]) == 4 and "correct_option_id" not in question for question in questions)
    # A deliberately unanswered synthetic assessment is scored by the actual API.
    checked(client.post(path + "/submit", headers=headers))
    record({"stage": stage, "mcqs": 24, "persisted_and_reused": True, "answer_keys_exposed": False})

    stage = "blueprint"
    base = "/api/internships-v2"
    blueprint = checked(client.post(base + "/blueprints/prepare", headers=headers))
    record({"stage": stage, "result": blueprint["status"], "failure_code": blueprint.get("failure_code")})
    assert blueprint["status"] == "verified"
    stage = "first_task"
    workspace = checked(client.post(base + "/blueprints/" + blueprint["id"] + "/confirm", headers=headers))
    path = base + "/workspaces/" + workspace["id"] + "/task"
    assignment = checked(client.get(path, headers=headers))
    record({"stage": stage, "result": assignment["status"], "failure_code": assignment.get("failure_code")})
    assert assignment["status"] == "available"
    (output / "task.json").write_text(json.dumps(assignment["task"], indent=2), encoding="utf-8")
    print("Synthetic task ready for ZIP preparation", flush=True)
    archive = output / "submission.zip"
    while time.monotonic() < deadline and not archive.is_file():
        time.sleep(1)
    assert archive.is_file(), "Synthetic ZIP was not provided"
    path += "/" + assignment["task_id"]
    checked(client.post(path + "/start", headers=headers))
    stage = "evaluation"
    path += "/submissions"
    item = checked(client.post(path + "/zip", headers=headers | {"Content-Type": "application/zip"},
                               params={"request_id": str(uuid4())}, content=archive.read_bytes()))
    evaluate = path + "/" + item["id"] + "/evaluate"
    evaluated = checked(client.post(evaluate, headers=headers))
    record({"stage": stage, "result": evaluated["status"], "outcome": evaluated.get("outcome"),
            "failure_code": evaluated.get("failure_code")})
    assert evaluated["status"] == "completed" and evaluated["evaluation"]
    count = len(rows)
    repeat = checked(client.post(evaluate, headers=headers))
    assert repeat["id"] == evaluated["id"] and repeat["evaluation"] == evaluated["evaluation"]
    assert len(rows) == count
    record({"stage": stage, "persisted_and_reused": True})

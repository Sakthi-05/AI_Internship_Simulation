"""Opt-in live P0-05 baseline verification on an isolated disposable database.

Only the configured Gemini model and a single baseline preparation operation are
allowed per role. Set P005_LIVE_ROLE to select one of the five tracks (default
frontend_developer). Career-goal approval uses the existing deterministic test
helper so the only live provider traffic is baseline generation and independent
verification.
"""

from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
import json
import os
from pathlib import Path
import time

import httpx
import pytest
from sqlalchemy.orm import Session

from app.core.config import settings
from app.schemas.baseline_snapshot import DIFFICULTY_MARKS, PrivateBaselineSnapshot
from app.services.ai.ai_service import generation_provider_failure
from app.services.technical_domain_catalog import get_role
from test_phase1_baseline_e2e import finalize_profile
from test_technical_onboarding import PROFILE, ROOT, account, api, checked, postgres


BASE = "/api/baseline-v2"
INTERNSHIPS = "/api/internships-v2"
MODEL = "gemini-3.5-flash-lite"
MAX_REQUESTS = 14
MAX_CONSECUTIVE_TRANSIENT = 3


class ProviderStop(RuntimeError):
    pass


@pytest.mark.skipif(os.getenv("P005_LIVE_APPROVED") != "1", reason="Explicit live verification only")
def test_p005_live_baseline(api, postgres, monkeypatch):
    assert settings.GEMINI_MODEL == MODEL and settings.GEMINI_API_KEY
    role = os.getenv("P005_LIVE_ROLE", "frontend_developer")
    domain = get_role(role).domain_id
    output = Path(os.environ["P005_LIVE_OUTPUT"])
    assert output.is_dir()
    client, _ = api
    journal = output / "journal.jsonl"
    evidence = output / "evidence.json"
    requests = []
    active = False
    consecutive_transient = 0
    stage = "setup"
    deadline = time.monotonic() + 300
    expected_url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.GEMINI_MODEL}:generateContent"
    generation_contexts = []
    stop_notes = []

    def record(item):
        with journal.open("a", encoding="utf-8") as log:
            log.write(json.dumps(item, ensure_ascii=True) + "\n")

    def fail_provider(message):
        stop_notes.append(message)
        record({"stage": stage, "stop": message})
        raise ProviderStop(message)

    async def guard(instance, request, **kwargs):
        nonlocal active, consecutive_transient
        if request.method != "POST" or str(request.url) != expected_url:
            fail_provider("Blocked provider request outside the single configured Gemini model and endpoint")
        if active or stage != "baseline" or len(requests) >= MAX_REQUESTS or time.monotonic() >= deadline:
            fail_provider("Provider request outside authorized P0-05 live scope or budget")
        payload = {}
        try:
            body = json.loads(request.content.decode("utf-8"))
            text = body["contents"][0]["parts"][0]["text"]
            payload = json.loads(text)
        except (KeyError, IndexError, TypeError, ValueError):
            payload = {}
        kind = "verification" if "questions" in payload else "generation"
        context = payload.get("context") if isinstance(payload.get("context"), dict) else {}
        if kind == "generation":
            generation_contexts.append(context)
        number = len(requests) + 1
        detail = {
            "request": number, "stage": stage, "kind": kind, "model": settings.GEMINI_MODEL,
            "dispatch": True,
        }
        detail.update({
            "role_id": context.get("role_id"), "domain_id": context.get("domain_id"),
            "assessment_version": context.get("assessment_version"),
            "slot_count": len(context.get("slots") or []),
            "technology_ids": [item.get("technology_id") for item in context.get("technology_assignments") or []
                               if isinstance(item, dict)],
            "question_count": len(payload.get("questions") or []) if kind == "verification" else None,
        })
        record(detail)
        requests.append(detail)
        active = True
        started = time.monotonic()
        entry = {"request": number, "kind": kind}
        try:
            response = await send(instance, request, **kwargs)
            entry["http_status"] = response.status_code
            try:
                data = response.json()
                entry["provider_status"] = data.get("error", {}).get("status")
                entry["tokens"] = {k: v for k, v in data.get("usageMetadata", {}).items() if type(v) is int}
                entry["finish_reason"] = (data.get("candidates") or [{}])[0].get("finishReason")
            except (ValueError, AttributeError, IndexError, TypeError):
                entry["invalid_envelope"] = True
            if response.status_code in {401, 403, 404}:
                entry["seconds"] = round(time.monotonic() - started, 3)
                record(entry)
                fail_provider(f"Provider credentials or model unavailable (HTTP {response.status_code})")
            if response.status_code in {408, 429, 500, 502, 503, 504}:
                consecutive_transient += 1
                if response.status_code == 429:
                    try:
                        response.raise_for_status()
                    except httpx.HTTPStatusError as exc:
                        if generation_provider_failure(exc) == "provider_quota_exhausted":
                            entry["seconds"] = round(time.monotonic() - started, 3)
                            record(entry)
                            fail_provider("Provider quota exhausted (HTTP 429)")
                if consecutive_transient >= MAX_CONSECUTIVE_TRANSIENT:
                    entry["seconds"] = round(time.monotonic() - started, 3)
                    record(entry)
                    fail_provider(f"Provider unavailable (HTTP {response.status_code}) for "
                                  f"{MAX_CONSECUTIVE_TRANSIENT} consecutive attempts")
            else:
                consecutive_transient = 0
            return response
        except httpx.RequestError as exc:
            consecutive_transient += 1
            entry["failure"] = type(exc).__name__
            entry["seconds"] = round(time.monotonic() - started, 3)
            record(entry)
            if consecutive_transient >= MAX_CONSECUTIVE_TRANSIENT:
                fail_provider(f"Provider transport failure ({type(exc).__name__}) repeated")
            raise
        finally:
            active = False
            if "seconds" not in entry:
                entry["seconds"] = round(time.monotonic() - started, 3)
                record(entry)

    send = httpx.AsyncClient.send
    monkeypatch.setattr(httpx.AsyncClient, "send", guard)

    resume_email = os.getenv("P005_LIVE_RESUME_EMAIL")
    try:
        if resume_email:
            login = checked(client.post("/api/auth/login", json={
                "email": resume_email, "password": "Disposable-test-password",
            }))
            headers = {"Authorization": f"Bearer {login['access_token']}"}
            student_id = login["student_id"]
            email = resume_email
            profile = checked(client.get(PROFILE, headers=headers))["finalized"]
            skills = {item["id"]: item["name"] for item in profile["skills"]}
            revision_id = profile["revision"]["id"]
            checked(client.get(INTERNSHIPS + "/eligibility", headers=headers), 409)
            stage = "resume"
            current = checked(client.get(BASE + "/status", headers=headers))
            assert current["attempt"] and current["attempt"]["status"] == "ready"
            ready = current["attempt"]
            assert ready["questions"] == [] and ready["deadline_at"] is None
            assert ready["assessment_version"] == "baseline-v2.3"
            assert ready["profile_revision_id"] == revision_id
        else:
            headers, student_id = account(client)
            email = checked(client.get("/api/auth/me", headers=headers))["email"]
            profile = finalize_profile(client, headers, role)
            skills = {item["id"]: item["name"] for item in profile["skills"]}
            revision_id = profile["revision"]["id"]
            checked(client.get(INTERNSHIPS + "/eligibility", headers=headers), 409)

            stage = "baseline"
            prepared = client.post(BASE + "/prepare", headers=headers)
            if prepared.status_code != 200:
                fail_provider(f"Baseline preparation returned HTTP {prepared.status_code}")
            ready = prepared.json()
            if ready["status"] != "ready":
                failure_detail = ready.get("failure_code") or (stop_notes[0] if stop_notes else "unknown")
                fail_provider(f"Baseline preparation ended as {ready['status']} ({failure_detail})")
            assert ready["questions"] == [] and ready["deadline_at"] is None
            assert ready["assessment_version"] == "baseline-v2.3"
            assert ready["profile_revision_id"] == revision_id
            assert len(requests) >= 2 and requests[0]["kind"] == "generation"
            assert any(item["kind"] == "verification" for item in requests)
            count = len(requests)
            assert checked(client.post(BASE + "/prepare", headers=headers))["id"] == ready["id"]
            assert len(requests) == count

        with Session(postgres) as db:
            from app.models import AssessmentAttempt, ConfirmedTechnologyStack

            attempt_row = db.get(AssessmentAttempt, ready["id"])
            assert attempt_row is not None and attempt_row.status == "ready"
            snapshot = PrivateBaselineSnapshot.model_validate(attempt_row.assessment_snapshot)
            plan = attempt_row.generation_metadata["plan"]
            confirmed = db.get(ConfirmedTechnologyStack, attempt_row.skill_snapshot.confirmed_stack_id)
            stack_choices = confirmed.candidate.normalized_choices if confirmed else []

        questions = list(snapshot.questions)
        assert len(questions) == 24
        assert len({item.question_id for item in questions}) == 24
        assert len({item.prompt.strip().casefold() for item in questions}) == 24
        assert [item.display_order for item in questions] == list(range(1, 25))
        expected_marks = {complexity.value: mark for complexity, mark in DIFFICULTY_MARKS.items()}
        for item in questions:
            option_ids = [option.id for option in item.options]
            option_texts = [option.text.strip().casefold() for option in item.options]
            assert option_ids == ["A", "B", "C", "D"]
            assert len(set(option_texts)) == 4 and all(option_texts)
            assert item.correct_option_id in option_ids
            assert item.primary_skill_id in skills
            assert item.explanation.strip() and len(item.prompt.strip()) >= 20
            assert item.target_level in {1, 3, 5}
            assert item.weight == expected_marks[item.complexity.value]
            assert item.verification_metadata.get("verdict") == "APPROVED"
        assert {item.primary_skill_id for item in questions} == set(skills)
        assert len(plan["slots"]) == 24
        for slot, item in zip(plan["slots"], questions, strict=True):
            assert str(slot["slot_id"]) == item.question_id == item.allocation_slot_id
            assert slot["order"] == item.display_order
            assert slot["skill"]["skill_id"] == item.primary_skill_id
            assert slot["complexity"] == item.complexity.value
            assert slot["target_level"] == item.target_level
            assert slot["self_rating"] == 1
        assert sum(item.weight for item in questions) == plan["weighted_maximum"]
        if resume_email:
            existing = [json.loads(line) for line in journal.read_text(encoding="utf-8").splitlines()]
            dispatches = [item for item in existing if item.get("dispatch")]
            generation_dispatches = [item for item in dispatches if item.get("kind") == "generation"]
            assert generation_dispatches and any(item.get("kind") == "verification" for item in dispatches)
            detail = generation_dispatches[-1]
            assert detail["role_id"] == role and detail["domain_id"] == domain
            assert detail["assessment_version"] == "baseline-v2.3" and detail["slot_count"] == 24
            assert set(detail["technology_ids"]) == {item["technology_id"] for item in stack_choices}
        else:
            context = generation_contexts[0]
            assert context["role_id"] == role and context["domain_id"] == domain
            assert context["assessment_version"] == "baseline-v2.3"
            assert len(context["technology_assignments"]) == len(stack_choices)
            assert {item["technology_id"] for item in context["technology_assignments"]} == {
                item["technology_id"] for item in stack_choices
            }
            assert {slot["skill"]["skill_id"] for slot in context["slots"] if slot.get("self_rating") is not None} == set(skills)

        started = checked(client.post(f"{BASE}/{ready['id']}/start", headers=headers))
        assert started["status"] == "started" and len(started["questions"]) == 24
        deadline_at = started["deadline_at"]
        assert (Decimal(str((datetime.fromisoformat(deadline_at)
                            - datetime.fromisoformat(started["started_at"])).total_seconds()))
                == Decimal(1800))
        assert all(len(item["options"]) == 4 and "correct_option_id" not in item and "explanation" not in item
                   for item in started["questions"])

        other, _ = account(client)
        path = BASE + "/" + ready["id"]
        assert checked(client.get(path, headers=headers))["deadline_at"] == deadline_at
        checked(client.get(path, headers=other), 404)
        checked(client.put(path + "/answers/" + questions[0].question_id, headers=other,
                           json={"option_id": "A", "expected_saved_at": None}), 404)
        checked(client.post(path + "/submit", headers=other), 404)
        checked(client.get(path + "/result", headers=other), 404)
        checked(client.get(path + "/result", headers=headers), 409)
        checked(client.put(path + "/answers/" + questions[23].question_id, headers=headers,
                           json={"option_id": "A", "expected_saved_at": None, "correct": True}), 422)

        def wrong_option(item):
            return next(option.id for option in item.options if option.id != item.correct_option_id)

        saved_at = {}
        selections = {}
        for index, item in enumerate(questions[:18]):
            option = item.correct_option_id if index < 10 else wrong_option(item)
            response = checked(client.put(path + "/answers/" + item.question_id, headers=headers,
                                          json={"option_id": option, "expected_saved_at": None}))
            assert response["question_id"] == item.question_id and response["selected_option_id"] == option
            saved_at[item.question_id] = response["saved_at"]
            selections[item.question_id] = option
        changed = questions[10]
        response = checked(client.put(path + "/answers/" + changed.question_id, headers=headers,
                                      json={"option_id": changed.correct_option_id,
                                            "expected_saved_at": saved_at[changed.question_id]}))
        selections[changed.question_id] = changed.correct_option_id
        saved_at[changed.question_id] = response["saved_at"]

        refreshed = checked(client.get(path, headers=headers))
        assert refreshed["deadline_at"] == deadline_at and refreshed["answered_count"] == 18
        assert refreshed["unanswered_count"] == 6
        assert {row["question_id"]: row["selected_option_id"] for row in refreshed["saved_answers"]} == selections
        assert not any("correct_option_id" in item or "explanation" in item for item in refreshed["questions"])
        status = checked(client.get(BASE + "/status", headers=headers))
        assert status["attempt"]["id"] == ready["id"] and status["attempt"]["deadline_at"] == deadline_at
        assert not any("correct_option_id" in item or "explanation" in item for item in status["attempt"]["questions"])

        relogin = checked(client.post("/api/auth/login", json={"email": email, "password": "Disposable-test-password"}))
        relogin_headers = {"Authorization": f"Bearer {relogin['access_token']}"}
        assert checked(client.get(path, headers=relogin_headers))["answered_count"] == 18
        assert {row["question_id"]: row["selected_option_id"]
                for row in checked(client.get(path, headers=relogin_headers))["saved_answers"]} == selections

        result = checked(client.post(path + "/submit", headers=headers))
        review = {row["question_id"]: row for row in result["score"]["review"]}
        assert len(review) == 24
        for item in questions:
            selected = selections.get(item.question_id)
            row = review[item.question_id]
            assert row["selected_option_id"] == selected
            assert row["correct_option_id"] == item.correct_option_id
            assert row["correct"] is (selected == item.correct_option_id)
        expected_correct = sum(selections.get(item.question_id) == item.correct_option_id for item in questions)
        expected_unanswered = sum(item.question_id not in selections for item in questions)
        expected_incorrect = 24 - expected_correct - expected_unanswered
        expected_earned = sum(item.weight for item in questions
                              if selections.get(item.question_id) == item.correct_option_id)
        expected_maximum = sum(item.weight for item in questions)
        expected_percentage = (Decimal(100 * expected_earned) / Decimal(expected_maximum)).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP)

        def independent_classification(questions, selections):
            def breakdown(complexities):
                rows = [item for item in questions if item.complexity.value in complexities]
                return len(rows), sum(selections.get(item.question_id) == item.correct_option_id for item in rows)
            advanced_total, advanced_correct = breakdown({"ANALYTICAL"})
            intermediate_total, intermediate_correct = breakdown({"APPLICATION"})
            higher_total = intermediate_total + advanced_total
            if (5 * expected_earned >= 4 * expected_maximum and advanced_total >= 3
                    and 5 * advanced_correct >= 3 * advanced_total):
                return "ADVANCED"
            if (2 * expected_earned >= expected_maximum and higher_total >= 3
                    and 2 * (intermediate_correct + advanced_correct) >= higher_total):
                return "INTERMEDIATE"
            return "BEGINNER"

        expected_difficulty = independent_classification(questions, selections)
        assert result["score"]["raw"]["total"] == 24
        assert result["score"]["raw"]["correct"] == expected_correct == 11
        assert result["score"]["raw"]["incorrect"] == expected_incorrect == 7
        assert result["score"]["raw"]["unanswered"] == expected_unanswered == 6
        assert result["score"]["weighted_earned"] == expected_earned
        assert result["score"]["weighted_maximum"] == expected_maximum
        assert Decimal(str(result["score"]["weighted_percentage"])) == expected_percentage
        assert result["score"]["initial_difficulty"] == expected_difficulty
        assert result["submission_reason"] == "early"
        assert result["profile_revision_id"] == revision_id
        observations = result["score"]["skill_observations"]
        assert sum(item["assigned"] for item in observations) == 24
        assert sum(item["weighted_maximum"] for item in observations) == expected_maximum
        assert sum(item["weighted_earned"] for item in observations) == expected_earned
        assert {item["skill_id"] for item in observations} == set(skills)

        assert checked(client.post(path + "/submit", headers=headers)) == result
        assert checked(client.get(path + "/result", headers=headers)) == result
        assert checked(client.get(path + "/result", headers=relogin_headers)) == result
        assert checked(client.post(path + "/result/continue", headers=other), 404)
        assert client.post(path + "/result/continue", headers=headers).status_code == 204
        assert client.post(path + "/result/continue", headers=headers).status_code == 204
        handoff = checked(client.get(BASE + "/handoff", headers=headers))
        assert handoff["result"] == result
        assert handoff["profile"]["revision"]["id"] == revision_id
        eligibility = checked(client.get(INTERNSHIPS + "/eligibility", headers=headers))
        assert eligibility["baseline_attempt_id"] == ready["id"]
        assert eligibility["initial_difficulty"] == expected_difficulty
        framework = checked(client.get(INTERNSHIPS + "/frameworks/" + role, headers=headers))
        assert len(framework["sprints"]) == 4 and all(len(sprint["slots"]) == 5 for sprint in framework["sprints"])
        history = checked(client.get(BASE + "/history", headers=headers))
        item = next(row for row in history if row["id"] == ready["id"])
        assert item["status"] == "finalized" and item["initial_difficulty"] == expected_difficulty
        assert Decimal(str(item["weighted_percentage"])) == expected_percentage
        final_view = checked(client.get(path, headers=headers))
        assert final_view["status"] == "finalized" and final_view["questions"] == []
        configuration = checked(client.get("/api/students/me/technical-profile-v2/configuration", headers=headers))
        assert configuration["pending_baseline_result_id"] is None

        evidence.write_text(json.dumps({
            "model": settings.GEMINI_MODEL,
            "role_id": role,
            "domain_id": domain,
            "assessment_version": "baseline-v2.3",
            "student_email": email,
            "student_id": student_id,
            "profile_revision_id": revision_id,
            "confirmed_technologies": [
                {"technology_id": item.get("technology_id"), "technology_label": item.get("technology_label")}
                for item in stack_choices
            ],
            "skills": [{"skill_id": key, "name": value} for key, value in skills.items()],
            "requests": requests,
            "resumed_existing_attempt": bool(resume_email),
            "journal_entries": [json.loads(line) for line in journal.read_text(encoding="utf-8").splitlines()],
            "allocation": plan,
            "snapshot_questions": [item.model_dump(mode="json") for item in questions],
            "attempt_id": ready["id"],
            "started_at": started["started_at"],
            "deadline_at": deadline_at,
            "saved_selection_count": len(selections),
            "expected": {
                "raw": {"correct": expected_correct, "incorrect": expected_incorrect, "unanswered": expected_unanswered},
                "weighted_earned": expected_earned,
                "weighted_maximum": expected_maximum,
                "weighted_percentage": str(expected_percentage),
                "initial_difficulty": expected_difficulty,
            },
            "result": result,
            "eligibility": eligibility,
            "handoff_authorized": handoff["phase2_generation_authorized"],
            "confidentiality": {
                "answer_keys_in_active_attempt": False,
                "answer_keys_in_start_response": False,
                "result_refused_before_submission": True,
                "cross_student_attempt_status": 404,
            },
        }, indent=2), encoding="utf-8")
        entries = [json.loads(line) for line in journal.read_text(encoding="utf-8").splitlines()]
        http_entries = [entry for entry in entries if "http_status" in entry]
        print(json.dumps({
            "status": "live_passed", "provider_http_requests": len(http_entries),
            "resumed_existing_attempt": bool(resume_email),
            "tokens": sum((entry.get("tokens") or {}).get("totalTokenCount", 0)
                          for entry in http_entries if entry.get("http_status") == 200),
            "expected": {
                "correct": expected_correct, "incorrect": expected_incorrect,
                "unanswered": expected_unanswered, "earned": expected_earned,
                "maximum": expected_maximum, "percentage": str(expected_percentage),
                "difficulty": expected_difficulty,
            },
            "attempt_id": ready["id"],
        }), flush=True)
    except ProviderStop as exc:
        record({"stage": stage, "failed": str(exc), "requests": len(requests)})
        evidence.write_text(json.dumps({
            "model": settings.GEMINI_MODEL,
            "stage": stage,
            "stop_reason": str(exc),
            "requests": requests,
            "journal_entries": [json.loads(line) for line in journal.read_text(encoding="utf-8").splitlines()],
        }, indent=2), encoding="utf-8")
        pytest.fail(f"LIVE P0-05 STOPPED: {exc} (see {journal})")

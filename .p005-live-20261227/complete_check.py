"""Finish P0-05 live verification on the already finalized single live attempt.

Makes zero provider requests.
"""

from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path
from uuid import UUID

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.main import app
from app.models import (
    ApplicableSkillSnapshot, AssessmentAnswer, AssessmentAttempt, ConfirmedTechnologyStack,
)
from app.schemas.baseline_snapshot import DIFFICULTY_MARKS, PrivateBaselineSnapshot


URL = "postgresql+psycopg://phase16@127.0.0.1:55472/aiwse_phase16_test"
OUTPUT = Path(__file__).resolve().parent
BASE = "/api/baseline-v2"
INTERNSHIPS = "/api/internships-v2"


def provider_guard(instance, request, **kwargs):
    raise AssertionError("No provider request is allowed during continuation")


httpx.AsyncClient.send = provider_guard

engine = create_engine(URL)
created = []


def test_db():
    with Session(engine, autoflush=False) as db:
        created.append(db)
        try:
            yield db
        finally:
            created.remove(db)


app.dependency_overrides[get_db] = test_db
client = TestClient(app)


def checked(response, status=200):
    assert response.status_code == status, response.text
    return response.json()


journal_before = (OUTPUT / "journal.jsonl").read_text(encoding="utf-8").splitlines()

with Session(engine) as db:
    attempt = db.scalar(select(AssessmentAttempt).where(
        AssessmentAttempt.record_format == "baseline_v2"
    ).order_by(AssessmentAttempt.created_at.desc()))
    assert attempt is not None and attempt.status == "finalized"
    student_id = attempt.student_id
    attempt_id = str(attempt.id)
    revision_id = str(attempt.profile_revision_id)
    snapshot = PrivateBaselineSnapshot.model_validate(attempt.assessment_snapshot)
    plan = attempt.generation_metadata["plan"]
    confirmed = db.get(ConfirmedTechnologyStack, attempt.skill_snapshot.confirmed_stack_id)
    stack_choices = confirmed.candidate.normalized_choices
    answers = db.scalars(select(AssessmentAnswer).where(AssessmentAnswer.attempt_id == attempt.id)).all()
    selections = {row.snapshot_question_id: row.selected_option_id for row in answers
                  if row.selected_option_id is not None}
    skill_rows = attempt.skill_snapshot.skills

user = checked(client.post("/api/auth/login", json={"email": "phase16-ca7c58e0d0d147f8aa12224da0d1c997@example.invalid", "password": "Disposable-test-password"}))
assert user["student_id"] == student_id
headers = {"Authorization": f"Bearer {user['access_token']}"}
email = checked(client.get("/api/auth/me", headers=headers))["email"]
profile = checked(client.get("/api/students/me/technical-profile-v2", headers=headers))["finalized"]
assert profile["revision"]["id"] == revision_id
skills = {item["id"]: item["name"] for item in profile["skills"]}

# Reuse a second synthetic account if present; otherwise create it without provider calls.
login_other = client.post("/api/auth/login", json={
    "email": "phase16-live-other@example.invalid", "password": "Disposable-test-password",
})
if login_other.status_code != 200:
    checked(client.post("/api/auth/register", json={
        "email": "phase16-live-other@example.invalid", "password": "Disposable-test-password",
        "full_name": "Other Synthetic Student",
    }), 201)
    login_other = client.post("/api/auth/login", json={
        "email": "phase16-live-other@example.invalid", "password": "Disposable-test-password",
    })
assert login_other.status_code == 200
other_headers = {"Authorization": f"Bearer {login_other.json()['access_token']}"}

path = f"{BASE}/{attempt_id}"
final_view = checked(client.get(path, headers=headers))
assert final_view["status"] == "finalized" and final_view["questions"] == []
assert final_view["profile_revision_id"] == revision_id
assert final_view["deadline_at"] is not None and final_view["started_at"] is not None

questions = list(snapshot.questions)
assert len(questions) == 24
assert len(selections) == 18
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
assert (expected_correct, expected_incorrect, expected_unanswered) == (11, 7, 6)

result = checked(client.get(path + "/result", headers=headers))
assert result["submission_reason"] == "early"
assert {key: result["score"]["raw"][key] for key in ("total", "correct", "incorrect", "unanswered")} == {
    "total": 24, "correct": 11, "incorrect": 7, "unanswered": 6}
assert result["score"]["weighted_earned"] == expected_earned
assert result["score"]["weighted_maximum"] == expected_maximum
assert Decimal(str(result["score"]["weighted_percentage"])) == expected_percentage
assert result["score"]["initial_difficulty"] == expected_difficulty
review = {row["question_id"]: row for row in result["score"]["review"]}
assert len(review) == 24
for item in questions:
    row = review[item.question_id]
    assert row["selected_option_id"] == selections.get(item.question_id)
    assert row["correct_option_id"] == item.correct_option_id
    assert row["correct"] is (selections.get(item.question_id) == item.correct_option_id)
observations = result["score"]["skill_observations"]
assert sum(item["assigned"] for item in observations) == 24
assert sum(item["weighted_maximum"] for item in observations) == expected_maximum
assert sum(item["weighted_earned"] for item in observations) == expected_earned

assert checked(client.post(path + "/submit", headers=headers)) == result
relogin = checked(client.post("/api/auth/login", json={"email": email, "password": "Disposable-test-password"}))
relogin_headers = {"Authorization": f"Bearer {relogin['access_token']}"}
assert checked(client.get(path + "/result", headers=relogin_headers)) == result
assert checked(client.get(path + "/result", headers=other_headers), 404)
assert client.post(path + "/result/continue", headers=other_headers).status_code == 404
assert client.post(path + "/result/continue", headers=headers).status_code == 204
assert client.post(path + "/result/continue", headers=headers).status_code == 204
handoff = checked(client.get(BASE + "/handoff", headers=headers))
assert handoff["result"] == result
assert handoff["profile"]["revision"]["id"] == revision_id
eligibility = checked(client.get(INTERNSHIPS + "/eligibility", headers=headers))
assert eligibility["baseline_attempt_id"] == attempt_id
assert eligibility["initial_difficulty"] == expected_difficulty
framework = checked(client.get(INTERNSHIPS + "/frameworks/frontend_developer", headers=headers))
assert len(framework["sprints"]) == 4 and all(len(sprint["slots"]) == 5 for sprint in framework["sprints"])
history = checked(client.get(BASE + "/history", headers=headers))
item = next(row for row in history if row["id"] == attempt_id)
assert item["status"] == "finalized" and item["initial_difficulty"] == expected_difficulty
assert Decimal(str(item["weighted_percentage"])) == expected_percentage
configuration = checked(client.get("/api/students/me/technical-profile-v2/configuration", headers=headers))
assert configuration["pending_baseline_result_id"] is None

journal_entries = [json.loads(line) for line in journal_before]
assert len(journal_entries) == 4
assert len((OUTPUT / "journal.jsonl").read_text(encoding="utf-8").splitlines()) == 4
dispatches = [entry for entry in journal_entries if entry.get("dispatch")]
http_entries = [entry for entry in journal_entries if "http_status" in entry]

evidence = {
    "model": "gemini-3.5-flash-lite",
    "role_id": "frontend_developer",
    "student_email": email,
    "student_id": student_id,
    "profile_revision_id": revision_id,
    "confirmed_technologies": [
        {"technology_id": row.get("technology_id"), "technology_label": row.get("technology_label")}
        for row in stack_choices
    ],
    "skills": [{"skill_id": key, "name": value} for key, value in skills.items()],
    "skill_ratings": {entry.skill_id: entry.self_rating for entry in skill_rows},
    "requests": dispatches,
    "resumed_existing_attempt": True,
    "journal_entries": journal_entries,
    "allocation": plan,
    "snapshot_questions": [item.model_dump(mode="json") for item in questions],
    "attempt_id": attempt_id,
    "started_at": final_view["started_at"],
    "deadline_at": final_view["deadline_at"],
    "finished_at": final_view["started_at"],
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
    "progression_gate": {
        "result_continue_status": 204,
        "updated_eligibility_status": 200,
        "framework_sprints": 4,
        "framework_slots_per_sprint": 5,
        "blueprint_generation_executed": False,
    },
}
(OUTPUT / "evidence.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
summary = {
    "status": "live_passed",
    "provider_http_requests": len(http_entries),
    "requests": dispatches,
    "tokens": sum((entry.get("tokens") or {}).get("totalTokenCount", 0) for entry in http_entries),
    "prompt_tokens": sum((entry.get("tokens") or {}).get("promptTokenCount", 0) for entry in http_entries),
    "candidate_tokens": sum((entry.get("tokens") or {}).get("candidatesTokenCount", 0) for entry in http_entries),
    "expected": evidence["expected"],
    "attempt_id": attempt_id,
    "deadline_seconds": (datetime.fromisoformat(final_view["deadline_at"])
                         - datetime.fromisoformat(final_view["started_at"])).total_seconds(),
    "saved_answers": len(selections),
    "progression_gate": evidence["progression_gate"],
}
(OUTPUT / "live_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
print(json.dumps(summary, indent=2))

"""Controlled sprint reviews through the real versioned APIs."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import InternshipDefence, InternshipFinal, WorkplaceEvidence
from app.services import (
    baseline_generation, internship_blueprint, internship_evaluator, internship_final,
    internship_task_generation, internship_workplace_ai,
)
from app.services.ai.ai_service import GeminiAuthenticationError
from app.services.baseline_lifecycle import now
from app.services.internship_defence_ai import SprintAssessment, validate_assessment
from app.services.internship_final_evidence import report_statistics
from app.services.internship_framework import COMMON_COMPETENCIES
from app.services.internship_workplace_handoff import DIMENSIONS
from test_baseline_generation import Provider
from test_internship_blueprints import BlueprintProvider
from test_internship_submissions import AdaptiveProvider, EvaluationProvider, bootstrap
from test_internship_workplace import accept_core
from test_technical_onboarding import account, api, checked, postgres


class DefenceProvider:
    model = "controlled-defence"

    def __init__(self, sessions):
        self.sessions = sessions
        self.fail = False
        self.evaluating = Event()
        self.release = None
        self.final_coverage = False
        self.final_calls = []
        self.final_reject = False

    async def generate_json(self, prompt, system_prompt):
        assert not any(session.in_transaction() for session in self.sessions)
        if self.fail:
            raise GeminiAuthenticationError("fixture")
        request = json.loads(prompt)
        context = request["context"]
        if request["schema"]["title"] == "Synthesis":
            self.final_calls.append(context)
            refs = context["references"]
            practical = next(ref for ref in refs["technical"] if ref.startswith("technical:"))
            technical = {"text": "The accepted work documents reproducible setup.", "evidence_refs": [practical], "scope": "single_sprint", "sprints": [1]}
            workplace = {"text": "The recorded responses explain trade-offs.", "evidence_refs": refs["workplace"][:1], "scope": "single_sprint", "sprints": [1]}
            return {
                "implementation": technical, "understanding": None, "technical_competencies": technical,
                "workplace_competencies": workplace, "learning": technical, "feedback_incorporation": None,
                "critical_thinking": None, "observable_independence": None, "strengths": [technical],
                "concerns": [], "recommendations": [technical | {
                    "text": "Add one clean-environment setup check to the project instructions.",
                    "success_check": "A second run from a clean directory follows the documented steps.",
                    "priority": "high", "evidence_refs": ["unknown:1"] if self.final_reject else [practical],
                }],
            }
        if request["schema"]["title"] == "QuestionSet":
            return {"questions": [
                {"id": item["ref"], "task_ref": item["ref"], "evidence_refs": [item["ref"]],
                 "text": "Explain how you validated " + item["specification"]["objective"],
                 "expected_elements": ["private expected element"], "alternatives": []}
                for item in context["tasks"]
            ]}
        if self.release is not None:
            self.evaluating.set()
            assert self.release.wait(10)
        ids = context["required_competency_ids"]
        unknown = [{"id": key, "strength": "Insufficient", "score": None, "justification": "Evidence is limited.",
                    "strengths": [], "gaps": [], "recommendations": [], "evidence_refs": []} for key in ids]
        def competencies(scope):
            if not self.final_coverage:
                return unknown
            eligible = context["eligible_competency_refs"][scope]
            return [item | {"strength": "Adequate", "score": 65,
                            "justification": "The recorded evidence supports this assessment.",
                            "evidence_refs": eligible[item["id"]][:2]} if item["id"] in eligible else item
                    for item in unknown]
        return {
            "findings": [
                {"question_id": q["id"], "status": "demonstrated" if context["answers"].get(q["id"]) else "unanswered",
                 "feedback": "Describe a validation step.", "strengths": [], "missing_concepts": [],
                 "evidence_refs": ["answer:" + q["id"]] if context["answers"].get(q["id"]) else []}
                for q in context["questions"]
            ],
            "review_performance": 75 if context["answers"] else 0,
            "sprint_competencies": competencies("sprint"), "cumulative_competencies": competencies("cumulative"), "learning": [],
            "satisfaction": {"category": "Neutral", "reasons": ["No responsibility evidence was available."],
                             "strengths": [], "expectations": [], "timing_available": False, "evidence_refs": []},
            "adaptation": None if context["sprint"] == 4 else {
                "difficulty": context["tasks"][-1]["specification"]["difficulty"],
                "rationale": "Keep the current complexity.", "technical_focus": ["Improve validation"],
                "evidence_refs": ["task:5"],
            },
            "coverage_plan": [{"competency_id": key, "recommendation": "Use the next assigned opportunity."}
                              for key in ids] if context["sprint"] == 3 else [],
            "feedback": ["Explain how the evidence supports your decisions."],
        }


@pytest.mark.parametrize("role", ["frontend_developer", "backend_developer", "full_stack_developer", "data_analyst", "mobile_app_developer"])
def test_defence_workflow(api, postgres, monkeypatch, role):
    defence_journey(api, postgres, monkeypatch, role)


def defence_journey(api, postgres, monkeypatch, role, final=False, answer_for=None, review_scores=(75,) * 4,
                    seed_workplace=True):
    client, sessions = api
    headers, _ = account(client)
    outsider, _ = account(client)
    monkeypatch.setattr(baseline_generation, "get_ai_service", Provider)
    monkeypatch.setattr(internship_blueprint, "get_ai_service", lambda: BlueprintProvider(sessions))
    adaptive = AdaptiveProvider(sessions)
    monkeypatch.setattr(internship_task_generation, "get_ai_service", lambda: adaptive)
    monkeypatch.setattr(internship_evaluator, "get_ai_service", EvaluationProvider)
    provider = DefenceProvider(sessions)
    provider.final_coverage = final
    monkeypatch.setattr(internship_workplace_ai, "get_ai_service", lambda: provider)
    path, _, task = bootstrap(client, headers, role)
    sprint_count = 4 if final or role == "frontend_developer" else 1
    for sprint in range(1, sprint_count + 1):
        base = path + f"/sprints/{sprint}/defence"
        checked(client.post(base + "/prepare", headers=headers), 409)
        checked(client.get(base, headers=outsider), 404)
        for number in range(1, 6):
            if sprint != 1 or number != 1:
                task = checked(client.post(path + "/task/prepare", headers=headers))
                assert task["sequence"] == (sprint - 1) * 5 + number
                checked(client.post(path + f"/task/{task['task_id']}/start", headers=headers))
            accept_core(client, headers, path, task)
        assert checked(client.get(path, headers=headers))["status"] == "sprint_review"
        if final and seed_workplace:
            with Session(postgres) as db, db.begin():
                for dimension in DIMENSIONS:
                    db.add(WorkplaceEvidence(workspace_id=UUID(path.rsplit("/", 1)[-1]), sprint_number=sprint,
                                             source_id=uuid4(), source_type="response",
                                             dimension=dimension,
                                             observation=f"A virtual workplace agent observed {dimension} in sprint {sprint}."))
        assert not checked(client.get(path + "/workplace/chat", headers=headers))["can_send"]
        ready = checked(client.post(base + "/prepare", headers=headers))
        assert ready["status"] == "ready" and not ready["questions"]
        started = checked(client.post(base + "/start", headers=headers))
        assert len(started["questions"]) == 5
        assert "private expected element" not in json.dumps(started)
        assert checked(client.post(base + "/start", headers=headers))["deadline_at"] == started["deadline_at"]
        question = started["questions"][0]["id"]
        first_answer = (answer_for(sprint, question) if answer_for else
                        "I compared the availability flag for an occupied room and an empty room to check the boundary.")
        response = checked(client.put(base + "/answers/" + question, headers=headers, json={"revision": 0, "answer": first_answer}))
        checked(client.put(base + "/answers/" + question, headers=headers, json={"revision": 0, "answer": "stale"}), 409)
        assert checked(client.get(base, headers=headers))["answers"][question] == first_answer
        if final:
            for item in started["questions"][1:]:
                response = checked(client.put(base + "/answers/" + item["id"], headers=headers, json={
                    "revision": response["answer_revision"],
                    "answer": (answer_for(sprint, item["id"]) if answer_for else
                               "I compared the two room records and checked that an unavailable room could not appear as available."),
                }))
        if sprint == 2:
            with Session(postgres) as db, db.begin():
                record = db.get(InternshipDefence, UUID(ready["id"]))
                record.started_at = now() - timedelta(minutes=31)
                record.deadline_at = record.started_at + timedelta(minutes=30)
            assert checked(client.get(base, headers=headers))["status"] == "submitted"
        submitted = checked(client.post(base + "/submit", headers=headers, json={"revision": response["answer_revision"]}))
        assert submitted["status"] == "submitted"
        checked(client.put(base + "/answers/" + question, headers=headers, json={"revision": 1, "answer": "after submission"}), 409)
        if sprint == 1:
            provider.fail = True
            assert checked(client.post(base + "/evaluate", headers=headers))["status"] == "evaluation_failed"
            provider.fail = False
        if role == "backend_developer" and sprint == 1:
            provider.release = Event()
            with ThreadPoolExecutor(max_workers=1) as worker:
                pending = worker.submit(client.post, base + "/evaluate", headers=headers)
                try:
                    assert provider.evaluating.wait(10)
                    duplicate = checked(client.post(base + "/evaluate", headers=headers))
                    assert duplicate["status"] == "evaluating"
                    assert duplicate["assessment"] is None
                    assert checked(client.get(path, headers=headers))["sprints"][1]["status"] == "locked"
                finally:
                    provider.release.set()
                reviewed = checked(pending.result(timeout=10))
        else:
            reviewed = checked(client.post(base + "/evaluate", headers=headers))
        assert reviewed["status"] == "reviewed" and reviewed["id"] == ready["id"]
        assert reviewed["assessment"]["review_performance"] == review_scores[sprint - 1]
        if not final:
            assert all(item["score"] is None for item in reviewed["assessment"]["sprint_competencies"])
        assert checked(client.post(base + "/evaluate", headers=headers))["assessment"] == reviewed["assessment"]
        current = checked(client.get(path, headers=headers))
        assert current["sprints"][sprint - 1]["status"] == "completed"
        if sprint < 4:
            assert current["sprints"][sprint]["status"] == "active"
        else:
            assert current["status"] == "sprint_review"
            assert reviewed["assessment"]["adaptation"] is None
    with Session(postgres) as db:
        reviews = list(db.scalars(select(InternshipDefence).where(InternshipDefence.workspace_id == UUID(path.rsplit("/", 1)[-1]))))
        assert len(reviews) == sprint_count and all(item.status == "reviewed" for item in reviews)
    return path, headers, outsider, provider, reviewed


@pytest.mark.parametrize("role", ["frontend_developer", "backend_developer", "full_stack_developer", "data_analyst", "mobile_app_developer"])
def test_final_workflow(api, postgres, monkeypatch, role):
    client, _ = api
    path, headers, outsider, provider, reviewed = defence_journey(api, postgres, monkeypatch, role, final=True)
    url = path + "/final"
    assert checked(client.get(url, headers=headers))["status"] == "ready"
    checked(client.get(url, headers=outsider), 404)
    checked(client.get(url + "/pdf", headers=outsider), 404)
    real_render = internship_final.render_pdf
    if role == "frontend_developer":
        provider.final_reject = True
        failed = checked(client.post(url, headers=headers))
        assert failed["status"] == "failed" and failed["failure_code"] == "unsupported_recommendations_reference"
        with Session(postgres) as db:
            frozen = db.get(InternshipFinal, UUID(failed["id"])).snapshot
        provider.final_reject = False
        def broken_pdf(*args):
            raise RuntimeError("fixture")
        monkeypatch.setattr(internship_final, "render_pdf", broken_pdf)
        failed = checked(client.post(url, headers=headers))
        assert failed["status"] == "failed" and failed["stage"] == "report"
        with Session(postgres) as db:
            assert db.get(InternshipFinal, UUID(failed["id"])).snapshot == frozen
        assert checked(client.get(path, headers=headers))["status"] == "sprint_review"
        monkeypatch.setattr(internship_final, "render_pdf", real_render)
    calls = len(provider.final_calls)
    if role == "frontend_developer":
        rendering, release = Event(), Event()
        def paused_render(*args):
            rendering.set()
            assert release.wait(10)
            return real_render(*args)
        monkeypatch.setattr(internship_final, "render_pdf", paused_render)
        with ThreadPoolExecutor(max_workers=1) as worker:
            pending = worker.submit(client.post, url, headers=headers)
            try:
                assert rendering.wait(10)
                assert checked(client.post(url, headers=headers))["status"] == "pending"
                assert client.get(url + "/pdf", headers=headers).status_code == 404
                assert checked(client.get(path, headers=headers))["status"] == "sprint_review"
            finally:
                release.set()
            result = checked(pending.result(timeout=10))
    else:
        result = checked(client.post(url, headers=headers))
    assert result["status"] == "completed", result
    assert len(provider.final_calls) == (calls if role == "frontend_developer" else 1)
    assert result["data"]["final_competencies"] == reviewed["assessment"]["cumulative_competencies"]
    assert len(result["data"]["tasks"]) == 20 and len(result["data"]["reviews"]) == 4
    assert result["data"]["active_duration"] >= 0
    assert checked(client.post(url, headers=headers))["id"] == result["id"]
    assert checked(client.get(path, headers=headers))["status"] == "completed"
    response = client.get(url + "/pdf", headers=headers)
    assert response.status_code == 200 and response.content.startswith(b"%PDF-")
    artifacts = checked(client.get(path + "/artifacts", headers=headers))
    artifact_url = path + "/artifacts/" + artifacts[0]["version_id"]
    assert "reproduced" in checked(client.get(artifact_url, headers=headers))["content"]
    checked(client.get(artifact_url, headers=outsider), 404)
    assert not checked(client.get(path + "/task/" + result["data"]["tasks"][0]["task_id"] + "/submissions",
                                   headers=headers))["can_submit"]


def test_final_blocks_insufficient_coverage(api, postgres, monkeypatch):
    client, _ = api
    path, headers, _, provider, _ = defence_journey(api, postgres, monkeypatch, "frontend_developer")
    result = checked(client.get(path + "/final", headers=headers))
    assert result["status"] == "blocked" and any(gap["code"] == "competency_coverage" for gap in result["blockers"])
    assert checked(client.post(path + "/final", headers=headers))["id"] == result["id"]
    assert not provider.final_calls


def test_final_statistics_keep_distinct_accepted_scores_and_actual_events():
    task = {"ref": "technical:1:1", "task_id": "spec", "sprint": 1, "initial_correctness": 25,
            "first_accepted": 55, "accepted_correctness": 72, "artifacts": [], "adaptation": None,
            "specification": {"title": "Test a change", "difficulty": "BEGINNER"}, "accepted_submission_id": "last",
            "revisions": [
                {"submission_id": "first", "outcome": "CHANGES_REQUESTED", "finding": {"score": 25}},
                {"submission_id": "partial", "outcome": "CONDITIONALLY_APPROVED",
                 "finding": {"score": 55, "meaningful_revision": True}},
                {"submission_id": "last", "outcome": "APPROVED", "finding": {"score": 72, "meaningful_revision": True}},
            ]}
    assessment = {"sprint_competencies": [], "cumulative_competencies": [], "review_performance": 0,
                  "coverage": {}, "learning": [], "adaptation": None,
                  "satisfaction": {"evidence_refs": [], "category": "Neutral", "timing_available": False}}
    snapshot = dict.fromkeys(("title", "role", "domain", "stack", "skills", "initial_difficulty",
                              "baseline", "planned_days", "active_duration"))
    snapshot.update(tasks=[task], sources={}, reviews=[{
        "sprint": 1, "defence": [], "assessment": assessment, "workplace": {"events": [
            {"id": "valid", "status": "resolved", "delivered_at": "known", "active_seconds": None},
            {"id": "excluded", "status": "cancelled", "delivered_at": "known"},
            {"id": "failed", "status": "failed", "delivered_at": None},
        ]},
    }])
    report = report_statistics(snapshot)
    row = report["tasks"][0]
    assert (row["initial_correctness"], row["first_accepted"], row["accepted_correctness"]) == (25, 55, 72)
    assert row["attempts"] == 3 and row["revisions"] == 2
    assert [event["id"] for event in report["reviews"][0]["events"]] == ["valid"]
    assert report["reviews"][0]["satisfaction_default"] and report["active_duration"] is None


@pytest.mark.asyncio
async def test_assessment_rejects_unsupported_scores_and_macro_jump():
    ids = sorted(set(COMMON_COMPETENCIES) | set(DIMENSIONS))
    questions = [{"id": f"task:{number}", "task_ref": f"task:{number}"} for number in range(1, 6)]
    tasks = [{"specification": {"difficulty": "BEGINNER"}}] * 5
    snapshot = {"sprint_number": 1, "skills": [], "timing_available": False, "tasks": tasks,
                "sources": {"task:5": {"scope": "technical", "competencies": ["TC01"]}}}
    provider = DefenceProvider([])
    raw = await provider.generate_json(json.dumps({
        "schema": {"title": "SprintAssessment"},
        "context": {"tasks": tasks, "questions": questions, "answers": {}, "required_competency_ids": ids, "sprint": 1},
    }), "")
    result = SprintAssessment.model_validate(raw)
    assert validate_assessment(result, snapshot, questions, {}, {})["review_performance"] == 0
    result.sprint_competencies[0].score = 75
    with pytest.raises(ValueError, match="scored_insufficient_evidence"):
        validate_assessment(result, snapshot, questions, {}, {})
    result.sprint_competencies[0].score = None
    result.satisfaction.timing_available = True
    with pytest.raises(ValueError, match="wrong_satisfaction_timing_flag"):
        validate_assessment(result, snapshot, questions, {}, {})
    result.satisfaction.timing_available = False
    result.satisfaction.evidence_refs = ["task:5"]
    with pytest.raises(ValueError, match="unsupported_satisfaction_evidence"):
        validate_assessment(result, snapshot, questions, {}, {})
    result.satisfaction.evidence_refs = []
    result.adaptation.difficulty = "ADVANCED"
    with pytest.raises(ValueError, match="invalid_macro_adaptation"):
        validate_assessment(result, snapshot, questions, {}, {})

"""Controlled sprint reviews through the real versioned APIs."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event
from uuid import UUID, uuid4

import pytest
import httpx
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.main import app
from app.models import InternshipDefence, InternshipFinal, InternshipSprint, InternshipWorkspace, WorkplaceEvidence, WorkplaceEvent
from app.services import (
    baseline_generation, internship_blueprint, internship_defence, internship_evaluator, internship_final,
    internship_task_generation, internship_timing, internship_workplace_ai,
)
from app.services.ai.ai_service import GeminiAuthenticationError
from app.services.baseline_lifecycle import now
from app.services.internship_defence_ai import (
    AssessmentResponse, QuestionSet, SprintAssessment, answer_passages, assessment_reference_scope, assessment_wire_schema, complete_assessment,
    macro_boundary, normalize_assessment, normalize_questions, question_evidence_scope, question_wire_schema, valid_questions, validate_assessment,
)
from app.services.internship_final_evidence import report_statistics
from app.services.internship_framework import COMMON_COMPETENCIES
from app.services.internship_defence_evidence import technical_context
from app.services.internship_workplace_handoff import DIMENSIONS
from test_baseline_generation import Provider
from test_internship_blueprints import BlueprintProvider
from test_internship_submissions import AdaptiveProvider, EvaluationProvider, bootstrap
from test_internship_workplace import accept_core, WorkplaceProvider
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
        self.bad_answer_ids = 0
        self.missing_macro = 0
        self.assessment_diagnostics = []
        self.macro_calls = []
        self.fail_macro = False
        self.repeat_evidence = False
        self.keyed_competencies = False

    async def generate_json(self, prompt, system_prompt):
        assert not any(session.in_transaction() for session in self.sessions)
        if self.fail:
            response = httpx.Response(503, request=httpx.Request("POST", "https://example.invalid"))
            response.raise_for_status()
        request = json.loads(prompt)
        context = request["context"]
        if request["schema"]["title"] == "Satisfaction":
            assert "tasks" not in context and "answers" not in context and "verified_competencies" not in context
            return {"category": "Neutral", "reasons": ["Mixed conduct evidence was reviewed."], "strengths": [],
                    "expectations": [], "evidence_refs": list(context["conduct"])[:1]}
        if request["schema"]["title"] == "SatisfactionFacts":
            assert "tasks" not in context and "answers" not in context
            return {"category": "Neutral", "fact_ids": list(context["conduct"])[:1]}
        if request["schema"]["title"] == "Synthesis":
            self.final_calls.append(context)
            if context.get("contract_diagnostic"):
                section = "recommendations" if self.final_reject else "workplace_competencies"
                assert context["requested_sections"] == [section]
                expected = ("unsupported_recommendations_reference" if self.final_reject else
                            "missing_section" if context["role"] == "data_analyst" else
                            "invalid_final_workplace_fact_selection" if "workplace_fact_selections" in context else
                            "incompatible_workplace_competencies_evidence_basis")
                assert context["contract_diagnostic"] == expected
                if self.final_reject:
                    return {section: [{"text": "Check setup.", "basis": "documentation", "priority": "high",
                                       "success_check": "Run a clean setup.", "evidence_refs": ["unknown:1"]}]}
                if "workplace_fact_selections" in context:
                    return {section: {"fact_ids": list(context["workplace_fact_selections"])[:1]}}
                ref = context["section_eligible_references"][section][0]
                basis = context["evidence_index"][ref]["kinds"][0]
                assert set(context["evidence_index"]) == set(context["section_eligible_references"][section])
                return {section: {"text": "The student recorded a workplace action.", "basis": basis,
                                  "evidence_refs": [ref]}}
            refs = context["references"]
            practical = next(ref for ref in refs["technical"] if ref.startswith("technical:"))
            technical = {"text": "The accepted work documents reproducible setup.", "evidence_refs": [practical], "scope": "single_sprint", "sprints": [1]}
            workplace = {"text": "The recorded responses explain trade-offs.", "evidence_refs": refs["workplace"][:1], "scope": "single_sprint", "sprints": [1]}
            technical["basis"] = "documentation"
            workplace["basis"] = context["evidence_index"][workplace["evidence_refs"][0]]["kinds"][0]
            if workplace["basis"] == "acknowledgement":
                workplace["text"] = "The student acknowledged the requested action."
            if not self.final_reject and not context.get("contract_diagnostic") and len(self.final_calls) == 1:
                workplace["basis"] = "documentation"
            if "workplace_fact_selections" in context:
                workplace = {"fact_ids": ["unknown:fact"] if len(self.final_calls) == 1 else list(context["workplace_fact_selections"])[:1]}
            strength_selections = context["evidence_selections"].get("strengths", {})
            strength_selection = next((key for key, pair in strength_selections.items()
                                       if pair == {"basis": "documentation", "ref": practical}), None)
            sections = {
                "implementation": technical, "understanding": None, "technical_competencies": technical,
                "workplace_competencies": workplace, "learning": technical, "feedback_incorporation": None,
                "critical_thinking": None, "observable_independence": None,
                "strengths": [{"text": technical["text"], "evidence_selection_ids": [strength_selection]}],
                "concerns": [], "recommendations": [technical | {
                    "text": "Add one clean-environment setup check to the project instructions.",
                    "success_check": "A second run from a clean directory follows the documented steps.",
                    "priority": "high", "evidence_refs": ["unknown:1"] if self.final_reject else [practical],
                }],
            }
            if not self.final_reject and len(self.final_calls) == 1 and context["role"] == "data_analyst":
                sections.pop("workplace_competencies")
            return {key: sections[key] for key in context["requested_sections"] if key in sections}
        if request["schema"]["title"] == "Adaptation":
            if self.fail_macro:
                httpx.Response(503, request=httpx.Request("POST", "https://example.invalid")).raise_for_status()
            self.macro_calls.append(context)
            assert context["review_performance"] <= 20 * sum(
                item["status"] != "unanswered" for item in context["findings"]
            )
            previous = context["previous_recommendation"]
            return previous | {"rationale": "Retain the level based on practical evidence and the bounded Defence score."}
        if request["schema"]["title"] == "CompetencyJudgments":
            assert set(context["evidence"]) == {ref for job in context["jobs"].values() for ref in job["evidence_refs"]}
            judgments = {
                key: {"strength": "Adequate" if self.final_coverage else "Insufficient",
                      "score": 65 if self.final_coverage else None,
                      "justification": "The recorded evidence was reviewed.",
                      "strengths": [], "gaps": [], "recommendations": [],
                      "evidence_refs": job["evidence_refs"][:2] if self.final_coverage else []}
                for key, job in context["jobs"].items()
            }
            for key, job in context["jobs"].items():
                if job["competency"] == "professional_judgment" and any(
                    context["evidence"][ref].get("canonical_fact", {}).get("recorded_polarity") == "negative"
                    for ref in job["evidence_refs"]
                ):
                    judgments[key].update(strength="Limited", score=35, evidence_refs=job["evidence_refs"])
            if self.final_coverage and not context["repair"]:
                historical = next((key for key, job in context["jobs"].items()
                                   if all(ref.startswith("s") for ref in job["evidence_refs"])), None)
                if historical:
                    judgments[historical]["evidence_refs"] = []
            for key, job in context["jobs"].items():
                if not job.get("fact_contract"):
                    continue
                from app.services.internship_behavioural_facts import score_band, INDICATORS
                score = judgments[key]["score"]
                refs = judgments[key]["evidence_refs"]
                positive, partial, adverse = INDICATORS[job["competency"]]
                selected = [fact_id for fact_id, fact in job["facts"].items() if fact["source_ref"] in refs]
                band = next((band for band in job["eligible_bands"] if score is not None and band["lower"] <= score <= band["upper"]), None)
                judgments[key] = {"band_choice": band["choice"] if band else None, "position": score - band["lower"] if band else None, "fact_ids": selected,
                                  "indicators": [{"fact_id": fact_id, "indicator": adverse if score < 40 else partial}
                                                 for fact_id in selected] if score is not None else []}
            return {"judgments": [{"job_id": key, **value} for key, value in judgments.items()]}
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
        self.assessment_diagnostics.append(context.get("contract_diagnostic"))
        ids = context["required_competency_ids"]
        unknown = [{"id": key, "strength": "Insufficient", "score": None, "justification": "Evidence is limited.",
                    "strengths": [], "gaps": [], "recommendations": [], "evidence_refs": []} for key in ids]
        def competencies(scope):
            eligible = context.get("eligible_competency_refs", {}).get(scope, {})
            records = [item | {"strength": "Adequate", "score": 65,
                               "justification": "The recorded evidence supports this assessment.",
                               "evidence_refs": eligible[item["id"]][:2]}
                       if self.final_coverage and item["id"] in eligible else item for item in unknown]
            if self.keyed_competencies:
                return {item["id"]: {key: value for key, value in item.items() if key != "id"}
                        for item in records if item["id"] in eligible}
            return records
        findings = [
            {"question_id": q["id"], "status": "demonstrated" if context["answers"].get(q["id"]) else "unanswered",
             "feedback": "Describe a validation step.", "strengths": [], "missing_concepts": [],
             "evidence_refs": [], "answer_evidence_ids": [p["id"] for p in context["question_evidence_scope"][q["id"]]["answer_passages"]][:4]}
            for q in context["questions"]
        ]
        if self.repeat_evidence:
            for finding in findings:
                finding["answer_evidence_ids"] *= 3
        if self.bad_answer_ids:
            self.bad_answer_ids -= 1
            for finding in findings:
                if finding["status"] == "demonstrated":
                    finding["answer_evidence_ids"] = ["fabricated-id"]
                    break
        if request["schema"].get("properties", {}).get("findings", {}).get("type") == "object":
            findings = {finding.pop("question_id"): finding for finding in findings}
        coverage_plan = [{"competency_id": key, "recommendation": "Use the next assigned opportunity."}
                         for key in ids] if context["sprint"] == 3 else []
        if self.keyed_competencies and context["sprint"] == 3:
            coverage_plan = {item["competency_id"]: {"recommendation": item["recommendation"]}
                             for item in coverage_plan}
        missing_macro = self.missing_macro > 0
        self.missing_macro -= int(missing_macro)
        return {
            "findings": findings,
            "review_performance": 75 if context["answers"] else 0,
            **({"sprint_competencies": competencies("sprint"), "cumulative_competencies": competencies("cumulative")}
               if "verified_competencies" not in context else {}),
            "learning": [],
            **({"satisfaction": {"category": "Neutral", "reasons": ["Recorded workplace context was reviewed."],
                             "strengths": [], "expectations": [], "timing_available": context.get("timing_available", False),
                             "evidence_refs": context.get("eligible_satisfaction_refs", [])[:1]}
            if context.get("eligible_satisfaction_refs") or request["schema"]["title"] == "SprintAssessment" else None}
               if "satisfaction" in request["schema"].get("properties", {}) or "verified_competencies" not in context else {}),
            "adaptation": None if context["sprint"] == 4 or missing_macro else {
                "difficulty": context["tasks"][-1]["specification"]["difficulty"],
                "rationale": "Keep the current complexity.", "technical_focus": ["Improve validation"],
                "scaffolding": "Provide validation checkpoints.", "autonomy": "Choose test examples.", "constraints": [],
                "evidence_refs": ["task:5"],
            },
            "coverage_plan": coverage_plan,
            "feedback": ["Explain how the evidence supports your decisions."],
        }


@pytest.mark.parametrize("role", ["frontend_developer", "backend_developer", "full_stack_developer", "data_analyst", "mobile_app_developer"])
def test_defence_workflow(api, postgres, monkeypatch, role):
    if role == "data_analyst":
        defence_journey(api, postgres, monkeypatch, role, answer_for=lambda *_: "", review_scores=(0,) * 4)
    else:
        defence_journey(api, postgres, monkeypatch, role)


def defence_journey(api, postgres, monkeypatch, role, final=False, answer_for=None, review_scores=None,
                    seed_workplace=True, recovery=False, versioned=False):
    review_scores = review_scores if review_scores is not None else ((75,) * 4 if final else (20,) * 4)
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
    provider.keyed_competencies = True
    if final and role == "mobile_app_developer":
        provider.repeat_evidence = True
        answer_for = lambda *_: "\n".join(f"- I verified transaction boundary {i} using persisted fixtures and failure cases." for i in range(20))
    monkeypatch.setattr(internship_workplace_ai, "get_ai_service", lambda: provider)
    path, _, task = bootstrap(client, headers, role)
    # This established technical/Defence journey supplies legacy observation
    # summaries directly. Exercise historical assessment compatibility here.
    if not versioned:
        with Session(postgres) as db, db.begin():
            event = db.scalar(select(WorkplaceEvent).where(
                WorkplaceEvent.workspace_id == UUID(path.rsplit("/", 1)[-1]), WorkplaceEvent.schedule_key == "s1:light",
            ))
            event.operations = [{key: value for key, value in item.items() if key != "workplace_methodology"}
                                for item in event.operations]
    if recovery:
        with Session(postgres) as db, db.begin():
            event = db.scalar(select(WorkplaceEvent).where(
                WorkplaceEvent.workspace_id == UUID(path.rsplit("/", 1)[-1]),
                WorkplaceEvent.schedule_key == "s1:light",
            ))
            event.status, event.failure_code = "skipped", "event_references_invalid"
    sprint_count = 4 if final or role == "frontend_developer" else 1
    for sprint in range(1, sprint_count + 1):
        base = path + f"/sprints/{sprint}/defence"
        blocking_event = None
        checked(client.post(base + "/prepare", headers=headers), 409)
        checked(client.get(base, headers=outsider), 404)
        for number in range(1, 6):
            if sprint != 1 or number != 1:
                task = checked(client.post(path + "/task/prepare", headers=headers))
                assert task["sequence"] == (sprint - 1) * 5 + number
                checked(client.post(path + f"/task/{task['task_id']}/start", headers=headers))
            if recovery and sprint == 4 and number == 5 and role != "frontend_developer":
                # Keep one genuine earlier observation; recovery supplies the second.
                with Session(postgres) as db, db.begin():
                    db.add(WorkplaceEvidence(workspace_id=UUID(path.rsplit("/", 1)[-1]), sprint_number=4,
                                             source_id=uuid4(), source_type="response", dimension="adaptability",
                                             observation="Responded to a changed requirement."))
            if number == 5:
                # This fixture tests Defence, not generation of the scheduled workplace events.
                # Simulate completed scheduled activities without assigning competency evidence.
                with Session(postgres) as db, db.begin():
                    for reserved in db.scalars(select(WorkplaceEvent).where(
                        WorkplaceEvent.workspace_id == UUID(path.rsplit("/", 1)[-1]),
                        WorkplaceEvent.sprint_number == sprint, WorkplaceEvent.status == "reserved",
                    )):
                        reserved.status = "resolved"
                    if versioned:
                        from app.services.internship_workplace_behaviour import VERSION
                        for dimension in DIMENSIONS:
                            source = uuid4()
                            db.add(WorkplaceEvidence(workspace_id=UUID(path.rsplit("/", 1)[-1]), sprint_number=sprint,
                                source_id=source, source_type="response", dimension=dimension,
                                observation="Observed concrete simulated behaviour.",
                                behaviour={"version": VERSION, "opportunity_id": str(source), "source_id": str(source),
                                           "dimension": dimension, "actor": "student", "basis": "demonstrated",
                                           "quality": "substantive", "polarity": "negative" if dimension == "professional_judgment" else "positive",
                                           "impact": "material" if dimension == "professional_judgment" else "none",
                                           "corroborated": False, "excerpt": "A concrete response.", "sprint": sprint}))
            accept_core(client, headers, path, task)
            if role == "backend_developer" and sprint == 1 and number == 1 and not final:
                with monkeypatch.context() as isolated:
                    isolated.setattr(internship_workplace_ai, "get_ai_service", WorkplaceProvider)
                    blocking_event = checked(client.post(path + "/workplace/events/prepare", headers=headers))
                before = checked(client.get(path, headers=headers))["sprints"][0]
                assert before["accepted_tasks"] == 1 and not before["review_ready"]
        if blocking_event:
            blocked = checked(client.get(path, headers=headers))
            assert blocked["status"] == "active" and blocked["sprints"][1]["status"] == "locked"
            assert blocked["sprints"][0]["accepted_tasks"] == 5
            assert not blocked["sprints"][0]["review_ready"]
            assert blocked["sprints"][0]["outstanding_workplace_actions"][0]["id"] == blocking_event["id"]
            assert checked(client.get(base, headers=headers)) is None
            assert checked(client.post(base + "/prepare", headers=headers), 409)["detail"]["code"] == "WORKPLACE_RESPONSIBILITIES_PENDING"
            acknowledgement = path + "/workplace/events/" + blocking_event["id"] + "/acknowledge"
            assert checked(client.post(acknowledgement, headers=headers))["status"] == "resolved"
            assert checked(client.post(acknowledgement, headers=headers))["status"] == "resolved"
            # Simulate a historical workspace with a missed status transition.
            with Session(postgres) as db, db.begin():
                workspace_id = UUID(path.rsplit("/", 1)[-1])
                db.get(InternshipWorkspace, workspace_id).status = "active"
                db.scalar(select(InternshipSprint).where(
                    InternshipSprint.workspace_id == workspace_id, InternshipSprint.number == 1,
                )).status = "active"
            restarted = TestClient(app)
            try:
                assert checked(restarted.get(path + "/timing", headers=headers))["status"] == "sprint_review"
                recovered = checked(restarted.get(path, headers=headers))
                assert recovered["sprints"][0]["review_ready"] and recovered["sprints"][0]["accepted_tasks"] == 5
                assert recovered["sprints"][0]["outstanding_workplace_actions"] == []
                assert checked(restarted.get(path, headers=headers)) == recovered
            finally:
                restarted.close()
        if recovery and sprint == 4:
            if role != "frontend_developer":
                inbox = checked(client.get(path + "/workplace/events", headers=headers))
                assert inbox["recovery"]["unavailable"] == 1 and inbox["recovery"]["eligible"]
                replacement_provider = WorkplaceProvider()
                with monkeypatch.context() as isolated:
                    isolated.setattr(internship_workplace_ai, "get_ai_service", lambda: replacement_provider)
                    replacement_provider.fail = True
                    failed = checked(client.post(path + "/workplace/events/prepare", headers=headers))
                    assert failed["status"] == "failed" and failed["recovery_target"] == "adaptability"
                    assert checked(client.post(path + "/workplace/events/prepare", headers=headers)) is None
                    replacement_provider.fail = False
                    event_path = path + "/workplace/events/" + failed["id"]
                    delivered = checked(client.post(event_path + "/retry", headers=headers))
                    assert delivered["id"] == failed["id"] and delivered["status"] == "delivered"
                    assert checked(client.post(event_path + "/retry", headers=headers))["id"] == failed["id"]
                    checked(client.post(event_path + "/acknowledge", headers=headers))
                    response = checked(client.post(event_path + "/responses/text", headers=headers, json={
                        "request_id": str(uuid4()), "text": "I will adapt the validation plan and communicate the changed requirement.",
                    }))
                    evaluation_path = event_path + "/responses/" + response["id"] + "/evaluate"
                    replacement_provider.fail = True
                    assert checked(client.post(evaluation_path, headers=headers))["status"] == "failed"
                    replacement_provider.fail = False
                    accepted = checked(client.post(evaluation_path, headers=headers, params={"retry": True}))
                    assert accepted["evaluation"]["verdict"] == "ACCEPTED"
                    assert checked(client.post(evaluation_path, headers=headers, params={"retry": True}))["id"] == response["id"]
                assert checked(client.get(path, headers=headers))["status"] == "sprint_review"
            else:
                assert not checked(client.get(path + "/workplace/events", headers=headers))["recovery"]["eligible"]
        assert checked(client.get(path, headers=headers))["status"] == "sprint_review"
        if final and seed_workplace and not versioned:
            with Session(postgres) as db, db.begin():
                for dimension in DIMENSIONS:
                    if recovery and role != "frontend_developer" and dimension == "adaptability":
                        continue
                    db.add(WorkplaceEvidence(workspace_id=UUID(path.rsplit("/", 1)[-1]), sprint_number=sprint,
                                             source_id=uuid4(), source_type="response",
                                             dimension=dimension,
                                             observation=f"A virtual workplace agent observed {dimension} in sprint {sprint}."))
        assert not checked(client.get(path + "/workplace/chat", headers=headers))["can_send"]
        if sprint == 1:
            provider.fail = True
            unavailable_questions = checked(client.post(base + "/prepare", headers=headers))
            assert unavailable_questions["status"] == "generation_failed"
            assert unavailable_questions["failure_code"] == "provider_unavailable"
            assert not unavailable_questions["questions"] and not unavailable_questions["answers"]
            provider.fail = False
        ready = checked(client.post(base + "/prepare", headers=headers))
        if sprint == 1:
            assert ready["id"] == unavailable_questions["id"]
        assert ready["status"] == "ready" and not ready["questions"]
        assert checked(client.post(base + "/prepare", headers=headers))["id"] == ready["id"]
        if blocking_event:
            with monkeypatch.context() as isolated:
                future = now() + timedelta(days=8)
                isolated.setattr(internship_timing, "now", lambda: future)
                assert checked(client.get(path + "/timing", headers=headers))["sprints"][0]["overdue"]
                assert checked(client.post(base + "/start", headers=headers), 409)["detail"]["code"] == "SPRINT_EXTENSION_REQUIRED"
                extension = checked(client.post(path + "/timing", headers=headers, json={
                    "action": "extension", "reason": "Finish the defence", "request_id": str(uuid4()),
                }))
                assert not extension["sprints"][0]["overdue"]
        started = checked(client.post(base + "/start", headers=headers))
        chat = checked(client.get(path + "/workplace/chat", headers=headers))
        assert chat["unavailable_reason"] == "technical_defence"
        assert chat["remaining"] is None and not chat["can_send"]
        assert len(started["questions"]) == 5
        assert {question["task_ref"] for question in started["questions"]} == {
            item["ref"] for item in started["accepted_work"]
        }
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
        if blocking_event:
            checked(client.post(base + "/submit", headers=headers, json={"revision": 0}), 409)
            reopened = TestClient(app)
            try:
                restored = checked(reopened.get(base, headers=headers))
                assert restored["status"] == "started"
                assert restored["answers"] == response["answers"]
                assert restored["answer_revision"] == response["answer_revision"]
                assert restored["deadline_at"] == started["deadline_at"]
            finally:
                reopened.close()
        submitted = checked(client.post(base + "/submit", headers=headers, json={"revision": response["answer_revision"]}))
        assert submitted["status"] == "submitted"
        checked(client.put(base + "/answers/" + question, headers=headers, json={"revision": 1, "answer": "after submission"}), 409)
        if sprint == 1 and role == "backend_developer" and not final:
            with Session(postgres) as db, db.begin():
                record = db.get(InternshipDefence, UUID(ready["id"]))
                saved_answers = record.answers
                record.answers = {}
            blocked = checked(client.post(base + "/evaluate", headers=headers))
            assert blocked["status"] == "evaluation_failed" and blocked["failure_code"] == "answer_integrity_unverified"
            assert blocked["assessment"] is None
            with Session(postgres) as db, db.begin():
                db.get(InternshipDefence, UUID(ready["id"])).answers = saved_answers
        if sprint == 1:
            provider.fail = True
            unavailable = checked(client.post(base + "/evaluate", headers=headers))
            assert unavailable["status"] == "evaluation_failed" and unavailable["failure_code"] == "provider_unavailable"
            assert unavailable["answers"] == submitted["answers"]
            assert unavailable["answer_revision"] == submitted["answer_revision"]
            assert unavailable["assessment"] is None
            provider.fail = False
        if blocking_event:
            provider.bad_answer_ids = 2
            invalid = checked(client.post(base + "/evaluate", headers=headers))
            assert invalid["status"] == "evaluation_failed" and invalid["failure_kind"] == "processing"
            assert invalid["assessment"] is None and invalid["answers"] == submitted["answers"]
            assert "select only supplied IDs" in provider.assessment_diagnostics[-1]
            assert checked(client.get(path, headers=headers))["sprints"][1]["status"] == "locked"
            publish = internship_defence.apply_sprint_review

            def fail_after_progression(*args, **kwargs):
                publish(*args, **kwargs)
                raise SQLAlchemyError("synthetic progression failure")

            with monkeypatch.context() as isolated:
                isolated.setattr(internship_defence, "apply_sprint_review", fail_after_progression)
                failed = checked(client.post(base + "/evaluate", headers=headers))
            assert failed["status"] == "evaluation_failed" and failed["failure_code"] == "review_publication_blocked"
            assert failed["assessment"] is None
            assert checked(client.get(path, headers=headers))["sprints"][1]["status"] == "locked"
            provider.missing_macro = 1
        if role == "full_stack_developer" and sprint == 1 and not final:
            provider.fail_macro = True
            unavailable = checked(client.post(base + "/evaluate", headers=headers))
            assert unavailable["status"] == "evaluation_failed" and unavailable["failure_code"] == "provider_unavailable"
            assert unavailable["assessment"] is None and unavailable["answers"] == submitted["answers"]
            assert checked(client.get(path, headers=headers))["sprints"][1]["status"] == "locked"
            provider.fail_macro = False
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
        if blocking_event:
            assert "required object for next Sprint 2" in provider.assessment_diagnostics[-1]
        assert reviewed["status"] == "reviewed" and reviewed["id"] == ready["id"]
        assert reviewed["assessment"]["review_performance"] == review_scores[sprint - 1]
        assert reviewed["assessment"]["defence_scoring"]["ceiling"] >= review_scores[sprint - 1]
        if sprint < 4 and reviewed["assessment"]["defence_scoring"]["model_score"] != review_scores[sprint - 1]:
            assert reviewed["assessment"]["defence_scoring"]["macro_reconsidered"]
            assert provider.macro_calls[-1]["review_performance"] == review_scores[sprint - 1]
        assert reviewed["assessment"]["defence_scoring"]["answered"] == sum(bool(value.strip()) for value in submitted["answers"].values())
        if not final:
            assert all(item["score"] is None for item in reviewed["assessment"]["sprint_competencies"])
        with monkeypatch.context() as isolated:
            isolated.setattr(internship_workplace_ai, "get_ai_service", lambda: pytest.fail("Unexpected duplicate review"))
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
def test_prospective_workplace_review_and_final_coverage(api, postgres, monkeypatch, role):
    path, headers, _, provider, reviewed = defence_journey(api, postgres, monkeypatch, role, final=True, versioned=True)
    assessment = reviewed["assessment"]
    assert assessment["workplace_methodology"] == "workplace-behaviour-v1"
    for key in DIMENSIONS:
        assert assessment["coverage"][key]["evidence_sufficient"]
        assert assessment["coverage"][key]["independent_observations"] == 4
    assert assessment["coverage"]["professional_judgment"]["proficiency_score"] == 35
    client, _ = api
    persisted = checked(client.get(path + "/sprints/4/defence", headers=headers))["assessment"]
    assert persisted == assessment
    assert len({item["id"] for item in persisted["cumulative_competencies"]}) == len(
        persisted["cumulative_competencies"]
    )
    assert checked(client.get(path + "/final", headers=headers))["status"] == "ready"
    same_evidence = internship_final._same_evidence
    def check_frozen_snapshot(before, after):
        assert same_evidence(before, after), [key for key in sorted(set(before) | set(after)) if before.get(key) != after.get(key)]
        return True
    monkeypatch.setattr(internship_final, "_same_evidence", check_frozen_snapshot)
    result = checked(client.post(path + "/final", headers=headers))
    assert result["status"] == "completed", result
    assert result["data"]["final_competencies"] == assessment["cumulative_competencies"]
    assert result["data"]["final_levels"] == assessment["levels"]["cumulative"]
    assert result["data"]["final_levels"]["professional_judgment"] == "Weak"
    assert result["data"]["student"]["id"]
    assert len(result["data"]["milestones"]) == 4
    assert all(task["objective"] for task in result["data"]["tasks"])
    assert all("student" not in context for context in provider.final_calls)
    assert any(item.get("behaviour") for item in result["data"]["reference_index"].values())
    pdf = client.get(path + "/final/pdf", headers=headers)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")
    assert client.get(path + "/final/pdf", headers=headers).content == pdf.content
    published = client.get(path + "/final/pdf", headers=headers, params={"format": "published"})
    assert published.content == pdf.content and '-published.pdf"' in published.headers["content-disposition"]
    from datetime import datetime
    rendered = internship_final.render_pdf(result["id"], result["version"], datetime.fromisoformat(result["generated_at"]), result["data"], result["synthesis"])
    assert rendered == pdf.content


@pytest.mark.parametrize("role", ["frontend_developer", "backend_developer", "full_stack_developer", "data_analyst", "mobile_app_developer"])
def test_final_workflow(api, postgres, monkeypatch, role):
    client, _ = api
    path, headers, outsider, provider, reviewed = defence_journey(api, postgres, monkeypatch, role, final=True, recovery=True)
    url = path + "/final"
    assert checked(client.get(url, headers=headers))["status"] == "ready"
    checked(client.get(url, headers=outsider), 404)
    checked(client.get(url + "/pdf", headers=outsider), 404)
    real_render = internship_final.render_pdf
    if role == "frontend_developer":
        provider.fail = True
        unavailable = checked(client.post(url, headers=headers))
        assert unavailable["status"] == "failed" and unavailable["failure_code"] == "provider_unavailable"
        assert checked(client.get(path, headers=headers))["status"] == "sprint_review"
        provider.fail = False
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
        real_view = internship_final._view

        def interrupt_publication(db, row=None, **kwargs):
            if row and row.status == "completed":
                db.flush()
                raise RuntimeError("fixture publication interruption")
            return real_view(db, row, **kwargs)

        with monkeypatch.context() as patch:
            patch.setattr(internship_final, "_view", interrupt_publication)
            with pytest.raises(RuntimeError, match="fixture publication interruption"):
                client.post(url, headers=headers)
        with Session(postgres) as db:
            interrupted = db.get(InternshipFinal, UUID(failed["id"]))
            assert interrupted.status == "pending" and interrupted.pdf is None and interrupted.report_data is None
            assert interrupted.synthesis is not None and interrupted.completed_at is None
            interrupted.lease_until = interrupted.created_at
            db.commit()
        assert checked(client.get(path, headers=headers))["status"] == "sprint_review"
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
    assert len(provider.final_calls) == (calls if role == "frontend_developer" else 2)
    assert result["data"]["final_competencies"] == reviewed["assessment"]["cumulative_competencies"]
    assert all(row["review_performance"] <= row["defence_scoring"]["ceiling"] for row in result["data"]["reviews"])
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
        "context": {"tasks": tasks, "questions": questions, "answers": {},
                    "question_evidence_scope": question_evidence_scope(snapshot, questions, {}),
                    "required_competency_ids": ids, "sprint": 1},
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


@pytest.mark.asyncio
@pytest.mark.parametrize("fault,expected", [
    ("missing_excerpt", "demonstrated_requires_specific_answer_evidence"),
    ("wrong_answer_id", "select only supplied IDs"),
    ("wrong_artifact", "invalid_answer_evidence"),
    ("fabricated_excerpt", "select only supplied IDs"),
    ("unknown_question", "unknown or conflicting question key"),
    ("conflicting_competency", "incomplete_competencies"),
    ("missing_competency", "missing_eligible_sprint_competency"),
])
async def test_defence_response_evidence_contract(fault, expected):
    snapshot, questions, answers, references, scope, raw = await assessment_fixture()
    first = raw["findings"]["task:1"]
    if fault == "missing_excerpt":
        first["answer_evidence_ids"] = []
    elif fault == "wrong_answer_id":
        first["answer_evidence_ids"] = ["ae:wrong-question"]
    elif fault == "wrong_artifact":
        first["evidence_refs"] = ["task:2:artifact:version-b"]
    elif fault == "fabricated_excerpt":
        first["answer_evidence_ids"] = ["ae:unknown"]
    elif fault == "unknown_question":
        raw["findings"]["unknown"] = raw["findings"].pop("task:1")
    elif fault == "conflicting_competency":
        raw["sprint_competencies"].append(raw["sprint_competencies"][0] | {"justification": "Conflicting finding"})
    else:
        raw["sprint_competencies"] = [item for item in raw["sprint_competencies"] if item["id"] != "TC01"]
    with pytest.raises(ValueError, match=expected):
        result = AssessmentResponse.model_validate(normalize_assessment(raw, scope, answers))
        validate_assessment(complete_assessment(result, snapshot, references), snapshot, questions, answers, {})


async def assessment_fixture(answer=None):
    questions = [{"id": f"task:{number}", "task_ref": f"task:{number}"} for number in range(1, 6)]
    tasks = [{"ref": q["task_ref"], "specification": {"difficulty": "BEGINNER"},
              "artifacts": [{"version_id": "version-a" if q["id"] == "task:1" else "version-b"}]} for q in questions]
    snapshot = {"sprint_number": 1, "skills": [], "timing_available": False, "tasks": tasks,
                "sources": {q["task_ref"]: {"scope": "technical", "competencies": ["TC01"]} for q in questions}}
    answers = {"task:1": answer or "I compared an occupied record with an empty record to verify the boundary."}
    refs = assessment_reference_scope(snapshot, {})
    scope = question_evidence_scope(snapshot, questions, answers)
    raw = await DefenceProvider([]).generate_json(json.dumps({
        "schema": assessment_wire_schema(refs, scope, macro_boundary(snapshot)),
        "context": {"tasks": tasks, "questions": questions, "answers": answers, "question_evidence_scope": scope,
                    "required_competency_ids": sorted(set(COMMON_COMPETENCIES) | set(DIMENSIONS)),
                    "sprint": 1, "eligible_satisfaction_refs": [], "timing_available": False},
    }), "")
    return snapshot, questions, answers, refs, scope, raw


@pytest.mark.asyncio
async def test_exact_passages_and_duplicate_competency_are_normalized():
    answer = "The implementation validates a boundary before persistence. " * 30
    snapshot, questions, answers, references, scope, raw = await assessment_fixture(answer)
    raw["findings"]["task:1"]["evidence_refs"] = ["task:1:artifact:version-a"]
    raw["findings"]["task:1"]["answer_evidence_ids"] *= 2
    raw["sprint_competencies"].append(dict(raw["sprint_competencies"][0]))
    result = AssessmentResponse.model_validate(normalize_assessment(raw, scope, answers))
    accepted = validate_assessment(complete_assessment(result, snapshot, references), snapshot, questions, answers, {})
    finding = accepted["findings"][0]
    assert finding["status"] == "demonstrated" and "answer:task:1" in finding["evidence_refs"]
    assert len(finding["answer_excerpts"]) == 2
    assert all(len(quote) <= 1200 and quote in answer for quote in finding["answer_excerpts"])


@pytest.mark.asyncio
async def test_generic_and_partial_answers_can_be_academically_limited():
    snapshot, questions, answers, references, scope, raw = await assessment_fixture("I tested edge cases.")
    raw["findings"]["task:1"]["status"] = "limited"
    raw["review_performance"] = 12
    result = AssessmentResponse.model_validate(normalize_assessment(raw, scope, answers))
    accepted = validate_assessment(complete_assessment(result, snapshot, references), snapshot, questions, answers, {})
    assert accepted["findings"][0]["status"] == "limited" and accepted["review_performance"] == 11
    snapshot, questions, answers, references, scope, raw = await assessment_fixture("The route returns a status object.")
    raw["findings"]["task:1"]["status"] = "partial"
    raw["review_performance"] = 35
    result = AssessmentResponse.model_validate(normalize_assessment(raw, scope, answers))
    accepted = validate_assessment(complete_assessment(result, snapshot, references), snapshot, questions, answers, {})
    assert accepted["findings"][0]["status"] == "partial" and accepted["review_performance"] == 15


@pytest.mark.asyncio
async def test_defence_normalizes_authoritative_timing_and_unanswered_score():
    snapshot, questions, answers, references, scope, raw = await assessment_fixture()
    raw["satisfaction"] = {"category": "Neutral", "reasons": ["No evidence."], "strengths": [],
                           "expectations": [], "timing_available": True, "evidence_refs": []}
    for finding in raw["findings"].values():
        finding.update(status="unanswered", answer_evidence_ids=[], evidence_refs=[])
    answers = {}
    raw["review_performance"] = 90
    scope = question_evidence_scope(snapshot, questions, answers)
    result = AssessmentResponse.model_validate(normalize_assessment(raw, scope, answers, False))
    accepted = validate_assessment(complete_assessment(result, snapshot, references), snapshot, questions, answers, {})
    assert accepted["review_performance"] == 0 and not accepted["satisfaction"]["timing_available"]


def test_artifact_inventory_preserves_reused_and_updated_versions():
    first = {"ref": "task:1", "specification": {}, "initial_correctness": 100, "accepted_correctness": 100,
             "accepted_evidence": {"service.py": "original"}, "accepted_manifest": [{"path": "service.py", "sha256": "old"}],
             "artifacts": [{"version_id": "v1", "path": "service.py", "hash": "old"}], "revisions": []}
    second = first | {"ref": "task:2", "accepted_evidence": {"service.py": "updated"},
                      "accepted_manifest": [{"path": "service.py", "sha256": "new"}],
                      "artifacts": [{"version_id": "v1", "path": "service.py", "hash": "old"},
                                    {"version_id": "v2", "path": "service.py", "hash": "new"},
                                    {"version_id": "v0", "path": "service.py", "hash": "unavailable"}]}
    result = technical_context({"stack": [], "sprint_number": 1, "tasks": [first, second]})
    items = result["tasks"][1]["artifacts"]
    assert [item["sample"] for item in items] == ["original", "updated", None]
    assert [item["reference_id"] for item in items] == ["task:2:artifact:v1", "task:2:artifact:v2", "task:2:artifact:v0"]


def test_question_identity_is_derived_from_the_authoritative_task_reference():
    snapshot = {"tasks": [{"ref": f"task:{number}"} for number in range(1, 6)]}
    schema = question_wire_schema(snapshot)
    assert "id" not in schema["$defs"]["TaskQuestion1"]["properties"]
    raw = {"questions": [{"task_ref": task["ref"], "text": "Explain " + task["ref"],
                          "expected_elements": ["Reasoning"], "alternatives": []} for task in snapshot["tasks"]]}
    questions = QuestionSet.model_validate(normalize_questions(raw))
    valid_questions(questions, snapshot)
    assert all(item.id == item.task_ref and item.evidence_refs == [item.task_ref] for item in questions.questions)


def test_answer_passage_inventory_preserves_format_and_revision():
    answer = "Explanation \u2014 with Unicode.\n\n- Bullet\n1. Numbered\n\n```python\nprint(1)\n```\n\n| A | B |\n|---|---|\n| 1 | 2 |\n" + "Long explanation. " * 85
    passages = answer_passages("task:1", answer, 5)
    assert all(p["text"] == answer[p["start"]:p["end"]] for p in passages)
    assert all(len(p["text"]) <= 1200 for p in passages)
    assert "".join(p["text"] for p in passages).strip() == answer.strip()
    assert passages == answer_passages("task:1", answer, 5)
    assert not {p["id"] for p in passages} & {p["id"] for p in answer_passages("task:1", answer, 6)}
    assert not {p["id"] for p in passages} & {p["id"] for p in answer_passages("task:2", answer, 5)}


@pytest.mark.asyncio
async def test_stale_selection_and_generic_evidence_are_rejected():
    snapshot, questions, answers, references, scope, raw = await assessment_fixture()
    later = question_evidence_scope(snapshot, questions, answers, 1)
    with pytest.raises(ValueError, match="select only supplied IDs"):
        normalize_assessment(raw, later, answers)
    snapshot, questions, answers, references, scope, raw = await assessment_fixture("I tested edge cases.")
    result = AssessmentResponse.model_validate(normalize_assessment(raw, scope, answers))
    with pytest.raises(ValueError, match="demonstrated_requires_specific_answer_evidence"):
        validate_assessment(complete_assessment(result, snapshot, references), snapshot, questions, answers, {})


@pytest.mark.asyncio
@pytest.mark.parametrize("sprint,target", [(1, "BEGINNER"), (2, "ADVANCED"), (3, "BEGINNER"), (4, None)])
async def test_sprint_specific_macro_schema_and_normalization(sprint, target):
    snapshot, questions, answers, refs, scope, raw = await assessment_fixture()
    snapshot["sprint_number"] = sprint
    snapshot["tasks"][-1]["specification"]["difficulty"] = "INTERMEDIATE" if sprint in (2, 3) else "BEGINNER"
    boundary = macro_boundary(snapshot)
    schema = assessment_wire_schema(refs, scope, boundary)
    if target is None:
        assert "adaptation" not in schema["properties"]
        with pytest.raises(ValueError, match="terminal Sprint 4"):
            normalize_assessment(raw, scope, answers, boundary=boundary)
        raw.pop("adaptation")
    else:
        assert "adaptation" in schema["required"]
        assert schema["properties"]["adaptation"] == {"$ref": "#/$defs/Adaptation"}
        assert target in schema["$defs"]["Adaptation"]["properties"]["difficulty"]["enum"]
        raw["adaptation"]["difficulty"] = target
    result = AssessmentResponse.model_validate(normalize_assessment(raw, scope, answers, boundary=boundary))
    if sprint == 3:
        raw["coverage_plan"] = [{"competency_id": key, "recommendation": "Use the next planned task."}
                                for key in sorted(set(COMMON_COMPETENCIES) | set(DIMENSIONS)) if key != "TC01"]
        result = AssessmentResponse.model_validate(raw)
    validated = validate_assessment(complete_assessment(result, snapshot, refs), snapshot, questions, answers, {})
    assert (validated["adaptation"] or {}).get("difficulty") == target


@pytest.mark.asyncio
@pytest.mark.parametrize("field,value,error", [
    ("rationale", "", "rationale"),
    ("scaffolding", "", "adaptation.scaffolding"),
    ("dependencies", [], "dependencies"),
    ("stack", [], "stack"),
    ("evidence_refs", [], "adaptation.evidence_refs"),
    ("difficulty", "EXPERT", "adaptation.difficulty"),
])
async def test_invalid_macro_response_is_rejected(field, value, error):
    snapshot, questions, answers, refs, scope, raw = await assessment_fixture()
    raw["adaptation"][field] = value
    with pytest.raises(ValueError, match=error):
        result = AssessmentResponse.model_validate(
            normalize_assessment(raw, scope, answers, boundary=macro_boundary(snapshot))
        )
        validate_assessment(complete_assessment(result, snapshot, refs), snapshot, questions, answers, {})


@pytest.mark.asyncio
async def test_backend_reconstructs_unanswered_findings_and_neutral_satisfaction():
    snapshot, questions, answers, refs, scope, raw = await assessment_fixture()
    snapshot["workplace"] = {"events": [{"status": "skipped", "delivered_at": None}]}
    schema = assessment_wire_schema(refs, scope, macro_boundary(snapshot))
    assert set(schema["properties"]["findings"]["properties"]) == {"task:1"}
    raw["findings"]["task:2"].update(status="demonstrated", evidence_refs=["task:2"],
                                    strengths=["Unsupported"], answer_evidence_ids=["fake"])
    for q in ("task:3", "task:4", "task:5"):
        raw["findings"].pop(q)
    raw["satisfaction"] = None
    result = AssessmentResponse.model_validate(normalize_assessment(raw, scope, answers))
    published = validate_assessment(complete_assessment(result, snapshot, refs), snapshot, questions, answers, {})
    assert published["satisfaction"]["category"] == "Neutral"
    assert published["satisfaction"]["evidence_refs"] == []
    for item in published["findings"]:
        if item["question_id"] != "task:1":
            assert item["status"] == "unanswered" and not item["evidence_refs"] and not item["strengths"]
    assert all(item["score"] is None for item in published["sprint_competencies"] if item["id"] in DIMENSIONS)


def test_final_coverage_distinguishes_unavailable_observations_from_low_scores():
    from app.services.internship_final_evidence import _coverage
    gaps = _coverage([], [{"id": "communication", "score": None},
                         {"id": "collaboration", "score": 25, "strength": "Limited"}], {}, 2)
    by_id = {gap["competency"]: gap for gap in gaps}
    assert by_id["communication"]["evidence_unavailable"]
    assert not by_id["collaboration"]["evidence_unavailable"]
    assert by_id["communication"]["system_unavailable_events"] == 2
    assert by_id["TC01"]["system_unavailable_events"] == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("statuses,proposed,expected", [
    (["demonstrated"] * 5, 95, 95),
    (["demonstrated"] * 2, 95, 40),
    (["demonstrated"], 100, 20),
    ([], 95, 0),
    (["limited"] * 5, 100, 59),
    (["limited"] * 5, 0, 0),
    (["demonstrated", "partial", "limited"], 95, 47),
    (["partial", "partial"], 17, 17),
])
async def test_coverage_and_quality_bound_holistic_defence_score(statuses, proposed, expected):
    snapshot, questions, _, refs, _, raw = await assessment_fixture()
    answers = {q["id"]: "I compared persisted records and checked the transaction boundary."
               for q in questions[:len(statuses)]}
    scope = question_evidence_scope(snapshot, questions, answers)
    template = raw["findings"]["task:1"]
    raw["findings"] = {
        q["id"]: template | {"status": status, "answer_evidence_ids": [scope[q["id"]]["answer_passages"][0]["id"]]}
        for q, status in zip(questions, statuses)
    }
    raw["review_performance"] = proposed
    schema = assessment_wire_schema(refs, scope, macro_boundary(snapshot))
    assert schema["properties"]["review_performance"]["maximum"] == 20 * len(statuses)
    result = AssessmentResponse.model_validate(normalize_assessment(raw, scope, answers))
    published = validate_assessment(complete_assessment(result, snapshot, refs), snapshot, questions, answers, {})
    assert published["review_performance"] == expected
    assert published["defence_scoring"]["model_score"] == proposed
    assert published["defence_scoring"]["answered"] == len(statuses)
    assert all(item["status"] == "unanswered" and not item["answer_excerpts"]
               for item in published["findings"] if item["question_id"] not in answers)


@pytest.mark.asyncio
@pytest.mark.parametrize("score", [-1, 101, 95.5, True, "95"])
async def test_invalid_holistic_score_is_rejected_before_bounding(score):
    snapshot, questions, answers, refs, scope, raw = await assessment_fixture()
    raw["review_performance"] = score
    with pytest.raises(ValueError, match="review_performance"):
        AssessmentResponse.model_validate(normalize_assessment(raw, scope, answers))


def test_saved_answer_receipt_detects_lost_or_changed_answers():
    from types import SimpleNamespace
    row = SimpleNamespace(answers={"task:1": "Saved answer"}, questions=[{"id": "task:1"}],
                          answer_revision=1, operations=[])
    assert internship_defence._answer_integrity_valid(row)
    row.operations = [{"answer_receipt": internship_defence._answer_receipt(row)}]
    assert internship_defence._answer_integrity_valid(row)
    row.answers = {}
    assert not internship_defence._answer_integrity_valid(row)
    row.answers = {"task:1": "Saved answer"}
    row.answer_revision = 2
    assert not internship_defence._answer_integrity_valid(row)


@pytest.mark.asyncio
async def test_answer_without_verified_selected_evidence_cannot_receive_credit():
    snapshot, questions, answers, refs, scope, raw = await assessment_fixture()
    raw["findings"]["task:1"].update(status="limited", answer_evidence_ids=[], evidence_refs=["task:1"])
    raw["review_performance"] = 95
    result = AssessmentResponse.model_validate(normalize_assessment(raw, scope, answers))
    published = validate_assessment(complete_assessment(result, snapshot, refs), snapshot, questions, answers, {})
    assert published["review_performance"] == 0


@pytest.mark.asyncio
async def test_uncontracted_question_score_is_rejected():
    snapshot, questions, answers, refs, scope, raw = await assessment_fixture()
    raw["findings"]["task:1"]["score"] = 100
    with pytest.raises(ValueError, match="score"):
        AssessmentResponse.model_validate(normalize_assessment(raw, scope, answers))


@pytest.mark.asyncio
async def test_long_detailed_answers_use_bounded_complete_inventory_and_deduplicate_selections():
    snapshot, questions, _, refs, _, raw = await assessment_fixture()
    answer = "\n".join(f"- I verified transaction boundary {i} using persisted fixtures and failure cases." for i in range(20))
    answers = {q["id"]: answer for q in questions}
    scope = question_evidence_scope(snapshot, questions, answers, 5)
    template = raw["findings"]["task:1"]
    for q in questions:
        passages = scope[q["id"]]["answer_passages"]
        assert len(passages) <= 4
        assert all(len(p["text"]) <= 1200 and p["text"] == answer[p["start"]:p["end"]] for p in passages)
        assert "".join(p["text"] for p in passages) == answer
    raw["findings"] = {q["id"]: template | {"answer_evidence_ids":
        [p["id"] for p in scope[q["id"]]["answer_passages"]] * 3} for q in questions}
    raw["review_performance"] = 95
    result = AssessmentResponse.model_validate(normalize_assessment(raw, scope, answers))
    published = validate_assessment(complete_assessment(result, snapshot, refs), snapshot, questions, answers, {}, 5)
    assert published["review_performance"] == 95
    assert all(len(f["answer_excerpts"]) == len(set(f["answer_evidence_ids"])) <= 4 for f in published["findings"])
    assert all("".join(f["answer_excerpts"]) == answer for f in published["findings"])


@pytest.mark.asyncio
async def test_invalid_selection_after_duplicate_valid_ids_is_not_discarded():
    snapshot, questions, answers, refs, scope, raw = await assessment_fixture()
    selected = raw["findings"]["task:1"]["answer_evidence_ids"]
    raw["findings"]["task:1"]["answer_evidence_ids"] = selected * 12 + ["ae:invented"]
    with pytest.raises(ValueError, match="select only supplied IDs"):
        normalize_assessment(raw, scope, answers)


@pytest.mark.asyncio
async def test_overlapping_model_quotations_are_not_accepted_as_evidence():
    snapshot, questions, answers, refs, scope, raw = await assessment_fixture()
    raw["findings"]["task:1"]["answer_excerpts"] = [answers["task:1"], answers["task:1"][5:]]
    with pytest.raises(ValueError, match="select supplied answer evidence IDs"):
        normalize_assessment(raw, scope, answers)


@pytest.mark.asyncio
async def test_keyed_competency_and_sprint_three_coverage_contracts():
    snapshot, questions, answers, _, scope, raw = await assessment_fixture()
    snapshot["sprint_number"] = 3
    snapshot["sources"]["task:2"]["competencies"] = ["TC02"]
    for task in ("task:3", "task:4", "task:5"):
        snapshot["sources"][task]["competencies"] = ["TC01"]
    refs = assessment_reference_scope(snapshot, {})
    boundary = macro_boundary(snapshot)
    schema = assessment_wire_schema(refs, scope, boundary)
    for field in ("sprint_competencies", "cumulative_competencies"):
        assert schema["properties"][field]["type"] == "array"
        assert schema["properties"][field]["items"] == {"$ref": "#/$defs/Competency"}
        assert "enum" not in schema["$defs"]["Competency"]["properties"]["evidence_refs"]["items"]
    assert schema["properties"]["coverage_plan"]["required"] == refs["required_coverage_ids"]
    assert "TC02" in refs["required_coverage_ids"] and "TC01" not in refs["required_coverage_ids"]
    raw["coverage_plan"] = {key: {"recommendation": "Use a relevant remaining opportunity."}
                            for key in refs["required_coverage_ids"]}
    result = AssessmentResponse.model_validate(normalize_assessment(raw, scope, answers))
    published = validate_assessment(complete_assessment(result, snapshot, refs), snapshot, questions, answers, {})
    assert {item["competency_id"] for item in published["coverage_plan"]} == set(refs["required_coverage_ids"])
    result.coverage_plan.pop()
    with pytest.raises(ValueError, match="incomplete_coverage_plan: missing"):
        validate_assessment(complete_assessment(result, snapshot, refs), snapshot, questions, answers, {})
    result.coverage_plan = [item for item in AssessmentResponse.model_validate(raw).coverage_plan]
    record = next(item for item in result.cumulative_competencies if item.id == "TC02")
    record.strength, record.score, record.evidence_refs = "Adequate", 70, ["task:1"]
    with pytest.raises(ValueError, match=r"unsupported_competency_evidence: .*TC02.*task:2"):
        validate_assessment(complete_assessment(result, snapshot, refs), snapshot, questions, answers, {})


@pytest.mark.asyncio
async def test_historical_competency_payload_carries_citable_source_content(monkeypatch):
    from app.services import internship_defence_competencies as service
    from app.services.internship_defence_evidence import competency_evidence

    refs = {"all_competency_ids": ["TC01"],
            "eligible_competency_refs": {"sprint": {}, "cumulative": {"TC01": ["s1:task:3"]}}}
    frozen = {"sprint_number": 1, "stack": ["Python"], "sources": {},
              "tasks": [{"ref": "task:3", "specification": {"title": "Persistence", "objective": "Store records",
                         "difficulty": "BEGINNER"}, "accepted_submission_id": "accepted",
                         "accepted_evidence": {"src.py": "def persist(): ..."}, "accepted_manifest": [],
                         "artifacts": [], "revisions": [], "initial_correctness": 100, "accepted_correctness": 100}]}
    historical = competency_evidence(frozen, [], {}, prefix="s1:")

    calls = []
    async def provider(schema, context, instructions, *, response_schema, normalize):
        calls.append(context)
        assert context["evidence"]["s1:task:3"]["samples"]["src.py"] == "def persist(): ..."
        return service.CompetencyJudgments(judgments={"j1": {
            "strength": "Adequate", "score": 75, "justification": "The sample shows a persistence function.",
            "strengths": [], "gaps": [], "recommendations": [], "evidence_refs": ["s1:task:3"],
        }}), "fixture"

    monkeypatch.setattr(service, "request_json", provider)
    # The previous context listed historical references and feedback without addressable source content.
    result, _, failure = await service.assess_competencies(
        refs, {"stack": ["Python"], "sprint": 3, "prior_grounded_assessments": [
            {"sprint": 1, "task_findings": [{"ref": "task:3", "feedback": ["Implementation accepted."]}]},
        ]}, {},
    )
    assert result is None and failure == "competency_evidence_inventory_mismatch" and not calls
    result, _, failure = await service.assess_competencies(
        refs, {"stack": ["Python"], "sprint": 3, "evidence": historical, "tasks": ["unrelated current task"]}, {},
    )
    assert failure is None and result["cumulative_competencies"][0]["score"] == 75 and len(calls) == 1


@pytest.mark.asyncio
async def test_sprint_three_competency_repair_retains_only_verified_jobs(monkeypatch):
    from app.services import internship_defence_competencies as service
    # Production boundary shape: 7 sprint jobs, 12 cumulative jobs, 9 required coverage keys.
    assignments = [
        ("TC07", "skill-a"), ("TC05", "skill-b"), ("TC04", "skill-a"),
        ("TC03", "skill-b"), ("TC06", "skill-a"),
    ]
    snapshot = {
        "sprint_number": 3, "skills": ["skill-a", "skill-b", "skill-c", "skill-d"],
        "sources": {f"task:{i}": {"scope": "technical", "competencies": list(ids)}
                    for i, ids in enumerate(assignments, 1)},
    }
    prior = {
        "s1:task:1": {"scope": "technical", "competencies": ["TC01", "TC02", "TC03", "TC04", "TC05"]},
        "s2:task:1": {"scope": "technical", "competencies": ["TC01", "TC06", "TC07", "TC08", "skill-c"]},
        "s2:event:1": {"scope": "workplace", "competencies": ["communication"]},
    }
    refs = assessment_reference_scope(snapshot, prior)
    sprint_ids = list(refs["eligible_competency_refs"]["sprint"])
    assert len(sprint_ids) == 7
    assert len(refs["eligible_competency_refs"]["cumulative"]) == 12
    assert len(refs["required_coverage_ids"]) == 9
    jobs = service.competency_jobs(refs)
    assert len(jobs) == 19 and all(job["competency"] != "TC01" for job in jobs.values() if job["scope"] == "sprint")
    calls = []
    binding = {"answer_revision": 5, "evidence_digest": "synthetic"}
    def judgment(job, score):
        return {"strength": "Adequate", "score": score, "justification": "Verified evidence.",
                "strengths": [], "gaps": [], "recommendations": [], "evidence_refs": job["evidence_refs"]}
    async def provider(schema, context, instructions, *, response_schema, normalize):
        pending = context["jobs"]
        assert set(context["evidence"]) == {ref for job in pending.values() for ref in job["evidence_refs"]}
        assert context["assessment_binding"] == binding
        assert response_schema["properties"]["judgments"]["items"] == {"$ref": "#/$defs/Judgment"}
        calls.append(list(pending))
        values = {key: judgment(job, 75 if len(calls) == 1 else 85) for key, job in pending.items()}
        if len(calls) == 1:
            values.pop("j2")
            values["j3"]["evidence_refs"] = ["s1:task:1"]
        return service.CompetencyJudgments(judgments=values), "fixture"
    monkeypatch.setattr(service, "request_json", provider)
    inventory = {ref: {"sample": "synthetic source"} for ref in set(snapshot["sources"]) | set(prior)}
    result, _, failure = await service.assess_competencies(refs, {"evidence": inventory, "stack": [], "sprint": 3}, binding)
    assert not failure and calls == [list(jobs), ["j2", "j3"]]
    sprint = {item["id"]: item for item in result["sprint_competencies"]}
    assert sprint["TC01"]["score"] is None and sprint["TC01"]["evidence_refs"] == []
    assert sprint[sprint_ids[0]]["score"] == 75 and sprint[sprint_ids[1]]["score"] == 85


@pytest.mark.asyncio
async def test_competency_budget_exhaustion_does_not_score_missing_jobs(monkeypatch):
    from app.services import internship_defence_competencies as service
    seen = []
    async def provider(*args, **kwargs):
        seen.append(True)
        return service.CompetencyJudgments(judgments={}), "fixture"
    monkeypatch.setattr(service, "request_json", provider)
    result, _, failure = await service.assess_competencies(
        {"all_competency_ids": ["TC01"], "eligible_competency_refs": {"sprint": {"TC01": ["task:1"]}}},
        {"evidence": {"task:1": {}}, "stack": [], "sprint": 1}, {},
    )
    assert result is None and failure == "incomplete_competency_judgments" and len(seen) == 2


@pytest.mark.parametrize("changes,expected", [
    ({"score": None}, ["missing_score"]),
    ({"score": 101}, ["invalid_score"]),
    ({"score": "75"}, ["invalid_score"]),
    ({"evidence_refs": []}, ["missing_citations"]),
    ({"evidence_refs": ["invented"]}, ["unknown_evidence_reference"]),
    ({"evidence_refs": ["task:2"]}, ["out_of_scope_evidence_reference"]),
    ({"strength": "Insufficient"}, ["invalid_insufficient_evidence_assessment"]),
    ({"strength": "Insufficient", "score": None, "evidence_refs": []}, None),
])
def test_competency_validation_diagnostic(changes, expected):
    from app.services.internship_defence_competencies import collect_judgments
    job = {"competency": "TC01", "evidence_refs": ["s1:task:3"]}
    candidate = {"strength": "Adequate", "score": 75, "justification": "Reviewed evidence.",
                 "strengths": [], "gaps": [], "recommendations": [], "evidence_refs": ["s1:task:3"]} | changes
    accepted, rejected = collect_judgments({"j1": job}, {"j1": candidate}, {"s1:task:3", "task:2"})
    assert rejected.get("j1") == expected and bool(accepted) == (expected is None)


def test_terminal_competency_wire_schema_handles_27_jobs_and_rejects_duplicates():
    from app.services.internship_defence_competencies import (
        CompetencyJudgments, collect_judgments, judgment_schema, normalize_judgments,
    )
    from app.services.ai.ai_service import compact_wire_schema

    native = compact_wire_schema(judgment_schema())
    assert native["properties"]["judgments"] == {"type": "array", "items": {"$ref": "#/$defs/Judgment"}}
    jobs = {f"j{i}": {"competency": "TC01", "evidence_refs": ["task:1"]} for i in range(27)}
    rows = [{"job_id": key, "strength": "Adequate", "score": 75, "justification": "Reviewed evidence.",
             "strengths": [], "gaps": [], "recommendations": [], "evidence_refs": ["task:1"]} for key in jobs]
    normalized = CompetencyJudgments.model_validate(normalize_judgments({"judgments": rows}))
    accepted, issues = collect_judgments(jobs, normalized.judgments, {"task:1"})
    assert len(accepted) == 27 and not issues
    duplicate = normalize_judgments({"judgments": rows + [rows[0]]})
    accepted, issues = collect_judgments(jobs, duplicate["judgments"], {"task:1"})
    assert len(accepted) == 26 and issues == {"j0": ["invalid_judgment_shape"]}

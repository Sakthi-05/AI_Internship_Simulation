"""Exercise blueprint publication through the authoritative five-role Phase 1 API."""

import asyncio
import json
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.services import baseline_generation, baseline_lifecycle, internship_blueprint, internship_task_generation
from app.services.baseline_allocation import allocate_calibrated
from app.services.baseline_handoff import require_internship_eligibility
from app.services.ai.ai_service import GeminiAuthenticationError
from app.services.internship_artifacts import (
    ArtifactEvidence, MissingArtifactDependency, resolve_dependencies,
)
from app.models import InternshipBlueprint, InternshipTaskSpec, InternshipWorkspace
from app.models.internship_timing import InternshipAIRequest
from app.models.internship_task import InternshipTaskOperation
from app.api.routes import internships
from app.services import internship_blueprint_lifecycle
from app.services.internship_framework import Dependency
from app.services.internship_progression import EvaluationResult, FinalizedSprintReview, apply_evaluation, apply_sprint_review
from app.services.internship_tasks import TaskCorrectionAuthorization, evaluation_context, generate_current
from app.services.simulation_capabilities import PERSONALIZED_ASSESSMENT, PERSONALIZED_SCORING
from app.services.technology_catalogue import ANALYTICS
from test_baseline_generation import Provider
from test_phase1_baseline_e2e import BASE, finalize_profile
from test_technical_onboarding import account, api, checked, postgres


class BlueprintProvider:
    model = "controlled-provider"

    def __init__(self, sessions):
        self.sessions = sessions
        self.calls = []
        self.fail_authentication = False
        self.reject_verification = False
        self.invalid_skill_placement = None
        self.bad_first_placement = False
        self.assert_no_transactions = True
        self.generation_gate = None

    async def generate_json(self, prompt, system_prompt):
        if self.assert_no_transactions:
            assert not any(session.in_transaction() for session in self.sessions)
        request = json.loads(prompt)
        self.calls.append(request)
        if self.fail_authentication:
            raise GeminiAuthenticationError("unsanitized provider detail")
        if "blueprint" in request or "task" in request:
            verdict = "INCONCLUSIVE" if self.reject_verification else "APPROVED"
            return {
                "verdict": verdict,
                "feasibility": "INCONCLUSIVE" if self.reject_verification else "FEASIBLE",
                "findings": [
                    {"criterion": criterion, "verdict": verdict, "severity": "none",
                     "reference": "Project", "issue": "No issue",
                     "correction": "Use bundled examples for the bookings module."
                     if self.reject_verification else "No correction"}
                    for criterion in request["criteria"]
                ],
            }
        context = request["context"]
        if request.get("alternative_to") and self.generation_gate:
            entered, release = self.generation_gate
            entered.set()
            assert release.wait(10)
        assert not {"student_id", "email", "result"} & context.keys()
        if "slot" in context:
            slot = context["slot"]
            fmt = context["submission_formats"][0]
            corrected = context.get("authorized_correction") is not None
            return {
                "title": "Prepare the local project", "workplace_context": "The team needs a reproducible foundation.",
                "objective": slot["objective"], "requirements": [{"id": "r1", "description": slot["technical_outcome"]}],
                "deliverable": "Include the foundation evidence.", "implementation_outcomes": [slot["technical_outcome"]],
                "constraints": ["Use the bundled fixture" if corrected else "Use local resources"] + (
                    ["Document a cross-layer consistency check"] if context["difficulty"] == "ADVANCED"
                    else ["Follow the provided initial setup checklist"]
                ),
                "prerequisites": [], "dependency_version_ids": context["dependency_version_ids"],
                "skill_ids": context["plan"]["skill_ids"], "competency_ids": context["plan"]["competency_ids"],
                "technology_ids": context["technology_ids"], "artifact_categories": slot["artifact_categories"],
                "difficulty": context["difficulty"], "expected_hours": context["hours_by_format"][fmt], "submission_format": fmt,
                "criteria": [{
                    "id": "c1", "classification": "mandatory", "description": "Provide reproducible project setup.",
                    "expected_evidence": "Instructions and the identified project structure", "requirement_id": "r1", "skill_id": None,
                }, {
                    "id": "c2", "classification": "improvement", "description": "Document one setup troubleshooting step.",
                    "expected_evidence": "A troubleshooting note", "requirement_id": "r1", "skill_id": None,
                }],
                "evaluation_guidance": "Private review context", "clarification_boundaries": "Only local resources are needed.",
            }
        role = context["role"]
        slots = [
            {
                "slot_id": slot["id"], "context": slot["technical_outcome"],
                "skill_ids": [
                    skill for skill, ids in context["fixed_skill_opportunities"].items() if slot["id"] in ids
                ],
                "competency_ids": slot["competencies"], "artifact_categories": slot["artifact_categories"],
                "depends_on_slot_ids": [dep["slot_id"] for dep in slot["dependencies"]],
            }
            for sprint in role["sprints"] for slot in sprint["slots"]
        ]
        if self.invalid_skill_placement:
            assert request["correction"]["detail"] == self.invalid_skill_placement
            self.invalid_skill_placement = None
        elif self.bad_first_placement and len(self.calls) == 1:
            target = next(slot for slot in slots if any(
                allowed and slot["slot_id"] not in allowed for allowed in context["fixed_skill_opportunities"].values()
            ))
            skill_id, allowed = next((key, ids) for key, ids in context["fixed_skill_opportunities"].items()
                                     if ids and target["slot_id"] not in ids)
            target["skill_ids"].append(skill_id)
            self.invalid_skill_placement = {
                "slot_id": target["slot_id"], "skill_id": skill_id, "permitted_slot_ids": allowed,
                "rule": "Use only the skill IDs in this slot's allowed_skill_ids.",
            }
        return {
            "title": "Library reservations" if not request["alternative_to"] else "Workshop bookings",
            "workplace_context": "Simulated community organization",
            "scenario": ("Coordinate capacity for community events." if not request["alternative_to"]
                         else "Track student registrations and equipment availability for workshop instructors."),
            "problem_statement": ("Staff need to reconcile room capacity before confirming a booking."
                                  if not request["alternative_to"] else "Instructors cannot reconcile waitlists with workshop equipment."),
            "business_domain": "Community facility scheduling" if not request["alternative_to"] else "Workshop operations",
            "entities": (["Rooms host bookings", "Bookings associate attendees with a room"]
                         if not request["alternative_to"] else ["Workshops reserve equipment", "Registrations join attendees to workshops"]),
            "workflows": (["Staff check room capacity", "Staff confirm a room booking"]
                          if not request["alternative_to"] else ["Instructors assign equipment", "Instructors promote waitlisted registrations"]),
            "business_rules": ["Confirm an allocation only if sufficient capacity remains."],
            "stakeholders": ["Community staff"],
            "objectives": ["Track local availability"],
            "functional_requirements": ["Record bookings from synthetic examples"],
            "nonfunctional_requirements": ["Build reproducibly"],
            "scope_boundaries": ["Single office"] if context["initial_difficulty"] != "ADVANCED" else [
                "Single office with independently testable integration layers",
            ],
            "out_of_scope": ["External deployment"],
            "modules": ["Availability"],
            "technology_ids": [choice["technology_id"] for choice in context["technology_assignments"]],
            "milestones": [
                {"sprint_number": sprint["number"], "description": objective, "deliverables": [deliverable]}
                for sprint, (objective, deliverable) in zip(role["sprints"], (
                    ("Define room and booking fixtures", "Room capacity fixture"),
                    ("Reject overlaps and record booking decisions", "Booking rule evidence"),
                    ("Connect booking confirmations to room availability", "Booking confirmation evidence"),
                    ("Review staff handoff and capacity boundary cases", "Booking handoff notes"),
                ), strict=True)
            ],
            "slots": slots,
            "resources": {
                "development_environment": "local",
                "dataset_strategy": "synthetic" if role["role_id"] == ANALYTICS else "none",
                "assumptions": ["Use local examples"],
            },
            "feasibility_notes": ["The project is local"],
        }


@pytest.mark.skipif(os.getenv("LIVE_INTERNSHIP_GEMINI") != "1", reason="Requires an explicit live Gemini run")
def test_live_gemini_backend_developer_workspace(api, postgres, monkeypatch):
    client, _ = api
    headers, _ = account(client)
    finalize_profile(client, headers, "backend_developer", "python_backend")
    assert internship_blueprint.get_ai_service().provider_name == "gemini"
    monkeypatch.setattr(baseline_generation, "get_ai_service", Provider)
    baseline = checked(client.post(BASE + "/prepare", headers=headers))
    assessment = BASE + "/" + baseline["id"]
    questions = checked(client.post(assessment + "/start", headers=headers))["questions"]
    advanced = [question for question in questions if question["complexity"] == "ANALYTICAL"]
    selected = [question for question in questions if question["complexity"] != "ANALYTICAL"]
    selected += advanced[:(3 * len(advanced) - 1) // 5]
    for question in selected:
        checked(client.put(assessment + "/answers/" + question["id"], headers=headers,
                           json={"option_id": "A", "expected_saved_at": None}))
    assert checked(client.post(assessment + "/submit", headers=headers))["score"]["initial_difficulty"] == "INTERMEDIATE"
    base = "/api/internships-v2"

    def report_transports(kind, predicate):
        with Session(postgres) as db:
            requests = db.scalars(select(InternshipAIRequest).where(predicate).order_by(InternshipAIRequest.started_at))
            print(kind, [(item.operation, item.http_status, item.outcome, item.latency_ms) for item in requests])

    candidate = checked(client.post(base + "/blueprints/prepare", headers=headers))
    report_transports("Blueprint provider calls", InternshipAIRequest.reference_id == UUID(candidate["id"]))
    assert candidate["status"] == "verified", candidate["failure_code"]
    workspace = checked(client.post(base + "/blueprints/" + candidate["id"] + "/confirm", headers=headers))
    assert workspace["initial_difficulty"] == "INTERMEDIATE"
    assert {item["technology_id"] for item in workspace["locked_stack"]} == {"python", "fastapi", "postgresql"}
    report_transports("Assignment provider calls", InternshipAIRequest.workspace_id == UUID(workspace["id"]))
    task_path = base + "/workspaces/" + workspace["id"] + "/task"
    assignment = checked(client.get(task_path, headers=headers))
    assert assignment["status"] == "available", assignment["failure_code"]
    assert assignment["task"]["difficulty"] == "INTERMEDIATE"
    started = checked(client.post(task_path + "/" + assignment["task_id"] + "/start", headers=headers))
    assert started["status"] == "started"


def test_blueprint_and_task_resume_only_independent_review(api, postgres, monkeypatch):
    client, sessions = api
    student, _ = account(client)
    outsider, _ = account(client)
    finalize_profile(client, student, "backend_developer", "python_backend")
    monkeypatch.setattr(baseline_generation, "get_ai_service", Provider)
    baseline = checked(client.post(BASE + "/prepare", headers=student))
    assessment = BASE + "/" + baseline["id"]
    checked(client.post(assessment + "/start", headers=student))
    checked(client.post(assessment + "/submit", headers=student))

    def recovering_provider(content_key):
        provider = BlueprintProvider(sessions)
        generate = provider.generate_json
        reviews = []

        async def respond(prompt, system_prompt):
            proposal = await generate(prompt, system_prompt)
            request = provider.calls[-1]
            if content_key in request:
                reviews.append(request[content_key])
                if len(reviews) == 1:
                    raise httpx.ReadTimeout("synthetic provider failure")
                assert request[content_key] == reviews[0]
            return proposal

        monkeypatch.setattr(provider, "generate_json", respond)
        return provider

    blueprint_provider = recovering_provider("blueprint")
    task_provider = recovering_provider("task")
    task_provider.assert_no_transactions = False
    monkeypatch.setattr(internship_blueprint, "get_ai_service", lambda: blueprint_provider)
    monkeypatch.setattr(internship_task_generation, "get_ai_service", lambda: task_provider)
    base = "/api/internships-v2"
    candidate = checked(client.post(base + "/blueprints/prepare", headers=student))
    path = base + "/blueprints/" + candidate["id"]
    assert candidate["status"] == "failed" and candidate["blueprint"] is None
    assert candidate["failure_code"] == "provider_timeout"
    checked(client.post(path + "/retry", headers=outsider), 404)
    checked(client.post(path + "/confirm", headers=student), 409)
    with Session(postgres) as db:
        row = db.get(InternshipBlueprint, UUID(candidate["id"]))
        assert row.content is None and row.generation_metadata[-1]["checkpoint"]["proposal"]
    candidate = checked(client.post(path + "/retry", headers=student))
    assert candidate["status"] == "verified"
    assert len(blueprint_provider.calls) == 3
    workspace = checked(client.post(path + "/confirm", headers=student))
    task_path = base + "/workspaces/" + workspace["id"] + "/task"
    failed = checked(client.get(task_path, headers=student))
    assert failed["status"] == "generation_failed" and failed["task"] is None and failed["task_id"] is None
    checked(client.post(task_path + "/retry", headers=outsider), 404)
    with Session(postgres) as db:
        operation = db.scalar(select(InternshipTaskOperation).where(
            InternshipTaskOperation.slot_id == UUID(failed["slot_id"]),
        ))
        assert operation.attempts[-1]["checkpoint"]["proposal"]
        assert db.scalar(select(InternshipTaskSpec).where(InternshipTaskSpec.slot_id == UUID(failed["slot_id"]))) is None
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda _: checked(client.post(task_path + "/retry", headers=student)), range(2)))
    published = checked(client.get(task_path, headers=student))
    assert published["status"] == "available" and published["slot_id"] == failed["slot_id"]
    assert len(task_provider.calls) == 3
    assert checked(client.post(task_path + "/retry", headers=student)) == published


@pytest.mark.parametrize("role", [
    "frontend_developer", "backend_developer", "full_stack_developer", "data_analyst", "mobile_app_developer",
])
def test_verified_blueprint_publication(api, postgres, role, monkeypatch):
    client, sessions = api
    student, student_id = account(client)
    outsider, _ = account(client)
    scope = "/api/internships-v2/blueprints"
    checked(client.post(scope + "/prepare", headers=student), 409)
    finalize_profile(client, student, role)
    monkeypatch.setattr(baseline_generation, "get_ai_service", Provider)
    baseline = checked(client.post(BASE + "/prepare", headers=student))
    active_baseline = checked(client.post(BASE + "/" + baseline["id"] + "/start", headers=student))
    checked(client.post(scope + "/prepare", headers=student), 409)
    expected_difficulty = {"full_stack_developer": "ADVANCED", "backend_developer": "INTERMEDIATE"}.get(role, "BEGINNER")
    if expected_difficulty != "BEGINNER":
        advanced = [question for question in active_baseline["questions"] if question["complexity"] == "ANALYTICAL"]
        omit = {question["id"] for question in advanced[(3 * len(advanced) - 1) // 5:]} if expected_difficulty == "INTERMEDIATE" else set()
        for question in active_baseline["questions"]:
            if question["id"] in omit:
                continue
            checked(client.put(BASE + "/" + baseline["id"] + "/answers/" + question["id"], headers=student,
                               json={"option_id": "A", "expected_saved_at": None}))
    result = checked(client.post(BASE + "/" + baseline["id"] + "/submit", headers=student))
    assert result["score"]["initial_difficulty"] == expected_difficulty
    provider = BlueprintProvider(sessions)
    provider.bad_first_placement = role == "full_stack_developer"
    monkeypatch.setattr(internship_blueprint, "get_ai_service", lambda: provider)
    task_provider = BlueprintProvider(sessions)
    monkeypatch.setattr(internship_task_generation, "get_ai_service", lambda: task_provider)
    if role == "frontend_developer":
        provider.fail_authentication = True
        failed = checked(client.post(scope + "/prepare", headers=student))
        assert failed["status"] == "failed"
        assert failed["failure_code"] == "provider_authentication_failed"
        assert failed["blueprint"] is None and len(provider.calls) == 1
        checked(client.post(scope + "/" + failed["id"] + "/confirm", headers=student), 409)
        provider.fail_authentication = False
        provider.reject_verification = True
        rejected = checked(client.post(scope + "/" + failed["id"] + "/retry", headers=student))
        assert rejected["status"] == "failed"
        assert rejected["failure_code"] == "verification_inconclusive"
        assert rejected["blueprint"] is None and len(provider.calls) == 7
        correction = provider.calls[3]["correction"]
        assert "resources" in correction["rejected_criteria"]
        assert correction["rejected_candidate"] == provider.calls[2]["blueprint"]
        assert {"criterion": "resources", "reference": "Project",
                "correction": "Use bundled examples for the bookings module."} in correction["reviewer_corrections"]
        for first_sprint, corrected_sprint in zip(
            provider.calls[1]["context"]["role"]["sprints"], provider.calls[3]["context"]["role"]["sprints"], strict=True,
        ):
            assert first_sprint == corrected_sprint
        provider.reject_verification = False
        provider.calls.clear()
        candidate = checked(client.post(scope + "/" + failed["id"] + "/retry", headers=student))
        assert candidate["id"] == failed["id"]
    else:
        candidate = checked(client.post(scope + "/prepare", headers=student))
    assert candidate["status"] == "verified" and len(candidate["blueprint"]["slots"]) == 20
    assert all(milestone["deliverables"] for milestone in candidate["blueprint"]["milestones"])
    context = provider.calls[0]["context"]
    assert context["role"]["role_id"] == role
    assert [len(sprint["slots"]) for sprint in context["role"]["sprints"]] == [5, 5, 5, 5]
    assert set(candidate["blueprint"]["technology_ids"]) == {
        item["technology_id"] for item in context["technology_assignments"]
    }
    for spec, slot in zip(candidate["blueprint"]["slots"],
                          (slot for sprint in context["role"]["sprints"] for slot in sprint["slots"]), strict=True):
        assert spec["slot_id"] == slot["id"]
        assert set(spec["competency_ids"]) == set(slot["competencies"])
        assert set(spec["artifact_categories"]) == set(slot["artifact_categories"])
        assert set(spec["depends_on_slot_ids"]) == {item["slot_id"] for item in slot["dependencies"]}
    assert "project_identity" in provider.calls[-1]["criteria"]
    expected_provider_calls = 3 if role == "full_stack_developer" else 2
    assert len(provider.calls) == expected_provider_calls
    assert "blueprint" not in provider.calls[0] and "blueprint" in provider.calls[-1]
    performance = provider.calls[0]["context"]["baseline_performance"]
    assert performance["scoring_version"] == "3.0.0" and performance["skill_observations"]
    assert all(skill["self_rating"] is not None for skill in provider.calls[0]["context"]["skills"])
    assert "verification_metadata" not in candidate
    path = scope + "/" + candidate["id"]
    checked(client.get(path, headers=outsider), 404)
    assert checked(client.get(path, headers=student)) == candidate
    assert checked(client.post(scope + "/prepare", headers=student)) == candidate
    assert len(provider.calls) == expected_provider_calls
    if role == "frontend_developer":
        provider.fail_authentication = True
        failed_alt = checked(client.post(path + "/alternative", headers=student))
        assert failed_alt["status"] == "failed" and failed_alt["retryable"] and failed_alt["failure_kind"] == "provider"
        assert checked(client.get(path, headers=student)) == candidate
        provider.fail_authentication = False
        retry_path = scope + "/" + failed_alt["id"] + "/retry"
        entered, release = Event(), Event()
        provider.generation_gate = (entered, release)
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(client.post, retry_path, headers=student)
            try:
                assert entered.wait(10)
                assert checked(client.post(retry_path, headers=student))["status"] == "generating"
                assert checked(client.get(path, headers=student)) == candidate
            finally:
                release.set()
            alternative = checked(pending.result(timeout=10))
        provider.generation_gate = None
        assert alternative["id"] == failed_alt["id"]
        assert alternative["original_id"] == candidate["id"]
        assert alternative["blueprint"]["title"] != candidate["blueprint"]["title"]
        assert checked(client.post(path + "/alternative", headers=student)) == alternative
        assert len(provider.calls) == 5
    assert checked(client.get("/api/simulations/mine", headers=student)) == []
    api_base = "/api/internships-v2"
    assert checked(client.get(api_base + "/history", headers=student)) == []
    checked(client.post(path + "/confirm", headers=outsider), 404)
    if role == "data_analyst":
        task_provider.reject_verification = True
    if role == "frontend_developer":
        task_provider.fail_authentication = True
        task_provider.assert_no_transactions = False
        with ThreadPoolExecutor(max_workers=2) as pool:
            first, second = list(pool.map(lambda _: checked(client.post(path + "/confirm", headers=student)), range(2)))
        assert first["id"] == second["id"]
        checked(client.post(scope + "/" + alternative["id"] + "/confirm", headers=student), 409)
        workspace = first
    else:
        workspace = checked(client.post(path + "/confirm", headers=student))
    assert workspace["initial_difficulty"] == expected_difficulty
    assert {item["technology_id"] for item in workspace["locked_stack"]} == set(candidate["blueprint"]["technology_ids"])
    assert [sprint["status"] for sprint in workspace["sprints"]] == ["active", "locked", "locked", "locked"]
    assert [slot["status"] for sprint in workspace["sprints"] for slot in sprint["slots"]][1:] == ["locked"] * 19
    workspace_path = api_base + "/workspaces/" + workspace["id"]
    task_path = workspace_path + "/task"
    task = checked(client.get(task_path, headers=student))
    if role == "frontend_developer":
        assert task["status"] == "generation_failed" and task["failure_code"] == "provider_authentication_failed"
        task_provider.fail_authentication = False
        task_provider.assert_no_transactions = True
        task = checked(client.post(task_path + "/retry", headers=student))
        assert len(task_provider.calls) == 3
    elif role == "data_analyst":
        assert task["status"] == "generation_failed" and task["failure_code"] == "verification_rejected"
        assert task["task"] is None and len(task_provider.calls) == 6
        first_correction = task_provider.calls[2]["correction"]
        assert first_correction["code"] == "verification_rejected"
        assert first_correction["rejected_task"] == task_provider.calls[1]["task"]
        assert first_correction["findings"][0]["criterion"] == internship_task_generation.CRITERIA[0]
        assert first_correction["findings"][0]["correction"] == "Use bundled examples for the bookings module."
        assert task_provider.calls[2]["context"] == task_provider.calls[0]["context"]
        task_provider.reject_verification = False
        task = checked(client.post(task_path + "/retry", headers=student))
        assert len(task_provider.calls) == 8
    else:
        assert len(task_provider.calls) == 2
    assert task["status"] == "available" and task["task"]["difficulty"] == expected_difficulty
    if role == "backend_developer":
        context = task_provider.calls[0]["context"]
        from app.schemas.internship_task import GeneratedTask
        proposal = GeneratedTask.model_validate(task["task"] | {"evaluation_guidance": "Inspect the submitted source."})
        for filename in ("project.db", "runtime.LOG"):
            invalid = proposal.model_copy(update={"deliverable": f"Include {filename} in the submission."})
            with pytest.raises(internship_task_generation.TaskConstraintError) as error:
                internship_task_generation.validate_task(context, invalid)
            assert error.value.field == "deliverable"
        alternative = proposal.model_copy(update={"deliverable": "Submit schema.sql and a synthetic fixtures.csv."})
        internship_task_generation.validate_task(context, alternative)
        unsupported_provider = BlueprintProvider([])
        original_response = unsupported_provider.generate_json

        async def repeats_unsupported_deliverable(prompt, system_prompt):
            generated = await original_response(prompt, system_prompt)
            generated["deliverable"] = "Submit project.db."
            return generated

        monkeypatch.setattr(unsupported_provider, "generate_json", repeats_unsupported_deliverable)
        with monkeypatch.context() as isolated:
            isolated.setattr(internship_task_generation, "get_ai_service", lambda: unsupported_provider)
            with pytest.raises(internship_task_generation.TaskGenerationFailure) as error:
                asyncio.run(internship_task_generation.generate_verified_task(context))
        assert error.value.code == "invalid_task"
        assert len(unsupported_provider.calls) == internship_task_generation.MAX_CYCLES == 3
        assert all(not attempt["verification_attempted"] for attempt in error.value.attempts)
        assert unsupported_provider.calls[1]["correction"]["field"] == "deliverable"
        replay = BlueprintProvider([])
        respond = replay.generate_json

        async def incorrect_reference_then_correct(prompt, system_prompt):
            proposal = await respond(prompt, system_prompt)
            if len(replay.calls) == 1:
                proposal["technology_ids"] = ["incorrect-technology"]
            return proposal

        monkeypatch.setattr(replay, "generate_json", incorrect_reference_then_correct)
        with monkeypatch.context() as isolated:
            isolated.setattr(internship_task_generation, "get_ai_service", lambda: replay)
            verified = asyncio.run(internship_task_generation.generate_verified_task(context))
        feedback = replay.calls[1]["correction"]
        assert feedback["stage"] == "deterministic_validation"
        assert feedback["field"] == "technology_ids"
        assert feedback["expected"] == context["technology_ids"]
        assert feedback["rejected_task"]["technology_ids"] == ["incorrect-technology"]
        assert replay.calls[1]["context"] == context
        assert [attempt["result"] for attempt in verified.attempts] == ["invalid_task", "approved"]
        replay.calls.clear()

        async def incomplete_review_then_correct(prompt, system_prompt):
            proposal = await respond(prompt, system_prompt)
            if len(replay.calls) == 2:
                findings = proposal["findings"]
                findings[-2]["criterion"] = findings[0]["criterion"]
                findings[-1]["criterion"] = "unknown fixture criterion"
            return proposal

        monkeypatch.setattr(replay, "generate_json", incomplete_review_then_correct)
        with monkeypatch.context() as isolated:
            isolated.setattr(internship_task_generation, "get_ai_service", lambda: replay)
            verified = asyncio.run(internship_task_generation.generate_verified_task(context))
        assert len(replay.calls) == 3
        incomplete = verified.attempts[0]
        assert incomplete["result"] == "invalid_verification"
        assert incomplete["missing_criteria"] == list(internship_task_generation.CRITERIA[-2:])
        assert incomplete["duplicate_criteria"] == [internship_task_generation.CRITERIA[0]]
        assert incomplete["unknown_criterion_count"] == 1
        assert replay.calls[2]["review_response_feedback"]["missing_criteria"] == incomplete["missing_criteria"]
        assert replay.calls[1]["task"] == replay.calls[2]["task"]
        assert verified.attempts[0]["proposal_digest"] == verified.attempts[1]["proposal_digest"]
        replay.calls.clear()

        async def invalid_twice_then_correct(prompt, system_prompt):
            proposal = await respond(prompt, system_prompt)
            if len(replay.calls) == 2:
                raise internship_task_generation.MalformedAIJSONError("fixture invalid JSON")
            if len(replay.calls) == 3:
                proposal["findings"][0].pop("reference")
            return proposal

        monkeypatch.setattr(replay, "generate_json", invalid_twice_then_correct)
        with monkeypatch.context() as isolated:
            isolated.setattr(internship_task_generation, "get_ai_service", lambda: replay)
            verified = asyncio.run(internship_task_generation.generate_verified_task(context))
        assert [attempt["result"] for attempt in verified.attempts] == ["invalid_verification", "invalid_verification", "approved"]
        assert len(replay.calls) == 4
        assert all(call["task"] == replay.calls[1]["task"] for call in replay.calls[1:])
    if expected_difficulty == "ADVANCED":
        assert "independently testable" in candidate["blueprint"]["scope_boundaries"][0]
        assert "Document a cross-layer consistency check" in task["task"]["constraints"]
    assert "evaluation_guidance" not in task["task"]
    assert checked(client.post(task_path + "/retry", headers=student)) == task
    started = checked(client.post(task_path + "/" + task["task_id"] + "/start", headers=student))
    assert started["status"] == "started" and started["started_at"]
    assert checked(client.post(task_path + "/" + task["task_id"] + "/start", headers=student)) == started
    with Session(postgres) as db:
        handoff = evaluation_context(db, student_id, UUID(workspace["id"]), UUID(task["task_id"]))
        assert handoff.role_id == role and handoff.status == "started" and handoff.applicable_skills
        assert handoff.task.evaluation_guidance == "Private review context"
        assert handoff.task.difficulty == expected_difficulty and handoff.started_at
    if role == "backend_developer":
        original_task = UUID(task["task_id"])
        authorization = TaskCorrectionAuthorization(
            authorization_id=uuid4(), task_id=original_task, issue="Clarify which local fixture is available.",
        )
        with Session(postgres) as db:
            corrected = asyncio.run(generate_current(db, student_id, UUID(workspace["id"]), authorization=authorization))
            assert corrected.version == 2 and corrected.task_id != original_task
            assert corrected.status == "available"
            assert "Use the bundled fixture" in corrected.task["constraints"]
            assert "Use local resources" in db.get(InternshipTaskSpec, original_task).content["constraints"]
        checked(client.post(task_path + "/" + task["task_id"] + "/start", headers=student), 404)
    if role == "frontend_developer":
        workspace_id = UUID(workspace["id"])
        dependency = Dependency(task["framework_slot_id"], "project_readme")
        artifact = ArtifactEvidence(
            category="project_readme", logical_path="README.md", capabilities=["Local setup"],
            requirement_refs=["r1"], content_hash="a" * 64,
        )
        with Session(postgres) as db:
            with pytest.raises(MissingArtifactDependency):
                resolve_dependencies(db, workspace_id, (dependency,))
        # Controlled trusted evaluation fixtures. No student endpoint can register acceptance.
        first_eval = EvaluationResult(
            evaluation_id=uuid4(), submission_version_id=uuid4(), task_id=UUID(task["task_id"]),
            outcome="CONDITIONALLY_APPROVED", criteria={"c1": "passed", "c2": "unmet"},
            next_difficulty="INTERMEDIATE", accepted_artifacts=(artifact,),
        )
        with Session(postgres) as db, db.begin():
            apply_evaluation(db, student_id, workspace_id, first_eval)
            apply_evaluation(db, student_id, workspace_id, first_eval)
            initial = resolve_dependencies(db, workspace_id, (dependency,))[dependency.slot_id]
        first_slot = checked(client.get(workspace_path, headers=student))["sprints"][0]["slots"][0]
        assert first_slot["status"] == "conditional_pass" and len(first_slot["pending_improvements"]) == 1
        second = checked(client.post(task_path + "/prepare", headers=student))
        assert second["sequence"] == 2 and second["task"]["difficulty"] == "INTERMEDIATE"
        assert second["dependencies"][dependency.slot_id][0]["version"] == 1
        second_eval = first_eval.model_copy(update={
            "evaluation_id": uuid4(), "submission_version_id": uuid4(),
            "outcome": "APPROVED", "criteria": {"c1": "passed", "c2": "passed"},
        })
        with Session(postgres) as db, db.begin():
            apply_evaluation(db, student_id, workspace_id, second_eval)
            latest = resolve_dependencies(db, workspace_id, (dependency,))[dependency.slot_id]
            assert initial[0].version == latest[0].version == 1 and initial[0].version_id == latest[0].version_id
            changed = second_eval.model_copy(update={
                "evaluation_id": uuid4(), "submission_version_id": uuid4(),
                "accepted_artifacts": (artifact.model_copy(update={"content_hash": "b" * 64}),),
            })
            apply_evaluation(db, student_id, workspace_id, changed)
            latest = resolve_dependencies(db, workspace_id, (dependency,))[dependency.slot_id]
            assert initial[0].version == 1 and latest[0].version == 2 and initial[0].version_id != latest[0].version_id
        assert checked(client.get(task_path, headers=student))["dependencies"] == second["dependencies"]
        assert checked(client.get(workspace_path + "/artifacts", headers=student))[0]["version"] == 2
        checked(client.get(workspace_path + "/artifacts", headers=outsider), 404)
        for sequence in range(2, 6):
            upcoming = checked(client.post(task_path + "/prepare", headers=student))
            assert upcoming["sequence"] == sequence
            checked(client.post(task_path + "/" + upcoming["task_id"] + "/start", headers=student))
            evidence = ArtifactEvidence(
                category=upcoming["task"]["artifact_categories"][0], logical_path=f"slot-{sequence}",
                capabilities=["Required capability"], requirement_refs=["r1"],
            )
            with Session(postgres) as db, db.begin():
                apply_evaluation(db, student_id, workspace_id, EvaluationResult(
                    evaluation_id=uuid4(), submission_version_id=uuid4(), task_id=UUID(upcoming["task_id"]),
                    outcome="APPROVED", criteria={"c1": "passed", "c2": "passed"},
                    accepted_artifacts=(evidence,), next_difficulty="INTERMEDIATE",
                ))
        review = checked(client.get(workspace_path, headers=student))
        assert review["status"] == "sprint_review"
        assert [item["status"] for item in review["sprints"]] == ["review", "locked", "locked", "locked"]
        assert checked(client.post(task_path + "/prepare", headers=student)) is None
        with Session(postgres) as db, db.begin():
            apply_sprint_review(db, student_id, workspace_id, FinalizedSprintReview(
                review_id=uuid4(), sprint_number=1, next_difficulty="INTERMEDIATE",
            ))
        assert checked(client.post(task_path + "/prepare", headers=student))["sequence"] == 6
    assert checked(client.get(api_base + "/history", headers=student))[0]["id"] == workspace["id"]
    assert checked(client.get(api_base + "/current", headers=student))["id"] == workspace["id"]
    assert checked(client.get(api_base + "/current", headers=outsider)) is None
    checked(client.get(api_base + "/workspaces/" + workspace["id"], headers=outsider), 404)
    checked(client.get(api_base + "/eligibility", headers=student), 409)
    if role == "mobile_app_developer":
        with Session(postgres) as db, db.begin():
            db.get(InternshipWorkspace, UUID(workspace["id"])).status = "paused"
        checked(client.get(api_base + "/eligibility", headers=student), 409)
        checked(client.post(task_path + "/" + task["task_id"] + "/start", headers=student), 409)
        with Session(postgres) as db, db.begin():
            db.get(InternshipWorkspace, UUID(workspace["id"])).status = "discontinued"
        checked(client.get(api_base + "/eligibility", headers=student))
        assert checked(client.get(scope, headers=student)) == []
        fresh = checked(client.post(scope + "/prepare", headers=student))
        assert fresh["id"] != candidate["id"] and fresh["status"] == "verified"
        assert checked(client.post(path + "/confirm", headers=student))["id"] == workspace["id"]
    assert checked(client.get("/api/simulations/mine", headers=student)) == []


def test_superseded_profile_blocks_confirmation(api, monkeypatch):
    client, sessions = api
    student, _ = account(client)
    profile = finalize_profile(client, student, "backend_developer")
    monkeypatch.setattr(baseline_generation, "get_ai_service", Provider)
    baseline = checked(client.post(BASE + "/prepare", headers=student))
    checked(client.post(BASE + "/" + baseline["id"] + "/start", headers=student))
    checked(client.post(BASE + "/" + baseline["id"] + "/submit", headers=student))
    provider = BlueprintProvider(sessions)
    monkeypatch.setattr(internship_blueprint, "get_ai_service", lambda: provider)
    scope = "/api/internships-v2/blueprints"
    candidate = checked(client.post(scope + "/prepare", headers=student))
    assert candidate["profile_revision_id"] == profile["revision"]["id"]
    replacement = finalize_profile(client, student, "frontend_developer")
    assert replacement["revision"]["id"] != candidate["profile_revision_id"]
    response = checked(client.post(scope + "/" + candidate["id"] + "/confirm", headers=student), 409)
    assert response["detail"]["code"] == "STALE_BLUEPRINT"
    assert len(provider.calls) == 2
    assert checked(client.get("/api/internships-v2/history", headers=student)) == []


@pytest.mark.parametrize("binding", ["framework_version", "blueprint_version", "alternative_only"])
def test_stale_round_recovers_without_repeating_baseline(api, postgres, monkeypatch, binding):
    client, sessions = api
    student, _ = account(client)
    finalize_profile(client, student, "backend_developer")
    monkeypatch.setattr(baseline_generation, "get_ai_service", Provider)
    attempt = checked(client.post(BASE + "/prepare", headers=student))
    checked(client.post(f'{BASE}/{attempt["id"]}/start', headers=student))
    checked(client.post(f'{BASE}/{attempt["id"]}/submit', headers=student))
    provider = BlueprintProvider(sessions)
    monkeypatch.setattr(internship_blueprint, "get_ai_service", lambda: provider)
    base = "/api/internships-v2"
    scope = base + "/blueprints"
    original = checked(client.post(scope + "/prepare", headers=student))
    alternative = checked(client.post(f'{scope}/{original["id"]}/alternative', headers=student))
    with Session(postgres) as db:
        stale_id = alternative["id"] if binding == "alternative_only" else original["id"]
        row = db.get(InternshipBlueprint, UUID(stale_id))
        setattr(row, "framework_version" if binding == "alternative_only" else binding, "old")
        db.commit()
        diagnostics = row.generation_metadata
    assert checked(client.get(scope, headers=student)) == []
    for candidate in (original, alternative):
        path = f'{scope}/{candidate["id"]}'
        for operation in ("confirm", "retry", "alternative"):
            assert checked(client.post(f"{path}/{operation}", headers=student), 409)["detail"]["code"] == "STALE_BLUEPRINT"
        assert checked(client.get(path, headers=student))["blueprint"] == candidate["blueprint"]
    provider.assert_no_transactions = False
    with ThreadPoolExecutor(max_workers=2) as pool:
        prepared = list(pool.map(lambda _: checked(client.post(scope + "/prepare", headers=student)), range(2)))
    fresh = checked(client.get(f'{scope}/{prepared[0]["id"]}', headers=student))
    assert {item["id"] for item in prepared} == {fresh["id"]}
    assert fresh["status"] == "verified" and len(provider.calls) == 6
    assert checked(client.get(scope, headers=student)) == [fresh]
    assert checked(client.get(base + "/eligibility", headers=student))["baseline_attempt_id"] == attempt["id"]
    with Session(postgres) as db:
        assert db.get(InternshipBlueprint, UUID(stale_id)).generation_metadata == diagnostics
        assert db.get(InternshipBlueprint, UUID(fresh["id"])).round_number == 2


def test_workspace_survives_interrupted_confirmation_response(api, monkeypatch):
    client, sessions = api
    student, _ = account(client)
    finalize_profile(client, student, "backend_developer")
    monkeypatch.setattr(baseline_generation, "get_ai_service", Provider)
    attempt = checked(client.post(BASE + "/prepare", headers=student))
    checked(client.post(f'{BASE}/{attempt["id"]}/start', headers=student))
    checked(client.post(f'{BASE}/{attempt["id"]}/submit', headers=student))
    provider = BlueprintProvider(sessions)
    monkeypatch.setattr(internship_blueprint, "get_ai_service", lambda: provider)
    base = "/api/internships-v2"
    original = checked(client.post(base + "/blueprints/prepare", headers=student))
    path = f'{base}/blueprints/{original["id"]}'
    alternative = checked(client.post(path + "/alternative", headers=student))

    async def interrupted(*args):
        raise RuntimeError("Simulated interruption after workspace commit")

    with monkeypatch.context() as interruption:
        interruption.setattr(internships, "generate_current", interrupted)
        with pytest.raises(RuntimeError, match="Simulated interruption"):
            client.post(path + "/confirm", headers=student)
    workspace = checked(client.get(base + "/current", headers=student))
    assert workspace["blueprint_id"] == original["id"]
    assert workspace["blueprint"] == original["blueprint"]
    monkeypatch.setattr(internship_blueprint_lifecycle, "BLUEPRINT_VERSION", "upgraded")
    monkeypatch.setattr(internship_task_generation, "get_ai_service", lambda: BlueprintProvider(sessions))
    assert checked(client.post(path + "/confirm", headers=student))["id"] == workspace["id"]
    checked(client.post(f'{base}/blueprints/{alternative["id"]}/confirm', headers=student), 409)
    assert [item["id"] for item in checked(client.get(base + "/history", headers=student))] == [workspace["id"]]


def test_historical_failed_candidate_can_retry_and_preserve_static_evidence(api, postgres, monkeypatch):
    client, sessions = api
    student, student_id = account(client)
    finalize_profile(client, student, "full_stack_developer")
    monkeypatch.setattr(baseline_generation, "get_ai_service", Provider)
    with monkeypatch.context() as historical:
        historical.setattr(baseline_lifecycle, "allocate_personalized", allocate_calibrated)
        historical.setattr(baseline_lifecycle, "WEIGHTED_ASSESSMENT", PERSONALIZED_ASSESSMENT)
        historical.setattr(baseline_lifecycle, "WEIGHTED_SCORING", PERSONALIZED_SCORING)
        attempt = checked(client.post(BASE + "/prepare", headers=student))
    checked(client.post(f'{BASE}/{attempt["id"]}/start', headers=student))
    scored = checked(client.post(f'{BASE}/{attempt["id"]}/submit', headers=student))
    assert (scored["assessment_version"], scored["scoring_version"]) == ("baseline-v2.2", "2.0.0")
    assert scored["score"]["initial_difficulty"] == "BEGINNER"
    provider = BlueprintProvider(sessions)
    provider.fail_authentication = True
    monkeypatch.setattr(internship_blueprint, "get_ai_service", lambda: provider)
    scope = "/api/internships-v2/blueprints"
    candidate = checked(client.post(scope + "/prepare", headers=student))
    assert candidate["status"] == "failed"
    # Mirror the preserved row from the development audit in the disposable database.
    with Session(postgres) as db:
        row = db.get(InternshipBlueprint, UUID(candidate["id"]))
        row.failure_code = "invalid_skill_opportunity"
        db.commit()
        context = internship_blueprint.build_context(require_internship_eligibility(db, student_id))
    assert checked(client.get(scope, headers=student))[0]["failure_code"] == "invalid_skill_opportunity"
    provider.fail_authentication = False
    recovered = checked(client.post(f'{scope}/{candidate["id"]}/retry', headers=student))
    assert recovered["id"] == candidate["id"] and recovered["status"] == "verified"
    assert context.input["baseline_performance"]["technical_proficiency_percentage"] is None
    blueprint = internship_blueprint.Blueprint.model_validate(recovered["blueprint"])
    internship_blueprint.validate_blueprint(context, blueprint.model_copy(update={
        "out_of_scope": ["Optional future work: deploy to the cloud. Use the bundled local example for assessment."],
    }))
    with pytest.raises(internship_blueprint.BlueprintFailure, match="unsupported_runtime_requirement"):
        internship_blueprint.validate_blueprint(context, blueprint.model_copy(update={
            "functional_requirements": ["Deploy the application to the cloud."],
        }))



@pytest.mark.asyncio
async def test_generic_and_duplicate_blueprints_are_repaired_before_independent_review(monkeypatch):
    from dataclasses import asdict
    from app.services.internship_framework import FRAMEWORKS

    role = FRAMEWORKS["full_stack_developer"]
    context = internship_blueprint.BlueprintContext(role, ("react", "node_js", "express_js", "mongodb"), {}, {
        "role": asdict(role), "initial_difficulty": "INTERMEDIATE", "fixed_skill_opportunities": {},
        "technology_assignments": [{"technology_id": key} for key in ("react", "node_js", "express_js", "mongodb")],
    })

    class RepeatingProvider(BlueprintProvider):
        async def generate_json(self, prompt, system_prompt):
            request = json.loads(prompt)
            response = await super().generate_json(prompt, system_prompt)
            if len(self.calls) == 1:
                response["title"] = "Full Stack Application Blueprint"
            if len(self.calls) == 2:
                response["title"] = "LIBRARY—RESERVATIONS!"
            return response

    provider = RepeatingProvider([])
    original = internship_blueprint.Blueprint.model_validate(await BlueprintProvider([]).generate_json(json.dumps({
        "context": context.input, "alternative_to": None,
    }), ""))
    monkeypatch.setattr(internship_blueprint, "get_ai_service", lambda: provider)
    result = await internship_blueprint.generate_verified(context, alternative_to=original)
    assert result.blueprint.title == "Workshop bookings"
    assert provider.calls[1]["correction"]["code"] == "generic_project_title"
    assert provider.calls[2]["correction"]["detail"]["fields"] == ["title"]
    assert provider.calls[2]["correction"]["rejected_candidate"] is None
    assert provider.calls[3]["original_blueprint"]["title"] == original.title
    assert "project_identity" in provider.calls[3]["criteria"]
    with pytest.raises(internship_blueprint.BlueprintFailure, match="incompatible_persistence"):
        internship_blueprint.validate_blueprint(context, result.blueprint.model_copy(update={
            "functional_requirements": ["Enforce foreign keys for equipment reservations."],
        }))
    with pytest.raises(internship_blueprint.BlueprintFailure, match="generic_milestone"):
        internship_blueprint.validate_blueprint(context, result.blueprint.model_copy(update={
            "milestones": [item.model_copy(update={"description": sprint.purpose})
                           for item, sprint in zip(result.blueprint.milestones, role.sprints, strict=True)],
        }))

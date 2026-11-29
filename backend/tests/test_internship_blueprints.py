"""Exercise blueprint publication through the authoritative five-role Phase 1 API."""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID, uuid4

import pytest
from sqlalchemy.orm import Session

from app.services import baseline_generation, internship_blueprint, internship_task_generation
from app.services.ai.ai_service import GeminiAuthenticationError
from app.services.internship_artifacts import (
    ArtifactEvidence, MissingArtifactDependency, resolve_dependencies,
)
from app.models import InternshipTaskSpec, InternshipWorkspace
from app.services.internship_framework import Dependency
from app.services.internship_progression import EvaluationResult, FinalizedSprintReview, apply_evaluation, apply_sprint_review
from app.services.internship_tasks import TaskCorrectionAuthorization, evaluation_context, generate_current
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
        self.assert_no_transactions = True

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
                     "reference": "Project", "issue": "No issue", "correction": "No correction"}
                    for criterion in request["criteria"]
                ],
            }
        context = request["context"]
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
        return {
            "title": "Library reservations" if not request["alternative_to"] else "Workshop bookings",
            "workplace_context": "Simulated community organization",
            "scenario": ("Coordinate capacity for community events." if not request["alternative_to"]
                         else "Track student registrations and equipment availability for workshop instructors."),
            "problem_statement": "Staff need a consistent view of availability.",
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
                {"sprint_number": sprint["number"], "description": sprint["purpose"]} for sprint in role["sprints"]
            ],
            "slots": slots,
            "resources": {
                "development_environment": "local",
                "dataset_strategy": "synthetic" if role["role_id"] == ANALYTICS else "none",
                "assumptions": ["Use local examples"],
            },
            "feasibility_notes": ["The project is local"],
        }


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
    expected_difficulty = "ADVANCED" if role == "full_stack_developer" else "BEGINNER"
    if expected_difficulty == "ADVANCED":
        for question in active_baseline["questions"]:
            checked(client.put(BASE + "/" + baseline["id"] + "/answers/" + question["id"], headers=student,
                               json={"option_id": "A", "expected_saved_at": None}))
    checked(client.post(BASE + "/" + baseline["id"] + "/submit", headers=student))
    provider = BlueprintProvider(sessions)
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
        provider.reject_verification = False
        provider.calls.clear()
        candidate = checked(client.post(scope + "/" + failed["id"] + "/retry", headers=student))
        assert candidate["id"] == failed["id"]
    else:
        candidate = checked(client.post(scope + "/prepare", headers=student))
    assert candidate["status"] == "verified" and len(candidate["blueprint"]["slots"]) == 20
    assert len(provider.calls) == 2
    assert "blueprint" not in provider.calls[0] and "blueprint" in provider.calls[1]
    assert "verification_metadata" not in candidate
    path = scope + "/" + candidate["id"]
    checked(client.get(path, headers=outsider), 404)
    assert checked(client.get(path, headers=student)) == candidate
    assert checked(client.post(scope + "/prepare", headers=student)) == candidate
    assert len(provider.calls) == 2
    if role == "frontend_developer":
        alternative = checked(client.post(path + "/alternative", headers=student))
        assert alternative["original_id"] == candidate["id"]
        assert alternative["blueprint"]["title"] != candidate["blueprint"]["title"]
        assert checked(client.post(path + "/alternative", headers=student)) == alternative
        assert len(provider.calls) == 4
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
        task_provider.reject_verification = False
        task = checked(client.post(task_path + "/retry", headers=student))
        assert len(task_provider.calls) == 8
    else:
        assert len(task_provider.calls) == 2
    assert task["status"] == "available" and task["task"]["difficulty"] == expected_difficulty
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

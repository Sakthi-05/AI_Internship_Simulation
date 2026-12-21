"""Stack-first API and assessment tests with deterministic Gemini responses."""

import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from sqlalchemy.orm import Session

from app.models import Company, InternshipWorkspace, Project, Simulation
from app.models.enums import CompanyType, DifficultyLevel, SimulationStatus
from app.schemas.stack_first_onboarding import StackReview
from app.services import baseline_generation, internship_blueprint, internship_task_generation, stack_first_review
from app.services.baseline_allocation import allocate_personalized
from app.services.baseline_scoring import score_snapshot
from app.services.simulation_capabilities import requires_runtime
from app.services.technical_skill_catalogue import SkillCatalogueValidationError
from app.services.technology_stack_service import catalogue_versions
from test_baseline_generation import Provider as BaselineProvider
from test_internship_blueprints import BlueprintProvider
from test_technical_onboarding import PROFILE, ROOT, account, api, checked, postgres


CONFIG = PROFILE + "/configuration"
GOAL = PROFILE + "/career-goal/validate"
BASE = "/api/baseline-v2"
INTERNSHIPS = "/api/internships-v2"


class ReviewProvider:
    def __init__(self, mode="accepted"):
        self.mode = mode
        self.calls = []

    async def generate_json(self, prompt, instructions):
        data = json.loads(prompt)["untrusted_data"]
        self.calls.append(data)
        assert "untrusted" in instructions.lower()
        if self.mode == "unavailable":
            raise TimeoutError
        if self.mode == "invalid":
            return {"unknown": True}
        if "career_goal" in data:
            if data["career_goal"] == "nonsense":
                return {"status": "rejected", "feedback": "Describe your career direction.", "reason": "Unclear goal."}
            return {"status": "approved", "feedback": "A meaningful technology-oriented goal."}
        if "proposed_scope" in data:
            return {"status": "approved", "feedback": "Static evidence is available."}
        if self.mode == "rejected":
            return {"status": "rejected", "feedback": "This stack is outside the selected domain."}
        if self.mode == "revise" and "Docker" in data.get("description", ""):
            return {"status": "requires_revision", "feedback": "Remove operational tooling.",
                    "problematic_technologies": ["Docker"], "suggested_stack": ["Express.js", "Node.js", "MongoDB"]}
        return {
            "status": "accepted", "role_id": "backend_developer", "feedback": "The stack supports API and persistence work.",
            "technologies": [
                {"name": "Express.js", "purposes": ["server_api"]},
                {"name": "Node.js", "purposes": ["server_runtime"]},
                {"name": "MongoDB", "purposes": ["server_persistence"]},
            ],
            "skills": [
                {"name": "REST API development", "description": "Implement service endpoints.", "technology": "Express.js",
                 "importance": "CRITICAL", "evidence": "source", "artifact_extension": ".js"},
                {"name": "JavaScript proficiency", "description": "Implement Node.js application logic.", "technology": "Node.js",
                 "importance": "INTERMEDIATE", "evidence": "source", "artifact_extension": ".js"},
                {"name": "Data modelling", "description": "Design document schemas.", "technology": "MongoDB",
                 "importance": "OPTIONAL", "evidence": "schema", "artifact_extension": ".json"},
            ],
        }


def choose_domain(client, headers, domain="web_development"):
    return checked(client.put(CONFIG + "/domain", headers=headers, json={"domain_id": domain}))


def token(state):
    return {key: state[key] for key in ("expected_version", "candidate_id", "validation_id")}


def custom_stack(client, headers, domain, description="Express.js, Node.js, MongoDB"):
    return client.post(CONFIG + "/stack", headers=headers, json={
        "expected_version": domain["expected_version"], "description": description,
    })


def test_goal_domain_and_popular_stack(api, monkeypatch):
    from app.services.internship_evidence_compatibility import artifact_kind
    from app.services.technical_domain_catalog import list_active_domains

    for domain in list_active_domains():
        for stack in stack_first_review.popular_scope(domain.id):
            for skill in stack["skills"]:
                if skill["evidence"] == "source":
                    assert artifact_kind("submission." + skill["artifact_extension"]) == "implementation"

    client, _ = api
    provider = ReviewProvider()
    monkeypatch.setattr(stack_first_review, "get_ai_service", lambda: provider)
    headers, _ = account(client)
    assert client.get(CONFIG).status_code == 401
    retired = checked(client.post(PROFILE + "/drafts", headers=headers, json={
        "domain_id": "web_development", "role_id": "backend_developer",
    }), 409)
    assert retired["detail"]["code"] == "STACK_FIRST_REQUIRED"
    checked(client.put(ROOT, headers=headers, json={"career_goal": None}))
    checked(client.post(GOAL, headers=headers), 422)
    assert checked(client.put(CONFIG + "/domain", headers=headers, json={"domain_id": "web_development"}), 409)["detail"]["code"] == "CAREER_GOAL_APPROVAL_REQUIRED"
    checked(client.put(ROOT, headers=headers, json={"career_goal": "nonsense", "college": "Example College",
                                                    "degree": "BSc", "year_of_study": 2}))
    assert checked(client.post(GOAL, headers=headers))["status"] == "rejected"
    checked(client.put(ROOT, headers=headers, json={"career_goal": "Explore software development", "year_of_study": None}))
    checked(client.put(ROOT, headers=headers, json={"full_name": "  "}))
    assert checked(client.post(GOAL, headers=headers), 422)["detail"]["field"] == "full_name"
    checked(client.put(ROOT, headers=headers, json={"full_name": "Fixture Student"}))
    assert checked(client.post(GOAL, headers=headers))["status"] == "approved"
    configuration = checked(client.get(CONFIG, headers=headers))
    assert configuration["next_action"] == "select_domain"
    assert [item["value"] for item in configuration["rating_scale"]] == [1, 2, 3, 4, 5]
    checked(client.put(CONFIG + "/domain", headers=headers, json={"domain_id": "unsupported"}), 422)
    data = choose_domain(client, headers, "data_analytics")
    checked(client.post(CONFIG + "/stack", headers=headers, json={
        "expected_version": data["expected_version"], "template_id": "react_frontend",
    }), 422)
    calls = len(provider.calls)
    popular = checked(client.get(PROFILE + "/domains/data_analytics/popular-stacks", headers=headers))
    assert {stack["id"] for stack in popular["stacks"]} == {"python_analytics", "r_analytics"}
    accepted = checked(client.post(CONFIG + "/stack", headers=headers, json={
        "expected_version": data["expected_version"], "template_id": "python_analytics",
    }))
    assert accepted["status"] == "accepted" and not accepted["confirmed"] and len(provider.calls) == calls
    checked(client.put(ROOT, headers=headers, json={"career_goal": "Become a data analyst"}))
    assert not checked(client.get(CONFIG, headers=headers))["goal_approved"]
    checked(client.post(CONFIG + "/stack/confirm", headers=headers, json=token(accepted)), 409)
    checked(client.post(CONFIG + "/finalize", headers=headers, json=token(accepted)), 409)


@pytest.mark.parametrize("mode,description,outcome,status", [
    ("invalid", "Express.js, Node.js, MongoDB", None, 503),
    ("unavailable", "Express.js, Node.js, MongoDB", None, 503),
    ("rejected", "React, HTML", "rejected", 200),
    ("revise", "Express.js, Node.js, MongoDB, Docker", "requires_revision", 200),
    ("accepted", "Express.js, Node.js, MongoDB, Docker", "requires_revision", 200),
    ("accepted", "React, HTML", None, 503),
])
def test_unapproved_stacks_cannot_publish(api, monkeypatch, mode, description, outcome, status):
    client, _ = api
    headers, _ = account(client)
    provider = ReviewProvider()
    monkeypatch.setattr(stack_first_review, "get_ai_service", lambda: provider)
    checked(client.post(GOAL, headers=headers))
    domain = choose_domain(client, headers)
    provider.mode = mode
    result = checked(custom_stack(client, headers, domain, description), status)
    if outcome:
        assert result["status"] == outcome
    assert "candidate_id" not in checked(client.get(CONFIG, headers=headers))["draft"]
    if mode == "revise":
        provider.mode = "accepted"
        revised = checked(custom_stack(client, headers, domain, ", ".join(result["suggested_stack"])))
        assert revised["status"] == "accepted" and not revised["confirmed"]


def test_active_legacy_workspace_and_legacy_creation_routes(api, postgres, monkeypatch):
    client, _ = api
    headers, student = account(client)
    monkeypatch.setattr(stack_first_review, "get_ai_service", ReviewProvider)
    checked(client.post(GOAL, headers=headers))
    with Session(postgres) as db:
        company = Company(name="Fixture", company_type=next(iter(CompanyType)), industry="Technology",
                          student_id=student, department="Engineering", mission="Fixture", description="Fixture")
        db.add(company)
        db.flush()
        project = Project(company_id=company.id, title="Fixture", role="Backend", difficulty=next(iter(DifficultyLevel)))
        db.add(project)
        db.flush()
        company_id, project_id = str(company.id), str(project.id)
        db.commit()
    checked(client.post("/api/simulations", headers=headers, json={"company_id": company_id, "project_id": project_id}), 409)
    with Session(postgres) as db:
        db.add(Simulation(student_id=student, company_id=UUID(company_id), project_id=UUID(project_id), title="Existing",
                          role="Backend", description="Legacy fixture", difficulty=next(iter(DifficultyLevel)),
                          status=SimulationStatus.IN_PROGRESS))
        db.commit()
    checked(client.put(ROOT, headers=headers, json={"degree": "BSc"}))
    draft = choose_domain(client, headers)
    blocked = checked(client.post(CONFIG + "/finalize", headers=headers, json={
        "candidate_id": str(uuid4()), "validation_id": str(uuid4()), "expected_version": draft["expected_version"],
    }), 409)
    assert blocked["detail"]["code"] == "ACTIVE_INTERNSHIP"
    assert "ACTIVE_INTERNSHIP" in checked(client.get(BASE + "/status", headers=headers))["blockers"]
    assert checked(client.get(INTERNSHIPS + "/eligibility", headers=headers), 409)["detail"]["code"] == "ACTIVE_INTERNSHIP"


def test_domain_change_during_gemini_review_disallows_stale_publication(api, monkeypatch):
    client, sessions = api
    headers, _ = account(client)
    entered, release = Event(), Event()

    class SlowProvider(ReviewProvider):
        async def generate_json(self, prompt, instructions):
            data = json.loads(prompt)["untrusted_data"]
            assert not any(session.in_transaction() for session in sessions)
            if "description" in data and "proposed_scope" not in data:
                entered.set()
                assert await asyncio.to_thread(release.wait, 10)
            return await super().generate_json(prompt, instructions)

    monkeypatch.setattr(stack_first_review, "get_ai_service", SlowProvider)
    checked(client.post(GOAL, headers=headers))
    previous = choose_domain(client, headers)
    with ThreadPoolExecutor(max_workers=1) as pool:
        operation = pool.submit(custom_stack, client, headers, previous)
        try:
            assert entered.wait(10)
            checked(client.put(CONFIG + "/domain", headers=headers, json={
                "domain_id": "data_analytics", "expected_version": previous["expected_version"],
            }))
        finally:
            release.set()
        assert checked(operation.result(timeout=10), 409)["detail"]["code"] == "STALE_DRAFT"
    draft = checked(client.get(CONFIG, headers=headers))["draft"]
    assert draft["domain_id"] == "data_analytics" and "candidate_id" not in draft


@pytest.mark.asyncio
async def test_normalizer_accepts_non_catalogue_technology_but_filters_scope():
    provider = ReviewProvider()
    reply = await provider.generate_json(json.dumps({"untrusted_data": {}}), "untrusted")
    reply["technologies"][0]["name"] = "Koa"
    reply["skills"][0]["technology"] = "Koa"
    review = StackReview.model_validate(reply)
    choices, approved = stack_first_review.normalize_scope(review, "web_development", check_evidence=True)
    assert choices[0]["technology_id"].startswith("custom_")
    assert approved[0]["technology_id"] == choices[0]["technology_id"]
    reply["skills"].append(reply["skills"][0] | {"name": "Docker operations"})
    with pytest.raises(ValueError, match="static implementation"):
        stack_first_review.normalize_scope(StackReview.model_validate(reply), "web_development", check_evidence=True)
    reply["skills"][-1] = reply["skills"][0]
    with pytest.raises(ValueError, match="duplicate"):
        stack_first_review.normalize_scope(StackReview.model_validate(reply), "web_development", check_evidence=True)


def test_full_workflow_and_active_workspace_policy(api, postgres, monkeypatch):
    client, sessions = api
    headers, student = account(client)
    provider = ReviewProvider()
    monkeypatch.setattr(stack_first_review, "get_ai_service", lambda: provider)
    fixture = BlueprintProvider(sessions)
    monkeypatch.setattr(baseline_generation, "get_ai_service", BaselineProvider)
    monkeypatch.setattr(internship_blueprint, "get_ai_service", lambda: fixture)
    monkeypatch.setattr(internship_task_generation, "get_ai_service", lambda: fixture)
    checked(client.get(INTERNSHIPS + "/eligibility", headers=headers), 409)
    checked(client.post(GOAL, headers=headers))
    domain = choose_domain(client, headers)
    selected = checked(custom_stack(client, headers, domain))
    assert selected["domain_id"] == "web_development" and selected["role_id"] == "backend_developer"
    assert {skill["importance"] for skill in selected["skills"]} == {"CRITICAL", "INTERMEDIATE", "OPTIONAL"}
    assert "JavaScript proficiency" in {skill["name"] for skill in selected["skills"]}
    ratings = [{"skill_id": item["id"], "rating": number} for number, item in zip((1, 3, 5), selected["skills"], strict=True)]
    checked(client.put(CONFIG + "/ratings", headers=headers, json=token(selected) | {"ratings": ratings}), 409)
    checked(client.post(CONFIG + "/stack/confirm", headers=headers, json=token(selected)))
    for invalid in (ratings[:-1], ratings + [ratings[0]], [ratings[0] | {"rating": 0}], [ratings[0] | {"rating": 2.5}],
                    ratings[:-1] + [{"skill_id": "unknown", "rating": 5}]):
        checked(client.put(CONFIG + "/ratings", headers=headers, json=token(selected) | {"ratings": invalid}), 422)
    rated = checked(client.put(CONFIG + "/ratings", headers=headers, json=token(selected) | {"ratings": ratings}))
    changed = checked(client.post(CONFIG + "/stack", headers=headers, json={
        "expected_version": rated["expected_version"], "template_id": "javascript_backend",
    }))
    assert not changed["confirmed"] and not changed["ratings"]
    checked(client.post(CONFIG + "/finalize", headers=headers, json=token(rated)), 409)
    selected = checked(custom_stack(client, headers, changed))
    checked(client.post(CONFIG + "/stack/confirm", headers=headers, json=token(selected)))
    rated = checked(client.put(CONFIG + "/ratings", headers=headers, json=token(selected) | {"ratings": ratings}))
    finalized = checked(client.post(CONFIG + "/finalize", headers=headers, json=token(rated)))
    assert checked(client.post(CONFIG + "/finalize", headers=headers, json=token(rated)))["snapshot_id"] == finalized["snapshot_id"]
    attempt = checked(client.post(BASE + "/prepare", headers=headers))
    assert attempt["status"] == "ready"
    path = BASE + "/" + attempt["id"]
    started = checked(client.post(path + "/start", headers=headers))
    assert len(started["questions"]) == 24
    assert "24 personalised" in started["instructions"]
    assert {row["primary_skill_id"] for row in started["questions"]} == {row["skill_id"] for row in ratings}
    assert all(sum(question["target_level"] == level for question in started["questions"]) >= 3 for level in (1, 3, 5))
    result = checked(client.post(path + "/submit", headers=headers))
    assert result["skill_snapshot_id"] == finalized["snapshot_id"]
    assert result["score"]["initial_difficulty"] == "BEGINNER"
    checked(client.get(INTERNSHIPS + "/eligibility", headers=headers))
    first_draft = choose_domain(client, headers)
    checked(client.get(INTERNSHIPS + "/eligibility", headers=headers), 409)
    # Finish this revision too before testing creation from the new configuration.
    current = checked(custom_stack(client, headers, first_draft))
    checked(client.post(CONFIG + "/stack/confirm", headers=headers, json=token(current)))
    rated = checked(client.put(CONFIG + "/ratings", headers=headers, json=token(current) | {"ratings": ratings}))
    checked(client.post(CONFIG + "/finalize", headers=headers, json=token(rated)))
    checked(client.get(INTERNSHIPS + "/eligibility", headers=headers), 409)
    attempt = checked(client.post(BASE + "/prepare", headers=headers))
    new_path = BASE + "/" + attempt["id"]
    checked(client.post(new_path + "/start", headers=headers))
    checked(client.post(new_path + "/submit", headers=headers))
    blueprint = checked(client.post(INTERNSHIPS + "/blueprints/prepare", headers=headers))
    assert set(blueprint["blueprint"]["technology_ids"]) == {"express_js", "node_js", "mongodb", "javascript"}
    workspace = checked(client.post(INTERNSHIPS + f"/blueprints/{blueprint['id']}/confirm", headers=headers))
    assert len(workspace["sprints"]) == 4
    workspace_path = INTERNSHIPS + f"/workspaces/{workspace['id']}"
    task_response = checked(client.post(workspace_path + "/task/prepare", headers=headers))
    assert set(task_response["task"]["technology_ids"]) == {"express_js", "node_js", "mongodb", "javascript"}
    assert task_response["task"]["submission_format"] in {"document", "zip"}
    checked(client.put(ROOT, headers=headers, json={"college": "Updated College", "career_goal": "Build software"}))
    checked(client.post(GOAL, headers=headers))
    provisional = choose_domain(client, headers)
    reviewed = checked(custom_stack(client, headers, provisional))
    checked(client.post(CONFIG + "/stack/confirm", headers=headers, json=token(reviewed)))
    provisional = checked(client.put(CONFIG + "/ratings", headers=headers, json=token(reviewed) | {"ratings": ratings}))
    assert checked(client.post(CONFIG + "/finalize", headers=headers, json=token(provisional)), 409)["detail"]["code"] == "ACTIVE_INTERNSHIP"
    assert "ACTIVE_INTERNSHIP" in checked(client.get(BASE + "/status", headers=headers))["blockers"]
    with Session(postgres) as db:
        row = db.get(InternshipWorkspace, UUID(workspace["id"]))
        assert row.student_id == student and str(row.baseline_attempt_id) == attempt["id"]
        assert {choice["technology_id"] for choice in row.locked_stack} == {"express_js", "node_js", "mongodb", "javascript"}


@pytest.mark.asyncio
async def test_weighted_assessment_measures_performance_and_capacity(monkeypatch):
    def entry(index, rating):
        return SimpleNamespace(skill_id=f"skill_{index}", role_id="backend_developer", name=f"Skill {index}", description="Static source",
                               skill_source="STACK_SPECIFIC", importance="CRITICAL", assessment_weight=3,
                               display_order=index + 1, technology_id="python", technology_label="Python", self_rating=rating)

    snapshot_id = uuid4()
    versions = catalogue_versions()
    with pytest.raises(SkillCatalogueValidationError, match="twelve"):
        allocate_personalized(snapshot_id, "backend_developer", versions, [entry(index, 1) for index in range(13)])
    monkeypatch.setattr(baseline_generation, "get_ai_service", BaselineProvider)
    plans = [allocate_personalized(snapshot_id, "backend_developer", versions, [entry(0, level)]) for level in (1, 5)]
    for plan in plans:
        snapshot = await baseline_generation.generate_verified(plan, "web_development", [])
        assert score_snapshot(snapshot, {row.question_id: "A" for row in snapshot.questions if row.target_level == 1}).initial_difficulty == "BEGINNER"
        assert score_snapshot(snapshot, {row.question_id: "A" for row in snapshot.questions}).initial_difficulty == "ADVANCED"
    plan = plans[0]
    raw = await BaselineProvider().generate_json(json.dumps({
        "context": {"slots": [slot.model_dump(mode="json") for slot in plan.slots]},
    }), "")
    for invalid, message in (
        (raw["questions"][:-1] + [raw["questions"][0]], "coverage"),
        ([raw["questions"][0] | {"secondary_skill_ids": ["unapproved"]}, *raw["questions"][1:]], "secondary"),
        ([raw["questions"][0] | {"target_level": 5}, *raw["questions"][1:]], "difficulty"),
        ([raw["questions"][0] | {"primary_skill_id": "unapproved"}, *raw["questions"][1:]], "skill"),
    ):
        with pytest.raises(ValueError, match=message):
            baseline_generation.structure(plan, baseline_generation.WeightedGenerationResponse(questions=invalid))
    assert requires_runtime("Deploy production")
    assert requires_runtime("Execute the test suite")
    assert not requires_runtime("Submit test source code and the deployment architecture diagram.")

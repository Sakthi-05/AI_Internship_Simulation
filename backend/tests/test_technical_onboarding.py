"""Authenticated Step 1.6 workflows on disposable PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from fastapi import HTTPException
from jose import jwt
import pytest
from sqlalchemy import create_engine, func, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.security import create_access_token
from app.main import app
from app.models import (
    ApplicableSkillSnapshot, AssessmentAttempt, ConfirmedTechnologyStack, StudentProfile, TechnicalProfileRevision,
    TechnologyStackValidation, User,
)
from app.services import technical_onboarding, technology_stack_validation
from app.services.technology_catalogue import TEMPLATES


ROOT = "/api/students/me"
PROFILE = ROOT + "/technical-profile-v2"
STATUS = ROOT + "/onboarding-status"
BACKEND = Path(__file__).resolve().parents[1]


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_invalid_bearer_and_removed_dev_route_in_production(monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    expired = int((datetime.now(timezone.utc) - timedelta(hours=1)).timestamp())
    client = TestClient(app)
    for claims in ({"sub": "a"}, {"sub": "a", "exp": expired}, {"exp": expired + 7200},
                   {"sub": "a", "student_id": "b", "exp": expired + 7200}):
        token = jwt.encode(claims, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
        assert client.get(STATUS, headers=bearer(token)).status_code == 401
    assert client.get(STATUS, headers=bearer("invalid")).status_code == 401
    assert client.get(STATUS).status_code == 401
    assert client.post("/api/dev/token", json={"student_id": "a", "role": "admin"}).status_code == 404
    client.close()


@pytest.fixture(scope="module")
def postgres():
    target = os.getenv("PHASE16_TEST_DATABASE_URL")
    if not target:
        pytest.skip("Provide the dedicated disposable Step 1.6 PostgreSQL database")
    url = make_url(target)
    if (url.drivername, url.host, url.username, url.database) != (
        "postgresql+psycopg", "127.0.0.1", "phase16", "aiwse_phase16_test",
    ) or not url.port or url.port == 5432:
        pytest.fail("Refusing a database other than the isolated Step 1.6 target")
    engine = create_engine(url)
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    original = settings.DATABASE_URL
    try:
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT current_database()")) == "aiwse_phase16_test"
            tables = inspect(connection).get_table_names()
            if tables:
                assert connection.scalar(text("SELECT version_num FROM alembic_version")) in {
                    "phase1_persistence_001", "phase2_blueprints_001", "phase2_workspaces_001",
                    "phase2_artifacts_001", "phase2_tasks_001", "phase2_progression_001", "phase2_blueprint_rounds_001",
                    "phase2_task_corrections_001",
                    "phase3_submissions_001",
                    "phase4_workplace_001",
                    "phase5_defence_001",
                    "phase6_final_001",
                    "phase7_timing_001",
                    "phase8_telemetry_001",
                }
        settings.DATABASE_URL = target
        command.upgrade(cfg, "head")
        yield engine
    finally:
        settings.DATABASE_URL = original
        engine.dispose()


@pytest.fixture
def api(postgres):
    sessions = []

    def test_db():
        with Session(postgres, autoflush=False) as db:
            sessions.append(db)
            try:
                yield db
            finally:
                sessions.remove(db)

    app.dependency_overrides[get_db] = test_db
    try:
        # Avoid the main app lifespan, which starts the unrelated job scheduler.
        client = TestClient(app)
        yield client, sessions
        client.close()
    finally:
        app.dependency_overrides.pop(get_db, None)


def checked(response, status=200):
    assert response.status_code == status, response.text
    return response.json()


def account(client):
    email = f"phase16-{uuid4().hex}@example.invalid"
    password = "Disposable-test-password"
    registered = checked(client.post("/api/auth/register", json={
        "email": email, "password": password, "full_name": "Phase 1.6 Student",
    }), 201)
    logged_in = checked(client.post("/api/auth/login", json={"email": email, "password": password}))
    assert logged_in["student_id"] == registered["student_id"]
    headers = bearer(logged_in["access_token"])
    personal = checked(client.put(ROOT, headers=headers, json={"career_goal": "Learn through a simulation", "domain": "Education"}))
    assert personal["baseline_competencies"] == {} and personal["recommended_difficulty"] is None
    assert checked(client.get("/api/auth/me", headers=headers))["student_id"] == registered["student_id"]
    return headers, logged_in["student_id"]


def version(client, headers, draft):
    return checked(client.get(draft, headers=headers))["revision"]["updated_at"]


def update(client, headers, draft, suffix, data, status=200, method="PUT"):
    return checked(client.request(method, draft + suffix, headers=headers, json={
        "expected_version": version(client, headers, draft), **data,
    }), status)


def create_draft(client, headers, domain="web_development", role="backend_developer"):
    result = checked(client.post(PROFILE + "/drafts", headers=headers, json={"domain_id": domain, "role_id": role}))
    return PROFILE + "/drafts/" + result["id"], result


def prepare(client, headers, role="backend_developer", *, custom=None):
    domain = "data_analytics" if role == "data_analyst" else "mobile_app_development" if role == "mobile_app_developer" else "web_development"
    template = next(item for item in TEMPLATES if item.role_id == role)
    draft, revision = create_draft(client, headers, domain, role)
    preferences = {item: 1 for item in (custom or template.required_technology_ids)}
    update(client, headers, draft, "/technology-preferences", {"preferences": preferences})
    expected = checked(client.get(f"/api/technical-catalogue/roles/{role}/skills", headers=headers))
    update(client, headers, draft, "/skill-ratings", {"ratings": {item["id"]: 1 for item in expected["skills"]}})
    recommendations = checked(client.get(draft + "/stack-recommendations", headers=headers))
    if not custom:
        assert recommendations["recommendations"][0]["willing_to_learn"]
        assert recommendations["recommendations"][0]["missing_preferences"] == []
    candidate_payload = {"technologies": [{"technology": item} for item in custom]} if custom else {"template_id": template.id}
    candidate = update(client, headers, draft, "/stack-candidates", candidate_payload, method="POST")
    return draft, revision, candidate


def validate(client, headers, draft, candidate, status=200):
    return update(client, headers, draft, f"/stack-candidates/{candidate['id']}/validate", {}, status, "POST")


def complete_ratings(client, headers, draft, candidate):
    preview = checked(client.get(draft + "/applicable-skills", headers=headers))
    if preview["missing_ratings"]:
        update(client, headers, draft, "/skill-ratings", {
            "candidate_id": candidate["id"], "ratings": {item: 1 for item in preview["missing_ratings"]},
        })
    return checked(client.get(draft + "/applicable-skills", headers=headers))


def confirmation(preview):
    return {key: preview[key] for key in ("candidate_id", "validation_id", "fingerprint", "preview_version")}


@pytest.mark.parametrize("role", (
    "frontend_developer", "backend_developer", "full_stack_developer", "data_analyst", "mobile_app_developer",
))
def test_all_five_authenticated_role_workflows(api, postgres, role, monkeypatch):
    client, _ = api
    headers, student_id = account(client)
    monkeypatch.setattr(technology_stack_validation, "get_ai_service", lambda: pytest.fail("Template should not call Gemini"))
    draft, revision, candidate = prepare(client, headers, role)
    decision = validate(client, headers, draft, candidate)
    assert decision["outcome"] == "ACCEPTED" and decision["contextual_state"] == "NOT_REQUIRED"
    alias = update(client, headers, draft, "/additional-inputs", {"label": "Postgres", "self_rating": 1}, 201, "POST")
    result = update(client, headers, draft, f"/additional-inputs/{alias['id']}/validate", {}, method="POST")
    assert result["technology_id"] == "postgresql"
    assert result["status"] == "advisory"
    preview = complete_ratings(client, headers, draft, candidate)
    assert preview["ready"] and preview["notices"]
    received = checked(client.post(draft + "/finalize", headers=headers, json=confirmation(preview)))
    assert received["baseline_assessment_required"] and received["skills"] == preview["skills"]
    assert checked(client.post(draft + "/finalize", headers=headers, json=confirmation(preview))) == received
    assert checked(client.get(PROFILE, headers=headers))["finalized"] == received
    assert checked(client.get(STATUS, headers=headers))["requirements"] == ["BASELINE_ASSESSMENT_REQUIRED"]
    with Session(postgres) as db:
        assert db.scalar(select(func.count(AssessmentAttempt.id)).where(AssessmentAttempt.student_id == student_id)) == 0
        snapshot = db.get(ApplicableSkillSnapshot, received["snapshot_id"])
        assert len(snapshot.skills) == len(preview["skills"])
    checked(client.put(draft + "/skill-ratings", headers=headers, json={"expected_version": revision["updated_at"], "ratings": {}}), 409)


class ReviewProvider:
    model = "test-gemini-double"

    def __init__(self, result=None, callback=None):
        self.result = result
        self.callback = callback

    async def generate_json(self, prompt, instructions):
        payload = json.loads(prompt)["untrusted_data"]
        assert "untrusted data" in instructions
        if self.callback:
            self.callback(payload)
        if isinstance(self.result, Exception):
            raise self.result
        if self.result is not None:
            return self.result
        return {
            "status": "ACCEPTED", "explanation": "A local academic workflow is supported.",
            "technology_findings": [
                {"technology_id": item["technology_id"], "explanation": "Supports the assigned purpose."}
                for item in payload["candidate"]["technologies"]
            ],
            "compatibility_findings": [], "missing_requirements": [], "suggested_correction": [],
            "feasibility_concerns": [], "unresolved_technology_identities": [],
            "additional_skill_suggestions": [
                {"name": label, "kind": "DISTINCT_ADDITIONAL_SKILL", "explanation": "Adds independently assessable domain reasoning.",
                 "suggested_importance": "OPTIONAL"} for label in payload["additional_skill_inputs"]
            ],
        }


def test_custom_stack_and_advisory_requires_explicit_scope_approval(api, monkeypatch):
    client, sessions = api
    headers, _ = account(client)
    calls = []

    def check_provider(payload):
        assert not any(db.in_transaction() for db in sessions)
        calls.append(payload)

    monkeypatch.setattr(technology_stack_validation, "get_ai_service", lambda: ReviewProvider(callback=check_provider))
    draft, _, candidate = prepare(client, headers, custom=["Python", "Django", "Postgres"])
    assert validate(client, headers, draft, candidate)["outcome"] == "ACCEPTED"
    assert validate(client, headers, draft, candidate)["outcome"] == "ACCEPTED"
    assert len(calls) == 1
    duplicate = update(client, headers, draft, "/additional-inputs", {"label": "Business Logic", "self_rating": 1}, 201, "POST")
    existing = update(client, headers, draft, f"/additional-inputs/{duplicate['id']}/validate", {}, method="POST")
    assert existing["skill_id"] == "backend_business_logic" and len(calls) == 1
    extra = update(client, headers, draft, "/additional-inputs", {"label": "Query profiling", "self_rating": 1}, 201, "POST")
    path = f"/additional-inputs/{extra['id']}"
    advisory = update(client, headers, draft, path + "/validate", {}, method="POST")
    assert advisory["status"] == "advisory" and advisory["importance"] is None
    assert extra["id"] in checked(client.get(draft + "/applicable-skills", headers=headers))["unresolved_inputs"]
    approved = update(client, headers, draft, path + "/scope", {"excluded": False})
    assert approved["status"] == "approved" and approved["importance"] == "OPTIONAL"
    preview = complete_ratings(client, headers, draft, candidate)
    assert preview["ready"] and any(skill["source"] == "ADDITIONAL" for skill in preview["skills"])
    update(client, headers, draft, path + "/scope", {"excluded": True})
    checked(client.post(draft + "/finalize", headers=headers, json=confirmation(preview)), 409)
    preview = checked(client.get(draft + "/applicable-skills", headers=headers))
    assert preview["ready"] and all(skill["source"] != "ADDITIONAL" for skill in preview["skills"])
    checked(client.post(draft + "/finalize", headers=headers, json=confirmation(preview)))


def test_legacy_bypasses_cross_owner_and_stale_confirmation(api, postgres):
    client, _ = api
    owner, student_id = account(client)
    intruder, _ = account(client)
    with Session(postgres) as db, db.begin():
        db.add(AssessmentAttempt(student_id=student_id, started_at=datetime.now(timezone.utc), status="in_progress"))
        profile = db.scalar(select(StudentProfile).where(StudentProfile.student_id == student_id))
        profile.last_assessed_at = datetime.now(timezone.utc)
    draft, revision, candidate = prepare(client, owner)
    assert checked(client.get(ROOT, headers=owner))["assessed"] is False
    checked(client.get(ROOT + "/technical-profile", headers=owner))
    checked(client.get("/api/assessments/history", headers=owner))
    checked(client.post("/api/assessments/start", headers=owner), 409)
    checked(client.post("/api/intelligence/assessment", headers=owner, json={}), 409)
    checked(client.put("/api/intelligence/profile", headers=owner, json={"skills": ["Unverified"]}), 409)
    checked(client.put(ROOT + "/skills", headers=owner, json={"skills": [{"name": "Python", "self_rating": 1}]}), 409)
    checked(client.post("/api/generate", headers=owner, json={
        "student_id": student_id, "company_type": "startup", "difficulty": "beginner",
        "role": "Backend Developer", "technology_stack": ["Python"],
    }), 409)
    checked(client.get(ROOT + "/recommendation", headers=owner), 409)
    checked(client.put(ROOT, headers=owner, json={"role": "Backend Developer"}), 409)
    checked(client.put(ROOT, headers=owner, json={"assessment_completed": True}), 422)
    checked(client.get(draft, headers=intruder), 404)
    checked(client.post(draft + f"/stack-candidates/{candidate['id']}/validate", headers=intruder,
                        json={"expected_version": revision["updated_at"]}), 404)
    assert validate(client, owner, draft, candidate)["outcome"] == "ACCEPTED"
    current = complete_ratings(client, owner, draft, candidate)
    update(client, owner, draft, "/skill-ratings", {"ratings": {"backend_api_development": 0}})
    blocked = checked(client.get(draft + "/applicable-skills", headers=owner))
    assert not blocked["ready"]
    assert "MANDATORY_PREFERENCE_CONFLICT" in {issue["code"] for issue in blocked["issues"]}
    checked(client.post(draft + "/finalize", headers=owner, json=confirmation(blocked)), 409)
    checked(client.post(draft + "/finalize", headers=owner, json=confirmation(current) | {"approved": True}), 422)
    update(client, owner, draft, "/technology-preferences", {"preferences": {"Postgres": 5}})
    checked(client.post(draft + "/finalize", headers=owner, json=confirmation(current)), 409)
    with Session(postgres) as db:
        assert db.scalar(select(AssessmentAttempt.status).where(AssessmentAttempt.student_id == student_id)) == "in_progress"


@pytest.mark.parametrize("provider_output,code", [(TimeoutError(), "TIMEOUT"), ({}, "INVALID_RESPONSE")])
def test_provider_failures_are_persisted_without_approval(api, postgres, monkeypatch, provider_output, code):
    client, _ = api
    headers, _ = account(client)
    calls = []
    monkeypatch.setattr(technology_stack_validation, "get_ai_service", lambda: ReviewProvider(provider_output, calls.append))
    draft, _, candidate = prepare(client, headers, custom=["Python", "Django", "Postgres"])
    failure = validate(client, headers, draft, candidate, 503)
    assert failure["detail"]["code"] == code
    assert len(calls) == 1
    with Session(postgres) as db:
        row = db.scalar(select(TechnologyStackValidation).where(TechnologyStackValidation.candidate_id == candidate["id"]))
        assert row.overall_outcome is None and row.provider_failure["code"] == code
    invalid = update(client, headers, draft, "/stack-candidates", {
        "technologies": [{"technology": key} for key in ("Python", "Spring Boot", "Postgres")],
    }, method="POST")
    assert validate(client, headers, draft, invalid)["outcome"] == "MODIFICATION_REQUIRED"
    assert len(calls) == 1


def test_draft_and_finalization_concurrency_and_role_replacement(api, postgres):
    client, _ = api
    headers, student_id = account(client)
    with ThreadPoolExecutor(max_workers=2) as pool:
        drafts = list(pool.map(lambda _: create_draft(client, headers), range(2)))
    assert drafts[0][1]["id"] == drafts[1][1]["id"]
    first_path, first = drafts[0]
    switched = checked(client.post(PROFILE + "/drafts", headers=headers, json={
        "domain_id": "data_analytics", "role_id": "data_analyst", "expected_version": first["updated_at"],
    }))
    assert switched["id"] == first["id"]
    update(client, headers, first_path, "/technology-preferences", {"preferences": {"R": 0, "SQL": None}})
    _, replacement = prepare_with_replacement(client, headers, first_path)
    assert replacement["revision_number"] == 2
    assert checked(client.get(first_path, headers=headers))["revision"]["status"] == "abandoned"
    draft, _, candidate = prepare(client, headers)
    assert validate(client, headers, draft, candidate)["outcome"] == "ACCEPTED"
    preview = complete_ratings(client, headers, draft, candidate)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: checked(client.post(draft + "/finalize", headers=headers,
                                                             json=confirmation(preview))), range(2)))
    assert results[0] == results[1]
    with Session(postgres) as db:
        revisions = db.scalars(select(TechnicalProfileRevision).where(TechnicalProfileRevision.student_id == student_id)).all()
        assert {item.status for item in revisions} == {"abandoned", "finalized"}
        assert db.scalar(select(func.count(ConfirmedTechnologyStack.id)).where(
            ConfirmedTechnologyStack.profile_revision_id == replacement["id"],
        )) == 1


def prepare_with_replacement(client, headers, previous):
    replacement = checked(client.post(PROFILE + "/drafts", headers=headers, json={
        "domain_id": "web_development", "role_id": "backend_developer",
        "expected_version": version(client, headers, previous),
    }))
    return PROFILE + "/drafts/" + replacement["id"], replacement


def test_authoritative_account_and_student_role(api, postgres):
    client, _ = api
    assert client.get(STATUS, headers=bearer(create_access_token(student_id="missing", role="student"))).status_code == 401
    _, student_id = account(client)
    assert client.get("/api/intelligence/admin/students",
                      headers=bearer(create_access_token(student_id=student_id, role="admin"))).status_code == 403
    with Session(postgres) as db, db.begin():
        db.scalar(select(User).where(User.student_id == student_id)).role = "admin"
    assert client.get(STATUS, headers=bearer(create_access_token(student_id=student_id, role="admin"))).status_code == 403


def test_revision_replacement_and_atomic_rollback_after_snapshot_write(api, postgres, monkeypatch):
    client, _ = api
    headers, student_id = account(client)
    draft, _, candidate = prepare(client, headers)
    assert validate(client, headers, draft, candidate)["outcome"] == "ACCEPTED"
    original = checked(client.post(draft + "/finalize", headers=headers,
                                  json=confirmation(complete_ratings(client, headers, draft, candidate))))
    draft, second, second_candidate = prepare(client, headers, role="frontend_developer")
    assert validate(client, headers, draft, second_candidate)["outcome"] == "ACCEPTED"
    payload = confirmation(complete_ratings(client, headers, draft, second_candidate))
    with monkeypatch.context() as patch:
        def fail_after_writes(*_args):
            raise HTTPException(503, "Fixture rollback")
        patch.setattr(technical_onboarding, "finalized_view", fail_after_writes)
        checked(client.post(draft + "/finalize", headers=headers, json=payload), 503)
    with Session(postgres) as db:
        assert db.get(TechnicalProfileRevision, second["id"]).status == "draft"
        assert db.scalar(select(ConfirmedTechnologyStack).where(
            ConfirmedTechnologyStack.profile_revision_id == second["id"],
        )) is None
        assert db.scalar(select(func.count(ApplicableSkillSnapshot.id)).join(
            TechnicalProfileRevision, ApplicableSkillSnapshot.profile_revision_id == TechnicalProfileRevision.id,
        ).where(TechnicalProfileRevision.student_id == student_id)) == 1
    replacement = checked(client.post(draft + "/finalize", headers=headers, json=payload))
    history = checked(client.get(PROFILE + "/history", headers=headers))
    assert history[0] == replacement
    assert history[1]["revision"]["status"] == "superseded" and history[1]["skills"] == original["skills"]


def test_changed_preference_during_contextual_validation_is_stale(api, monkeypatch):
    client, sessions = api
    headers, _ = account(client)
    draft, _, candidate = prepare(client, headers, custom=["Python", "Django", "Postgres"])

    def mutate(_payload):
        assert not any(db.in_transaction() for db in sessions)
        update(client, headers, draft, "/technology-preferences", {"preferences": {"Postgres": 5}})

    monkeypatch.setattr(technology_stack_validation, "get_ai_service", lambda: ReviewProvider(callback=mutate))
    stale = validate(client, headers, draft, candidate)
    assert stale["stale"] is True
    preview = checked(client.get(draft + "/applicable-skills", headers=headers))
    assert not preview["ready"] and "STALE_CANDIDATE" in {issue["code"] for issue in preview["issues"]}
    assert validate(client, headers, draft, candidate, 409)["detail"]["code"] == "STALE_CANDIDATE"


def test_strict_ratings_and_invalid_domain_and_ownership(api):
    client, _ = api
    owner, _ = account(client)
    visitor, _ = account(client)
    for domain, role in (("software_development", "backend_developer"), ("web_development", "data_analyst"),
                         ("web_development", "unknown")):
        checked(client.post(PROFILE + "/drafts", headers=owner, json={"domain_id": domain, "role_id": role}), 422)
    draft, _, candidate = prepare(client, owner)
    outsider, _ = create_draft(client, visitor)
    update(client, visitor, outsider, f"/stack-candidates/{candidate['id']}/validate", {}, 404, "POST")
    item = update(client, owner, draft, "/additional-inputs", {"label": "PostgreSQL"}, 201, "POST")
    update(client, visitor, outsider, f"/additional-inputs/{item['id']}/validate", {}, 404, "POST")
    for value in (True, 1.5, -1, 6):
        update(client, owner, draft, "/technology-preferences", {"preferences": {"Python": value}}, 422)
    update(client, owner, draft, "/technology-preferences", {"preferences": {"Postgres": 1, "PostgreSQL": 2}}, 422)
    saved = update(client, owner, draft, "/technology-preferences", {"preferences": {"Postgres": 0, "Python": None}})
    ratings = {item["technology_id"]: item["self_rating"] for item in saved["preferences"]}
    assert ratings["postgresql"] == 0 and ratings["python"] is None


def test_additional_scope_capacity_and_semantic_duplicate(api, monkeypatch):
    client, _ = api
    headers, _ = account(client)
    draft, _, stack = prepare(client, headers, role="data_analyst")
    assert validate(client, headers, draft, stack)["outcome"] == "ACCEPTED"

    class AdditionalReviews(ReviewProvider):
        async def generate_json(self, prompt, instructions):
            result = await super().generate_json(prompt, instructions)
            finding = result["additional_skill_suggestions"][0]
            if finding["name"] == "Sampling bias diagnostics":
                finding["suggested_importance"] = "INTERMEDIATE"
            if finding["name"] == "Exploratory data investigation":
                finding.update(kind="ROLE_SKILL", reference_id="data_analyst_exploratory_data_analysis", suggested_importance=None)
            return result

    monkeypatch.setattr(technology_stack_validation, "get_ai_service", AdditionalReviews)

    def review(label):
        item = update(client, headers, draft, "/additional-inputs", {"label": label, "self_rating": 1}, 201, "POST")
        path = f"/additional-inputs/{item['id']}"
        return path, update(client, headers, draft, path + "/validate", {}, method="POST")

    duplicate_path, duplicate = review("Exploratory data investigation")
    assert duplicate["classification"] == "ROLE_SKILL" and duplicate["importance"] is None
    assert update(client, headers, draft, duplicate_path + "/scope", {"excluded": False})["status"] == "advisory"
    path, _ = review("Sampling bias diagnostics")
    assert update(client, headers, draft, path + "/scope", {"excluded": False})["status"] == "approved"
    path, _ = review("Geo-spatial narrative review")
    error = update(client, headers, draft, path + "/scope", {"excluded": False}, 409)
    assert error["detail"]["issues"][0]["code"] == "capacity_conflict"
    assert error["detail"]["issues"][0]["skill_ids"]
    update(client, headers, draft, path + "/scope", {"excluded": True})
    preview = complete_ratings(client, headers, draft, stack)
    assert preview["ready"] and sum(skill["source"] == "ADDITIONAL" for skill in preview["skills"]) == 1

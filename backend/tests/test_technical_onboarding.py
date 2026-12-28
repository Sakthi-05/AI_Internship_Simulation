"""Authenticated Step 1.6 workflows on disposable PostgreSQL."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
from uuid import UUID, uuid4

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
    TechnologyStackCandidate, TechnologyStackValidation, User,
)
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
                    "stack_first_onboarding_001",
                    "weighted_baseline_001", "baseline_results_progress_001", "workplace_reservations_001", "workplace_behaviour_001",
                    "communication_context_001", "1475089d8238", "merge_workplace_comms_001",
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


CONFIG = PROFILE + "/configuration"


def setup_goal(client, headers, monkeypatch):
    from test_stack_first_onboarding import GOAL, ReviewProvider
    from app.services import stack_first_review

    monkeypatch.setattr(stack_first_review, "get_ai_service", ReviewProvider)
    checked(client.post(GOAL, headers=headers))


def select_domain(client, headers, domain="web_development", previous=None):
    return checked(client.put(CONFIG + "/domain", headers=headers, json={
        "domain_id": domain, "expected_version": previous,
    }))


def select_popular(client, headers, role="backend_developer"):
    domain = "data_analytics" if role == "data_analyst" else "mobile_app_development" if role == "mobile_app_developer" else "web_development"
    current = checked(client.get(CONFIG, headers=headers))["draft"]
    draft = select_domain(client, headers, domain, current["expected_version"] if current else None)
    template = next(item for item in TEMPLATES if item.role_id == role)
    return checked(client.post(CONFIG + "/stack", headers=headers, json={
        "template_id": template.id, "expected_version": draft["expected_version"],
    }))


def bound_token(candidate):
    return {key: candidate[key] for key in ("candidate_id", "validation_id", "expected_version")}


def confirm_and_rate(client, headers, candidate):
    checked(client.post(CONFIG + "/stack/confirm", headers=headers, json=bound_token(candidate)))
    return checked(client.put(CONFIG + "/ratings", headers=headers, json=bound_token(candidate) | {
        "ratings": [{"skill_id": skill["id"], "rating": 1} for skill in candidate["skills"]],
    }))


@pytest.mark.parametrize("role", (
    "frontend_developer", "backend_developer", "full_stack_developer", "data_analyst", "mobile_app_developer",
))

def test_all_five_authenticated_role_workflows(api, postgres, role, monkeypatch):
    from app.services import stack_first_review
    client, _ = api
    headers, student_id = account(client)
    setup_goal(client, headers, monkeypatch)
    monkeypatch.setattr(stack_first_review, "get_ai_service", lambda: pytest.fail("Template must not call Gemini"))
    candidate = select_popular(client, headers, role)
    assert candidate["status"] == "accepted" and candidate["role_id"] == role and not candidate["confirmed"]
    checked(client.post(CONFIG + "/finalize", headers=headers, json=bound_token(candidate)), 409)
    rated = confirm_and_rate(client, headers, candidate)
    assert checked(client.get(CONFIG, headers=headers))["next_action"] == "finalize_profile"
    result = checked(client.post(CONFIG + "/finalize", headers=headers, json=bound_token(rated)))
    assert result["baseline_assessment_required"]
    assert {skill["id"] for skill in result["skills"]} == set(rated["ratings"])
    assert checked(client.post(CONFIG + "/finalize", headers=headers, json=bound_token(rated))) == result
    assert checked(client.get(PROFILE, headers=headers))["finalized"] == result
    assert checked(client.get(CONFIG, headers=headers))["next_action"] == "prepare_baseline"
    with Session(postgres) as db:
        assert db.scalar(select(func.count(AssessmentAttempt.id)).where(AssessmentAttempt.student_id == student_id)) == 0
        assert len(db.get(ApplicableSkillSnapshot, result["snapshot_id"]).skills) == len(candidate["skills"])
    checked(client.put(CONFIG + "/ratings", headers=headers, json=bound_token(rated) | {
        "ratings": [{"skill_id": candidate["skills"][0]["id"], "rating": 1}],
    }), 409)



def test_custom_stack_and_advisory_requires_explicit_scope_approval(api, monkeypatch):
    from test_stack_first_onboarding import ReviewProvider, custom_stack
    from app.services import stack_first_review
    client, sessions = api
    headers, _ = account(client)
    setup_goal(client, headers, monkeypatch)

    class Provider(ReviewProvider):
        async def generate_json(self, prompt, instructions):
            assert not any(db.in_transaction() for db in sessions)
            return await super().generate_json(prompt, instructions)

    provider = Provider()
    monkeypatch.setattr(stack_first_review, "get_ai_service", lambda: provider)
    draft = select_domain(client, headers)
    candidate = checked(custom_stack(client, headers, draft))
    assert candidate["status"] == "accepted" and not candidate["confirmed"]
    assert len(provider.calls) == 2 and "proposed_scope" in provider.calls[-1]
    assert checked(custom_stack(client, headers, candidate)) == candidate
    assert len(provider.calls) == 2
    checked(client.post(CONFIG + "/finalize", headers=headers, json=bound_token(candidate)), 409)
    rated = confirm_and_rate(client, headers, candidate)
    finalized = checked(client.post(CONFIG + "/finalize", headers=headers, json=bound_token(rated)))
    assert {item["id"] for item in finalized["skills"]} == {item["id"] for item in candidate["skills"]}


def test_legacy_bypasses_cross_owner_and_stale_confirmation(api, postgres, monkeypatch):
    client, _ = api
    owner, student_id = account(client)
    intruder, _ = account(client)
    with Session(postgres) as db, db.begin():
        db.add(AssessmentAttempt(student_id=student_id, started_at=datetime.now(timezone.utc), status="in_progress"))
        profile = db.scalar(select(StudentProfile).where(StudentProfile.student_id == student_id))
        profile.last_assessed_at = datetime.now(timezone.utc)
    setup_goal(client, owner, monkeypatch)
    candidate = select_popular(client, owner)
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
    assert checked(client.get(CONFIG, headers=intruder))["draft"] is None
    checked(client.post(CONFIG + "/stack/confirm", headers=intruder, json=bound_token(candidate)), 409)
    checked(client.post(CONFIG + "/finalize", headers=owner, json=bound_token(candidate) | {"approved": True}), 422)
    rated = confirm_and_rate(client, owner, candidate)
    replacement = select_domain(client, owner, "data_analytics", rated["expected_version"])
    assert not replacement.get("candidate_id")
    checked(client.post(CONFIG + "/finalize", headers=owner, json=bound_token(rated)), 409)
    with Session(postgres) as db:
        assert db.scalar(select(AssessmentAttempt.status).where(AssessmentAttempt.student_id == student_id)) == "in_progress"


@pytest.mark.parametrize("provider_output,code", [(TimeoutError(), "PROVIDER_TIMEOUT"), ({}, "INVALID_AI_RESPONSE")])

def test_provider_failures_are_persisted_without_approval(api, postgres, monkeypatch, provider_output, code):
    from test_stack_first_onboarding import ReviewProvider, custom_stack
    from app.services import stack_first_review
    client, _ = api
    headers, student_id = account(client)
    setup_goal(client, headers, monkeypatch)
    provider = ReviewProvider("unavailable" if isinstance(provider_output, TimeoutError) else "invalid")
    monkeypatch.setattr(stack_first_review, "get_ai_service", lambda: provider)
    draft = select_domain(client, headers)
    failure = checked(custom_stack(client, headers, draft), 503)
    assert failure["detail"]["code"] == code and failure["detail"]["retryable"]
    assert len(provider.calls) == (1 if code == "PROVIDER_TIMEOUT" else 2)
    resumed = checked(client.get(CONFIG, headers=headers))
    assert resumed["next_action"] == "select_stack" and not resumed["draft"].get("candidate_id")
    with Session(postgres) as db:
        assert db.scalar(select(func.count(TechnologyStackValidation.id)).join(TechnologyStackCandidate).join(
            TechnicalProfileRevision).where(TechnicalProfileRevision.student_id == student_id)) == 0
    assert checked(custom_stack(client, headers, draft, "Flutter, Dart"))["status"] == "rejected"
    assert len(provider.calls) == (1 if code == "PROVIDER_TIMEOUT" else 2)



def test_draft_and_finalization_concurrency_and_role_replacement(api, postgres, monkeypatch):
    client, _ = api
    headers, student_id = account(client)
    setup_goal(client, headers, monkeypatch)
    with ThreadPoolExecutor(max_workers=2) as pool:
        drafts = list(pool.map(lambda _: select_domain(client, headers), range(2)))
    assert drafts[0]["revision_id"] == drafts[1]["revision_id"]
    original = select_popular(client, headers, "frontend_developer")
    candidate = select_popular(client, headers, "backend_developer")
    assert candidate["revision_id"] != original["revision_id"]
    checked(client.post(CONFIG + "/stack/confirm", headers=headers, json=bound_token(original)), 409)
    rated = confirm_and_rate(client, headers, candidate)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: checked(client.post(CONFIG + "/finalize", headers=headers,
                                                             json=bound_token(rated))), range(2)))
    assert results[0] == results[1]
    with Session(postgres) as db:
        revisions = db.scalars(select(TechnicalProfileRevision).where(TechnicalProfileRevision.student_id == student_id)).all()
        assert {item.status for item in revisions} == {"abandoned", "finalized"}
        assert db.scalar(select(func.count(ConfirmedTechnologyStack.id)).where(
            ConfirmedTechnologyStack.profile_revision_id == UUID(candidate["revision_id"]),
        )) == 1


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
    from app.services import stack_first_onboarding
    client, _ = api
    headers, student_id = account(client)
    setup_goal(client, headers, monkeypatch)
    first = confirm_and_rate(client, headers, select_popular(client, headers))
    original = checked(client.post(CONFIG + "/finalize", headers=headers, json=bound_token(first)))
    second = confirm_and_rate(client, headers, select_popular(client, headers, "frontend_developer"))
    with monkeypatch.context() as patch:
        def fail_after_writes(*_args):
            raise HTTPException(503, "Fixture rollback")
        patch.setattr(stack_first_onboarding.profiles, "finalized_view", fail_after_writes)
        checked(client.post(CONFIG + "/finalize", headers=headers, json=bound_token(second)), 503)
    with Session(postgres) as db:
        assert db.get(TechnicalProfileRevision, second["revision_id"]).status == "draft"
        assert db.scalar(select(func.count(ApplicableSkillSnapshot.id)).join(
            TechnicalProfileRevision, ApplicableSkillSnapshot.profile_revision_id == TechnicalProfileRevision.id,
        ).where(TechnicalProfileRevision.student_id == student_id)) == 1
    assert checked(client.get(CONFIG, headers=headers))["draft"]["confirmed"]
    replacement = checked(client.post(CONFIG + "/finalize", headers=headers, json=bound_token(second)))
    history = checked(client.get(PROFILE + "/history", headers=headers))
    assert history[0] == replacement
    assert history[1]["revision"]["status"] == "superseded" and history[1]["skills"] == original["skills"]



def test_changed_preference_during_contextual_validation_is_stale(api, monkeypatch):
    from test_stack_first_onboarding import ReviewProvider, custom_stack
    from app.services import stack_first_review
    client, sessions = api
    headers, _ = account(client)
    setup_goal(client, headers, monkeypatch)
    draft = select_domain(client, headers)

    class Provider(ReviewProvider):
        async def generate_json(self, prompt, instructions):
            assert not any(db.in_transaction() for db in sessions)
            if not self.calls:
                select_domain(client, headers, "data_analytics", draft["expected_version"])
            return await super().generate_json(prompt, instructions)

    monkeypatch.setattr(stack_first_review, "get_ai_service", Provider)
    assert checked(custom_stack(client, headers, draft), 409)["detail"]["code"] == "STALE_DRAFT"
    current = checked(client.get(CONFIG, headers=headers))
    assert current["next_action"] == "select_stack" and current["draft"]["domain_id"] == "data_analytics"
    assert not current["draft"].get("candidate_id")



def test_strict_ratings_and_invalid_domain_and_ownership(api, monkeypatch):
    client, _ = api
    owner, _ = account(client)
    visitor, _ = account(client)
    setup_goal(client, owner, monkeypatch)
    setup_goal(client, visitor, monkeypatch)
    checked(client.put(CONFIG + "/domain", headers=owner, json={"domain_id": "unknown"}), 422)
    draft = select_domain(client, owner)
    checked(client.post(CONFIG + "/stack", headers=owner, json={
        "template_id": "flutter_mobile", "expected_version": draft["expected_version"],
    }), 422)
    candidate = select_popular(client, owner)
    select_popular(client, visitor)
    checked(client.post(CONFIG + "/stack/confirm", headers=visitor, json=bound_token(candidate)), 409)
    checked(client.post(CONFIG + "/stack/confirm", headers=owner, json=bound_token(candidate)))
    for value in (True, 1.5, -1, 6, "3"):
        checked(client.put(CONFIG + "/ratings", headers=owner, json=bound_token(candidate) | {
            "ratings": [{"skill_id": candidate["skills"][0]["id"], "rating": value}],
        }), 422)
    assert not checked(client.get(CONFIG, headers=owner))["draft"]["ratings"]
    assert len(confirm_and_rate(client, owner, candidate)["ratings"]) == len(candidate["skills"])



def test_additional_scope_capacity_and_semantic_duplicate(api, monkeypatch):
    from test_stack_first_onboarding import ReviewProvider, custom_stack
    from app.services import stack_first_review
    client, _ = api
    headers, _ = account(client)
    setup_goal(client, headers, monkeypatch)
    draft = select_domain(client, headers)

    class Provider(ReviewProvider):
        count = 13
        duplicate = False

        async def generate_json(self, prompt, instructions):
            result = await super().generate_json(prompt, instructions)
            if "skills" in result:
                sample = result["skills"][0]
                result["skills"] = result["skills"] + [
                    sample | {"name": f"REST evidence {index}"} for index in range(self.count - 3)
                ]
                if self.duplicate:
                    result["skills"][1] = sample
            return result

    provider = Provider()
    monkeypatch.setattr(stack_first_review, "get_ai_service", lambda: provider)
    over = checked(custom_stack(client, headers, draft))
    assert over["status"] == "requires_revision" and "twelve" in over["feedback"]
    assert not checked(client.get(CONFIG, headers=headers))["draft"].get("candidate_id")
    provider.count = 3
    provider.duplicate = True
    assert checked(custom_stack(client, headers, draft), 503)["detail"]["code"] == "INVALID_AI_RESPONSE"
    provider.duplicate = False
    candidate = checked(custom_stack(client, headers, draft))
    assert candidate["status"] == "accepted"
    assert len(confirm_and_rate(client, headers, candidate)["ratings"]) == len(candidate["skills"])

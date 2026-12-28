"""Phase 1.5 schema, PostgreSQL migrations and compatibility."""

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from pydantic import ValidationError
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session, configure_mappers

from app import models
from app.core.config import settings
from app.core.database import Base
from app.schemas.baseline_snapshot import BaselineQuestionSnapshot, PrivateBaselineSnapshot


BACKEND = Path(__file__).resolve().parents[1]
HEAD = "phase1_persistence_001"
PREVIOUS = "sprint_blocked_status_001"
CURRENT = "merge_workplace_comms_001"
MERGE_PARENTS = ("1475089d8238", "workplace_behaviour_001")
NEW_TABLES = {
    "technical_profile_revisions", "technical_technology_preferences", "technical_skill_ratings",
    "technology_stack_candidates", "technology_stack_validations", "confirmed_technology_stacks",
    "technical_additional_inputs", "applicable_skill_snapshots", "applicable_skill_snapshot_entries",
}
VERSIONS = {"catalogue_version": "1.0.0", "skill_catalogue_version": "1.0.0", "technology_catalogue_version": "1.0.0"}
FINGERPRINT = "a" * 64


def migration_config():
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    return cfg


def test_phase1_models_register_with_one_migration_head():
    configure_mappers()
    assert NEW_TABLES <= set(Base.metadata.tables)
    graph = ScriptDirectory.from_config(migration_config())
    assert graph.get_heads() == [CURRENT]
    assert graph.get_revision(CURRENT).down_revision == MERGE_PARENTS
    assert graph.get_revision("weighted_baseline_001").down_revision == "stack_first_onboarding_001"
    assert graph.get_revision("phase2_blueprints_001").down_revision == HEAD
    assert graph.get_revision(HEAD).down_revision == PREVIOUS
    assert inspect(models.AssessmentAnswer).relationships["attempt"].mapper.class_ is models.AssessmentAttempt
    assert inspect(models.AssessmentAttempt).relationships["skill_snapshot"].mapper.class_ is models.ApplicableSkillSnapshot


def make_question(number=1):
    return {
        "question_id": f"question-{number}", "display_order": number, "prompt": "Fixture prompt",
        "options": [{"id": key, "text": f"Option {key}"} for key in "abcd"], "correct_option_id": "a",
        "explanation": "Fixture explanation", "primary_skill_id": "backend_api_development",
        "importance": "CRITICAL", "weight": 3, "complexity": "FOUNDATIONAL",
    }


@pytest.mark.parametrize("changes", [
    {"options": [{"id": "a", "text": "Only one"}]}, {"correct_option_id": "unknown"},
    {"secondary_skill_ids": ["backend_api_development"]}, {"complexity": "ADVANCED"},
])
def test_private_snapshot_rejects_invalid_structure(changes):
    with pytest.raises(ValidationError):
        BaselineQuestionSnapshot.model_validate(make_question() | changes)


def test_private_snapshot_keeps_answers_and_order_for_storage():
    records = [make_question(number) for number in range(1, 25)]
    snapshot = PrivateBaselineSnapshot(snapshot_version="2", questions=records)
    assert snapshot.model_dump(mode="json")["questions"][0]["correct_option_id"] == "a"
    with pytest.raises(ValidationError, match="assessment methodology"):
        PrivateBaselineSnapshot(snapshot_version="2", questions=[records[0] | {"weight": 1}, *records[1:]])
    with pytest.raises(ValidationError, match="Duplicate question IDs"):
        PrivateBaselineSnapshot(snapshot_version="2", questions=records[:-1] + [records[0]])


def disposable_engine(monkeypatch, database_name):
    configured = os.getenv("PHASE15_TEST_DATABASE_URL")
    if not configured:
        pytest.skip("Set PHASE15_TEST_DATABASE_URL to the dedicated Phase 1.5 PostgreSQL test cluster")
    url = make_url(configured)
    if (
        url.drivername != "postgresql+psycopg" or url.host != "127.0.0.1"
        or url.database != "aiwse_phase15_upgrade_test" or url.username != "phase15"
        or not url.port or url.port == 5432
    ):
        pytest.fail("Refusing migration tests outside the dedicated disposable PostgreSQL endpoint")
    url = url.set(database=database_name)
    engine = create_engine(url)
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT current_database()")) == database_name
        assert inspect(connection).get_table_names() == []
    monkeypatch.setattr(settings, "DATABASE_URL", url.render_as_string(hide_password=False))
    return engine


def legacy_rows(engine):
    statements = [
        ("users", "INSERT INTO users(id, email, password_hash, full_name, student_id) VALUES (:id, 'phase15@invalid.test', 'fixture', 'Legacy', 'legacy')"),
        ("student_profiles", "INSERT INTO student_profiles(id, student_id, domain, role, technical_domain_id) "
         "VALUES (:id, 'legacy', 'Education', 'Legacy Role', 'software_development')"),
        ("student_technical_technology_ratings", "INSERT INTO student_technical_technology_ratings "
         "(id, student_id, technical_domain_id, technology_id, self_rating) VALUES (:id, 'legacy', 'software_development', 'python', 1)"),
        ("skills", "INSERT INTO skills(id, name) VALUES (:id, 'Legacy Skill')"),
        ("student_skills", "INSERT INTO student_skills(id, student_id, skill_id, self_rating) VALUES (:id, 'legacy', :skill_id, 1)"),
        ("assessment_questions", "INSERT INTO assessment_questions(id, prompt, competency) VALUES (:id, 'Legacy prompt', 'legacy')"),
        ("assessment_attempts", "INSERT INTO assessment_attempts(id, student_id, status, started_at, overall_score, assessment_snapshot) "
         "VALUES (:id, 'legacy', 'completed', now(), 71.5, jsonb_build_object('original', true))"),
        ("assessment_answers", "INSERT INTO assessment_answers(id, attempt_id, question_id, response, competency) "
         "VALUES (:id, :attempt_id, :question_id, 'legacy response', 'legacy')"),
    ]
    ids = {}
    with engine.begin() as connection:
        for name, statement in statements:
            ids[name] = uuid4()
            connection.execute(text(statement), {
                "id": ids[name], "skill_id": ids.get("skills"), "attempt_id": ids.get("assessment_attempts"),
                "question_id": ids.get("assessment_questions"),
            })
        for _ in range(2):
            connection.execute(text(
                "INSERT INTO assessment_attempts(id, student_id, started_at) VALUES (:id, 'legacy', now())"
            ), {"id": uuid4()})
        connection.execute(text(statements[-1][1]), {
            "id": uuid4(), "attempt_id": ids["assessment_attempts"], "question_id": ids["assessment_questions"],
        })


def assert_legacy_rows(connection, upgraded):
    profile = connection.execute(text("SELECT domain, role, technical_domain_id FROM student_profiles")).one()
    assert tuple(profile) == ("Education", "Legacy Role", "software_development")
    assert connection.scalar(text("SELECT email FROM users")) == "phase15@invalid.test"
    assert connection.scalar(text("SELECT name FROM skills")) == "Legacy Skill"
    assert connection.scalar(text("SELECT self_rating FROM student_skills")) == 1
    assert connection.scalar(text("SELECT self_rating FROM student_technical_technology_ratings")) == 1
    result = connection.execute(text(
        "SELECT overall_score, assessment_snapshot FROM assessment_attempts WHERE status = 'completed'"
    )).one()
    assert tuple(result) == (71.5, {"original": True})
    assert connection.scalar(text("SELECT count(*) FROM assessment_attempts WHERE status = 'in_progress'")) == 2
    assert connection.scalars(text("SELECT response FROM assessment_answers")).all() == ["legacy response"] * 2
    if upgraded:
        assert connection.scalar(text("SELECT count(*) FROM assessment_attempts WHERE record_format = 'legacy'")) == 3
        assert connection.scalar(text("SELECT count(*) FROM assessment_answers WHERE record_format = 'legacy'")) == 2


def add(session, model, **fields):
    row = model(**fields)
    session.add(row)
    session.flush()
    return row


def reject(session, model, constraint, **fields):
    with pytest.raises(IntegrityError, match=constraint), session.begin_nested():
        add(session, model, **fields)


def exercise_v2(session):
    now = datetime.now(timezone.utc) + timedelta(seconds=1)
    add(session, models.StudentProfile, student_id="second")
    add(session, models.StudentProfile, student_id="third")
    revision = {
        "domain_id": "web_development", "role_id": "backend_developer", "domain_label": "Web Development",
        "role_label": "Backend Developer", "rating_semantics_version": "preference-v2", **VERSIONS,
    }
    first = add(session, models.TechnicalProfileRevision, student_id="legacy", revision_number=1,
                status="superseded", finalized_at=now, **revision)
    current = add(session, models.TechnicalProfileRevision, student_id="legacy", revision_number=2,
                  status="finalized", finalized_at=now, **revision)
    draft = add(session, models.TechnicalProfileRevision, student_id="legacy", revision_number=3, **revision)
    other = add(session, models.TechnicalProfileRevision, student_id="second", revision_number=1,
                **(revision | {"technology_catalogue_version": "2.0.0"}))
    assert first.profile.student_id == current.profile.student_id == draft.profile.student_id
    assert other.technology_catalogue_version == "2.0.0"
    reject(session, models.TechnicalProfileRevision, "uq_technical_revision_current", student_id="legacy",
           revision_number=4, status="finalized", finalized_at=now, **revision)
    reject(session, models.TechnicalProfileRevision, "uq_technical_revision_draft", student_id="legacy", revision_number=4, **revision)
    reject(session, models.TechnicalProfileRevision, "fk", student_id="missing", revision_number=1, **revision)

    preference = {"profile_revision_id": current.id, "rating_semantics_version": current.rating_semantics_version,
                  "resolution_status": "recognized"}
    for rating in range(6):
        assert add(session, models.TechnicalTechnologyPreference, technology_id=f"technology-{rating}",
                   self_rating=rating, **preference).self_rating == rating
    assert add(session, models.TechnicalTechnologyPreference, technology_id="unrated", **preference).self_rating is None
    add(session, models.TechnicalTechnologyPreference, original_label="Unknown", normalized_label="unknown",
        **(preference | {"resolution_status": "unresolved"}))
    reject(session, models.TechnicalTechnologyPreference, "uq_technology_preference_canonical",
           technology_id="technology-0", self_rating=1, **preference)
    reject(session, models.TechnicalTechnologyPreference, "ck_technology_preference_rating",
           technology_id="invalid", self_rating=6, **preference)
    skill_rating = {"profile_revision_id": current.id, "rating_semantics_version": current.rating_semantics_version,
                    "skill_catalogue_version": "1.0.0", "skill_source": "ROLE_SPECIFIC"}
    for rating in range(6):
        add(session, models.TechnicalSkillRating, skill_id=f"skill-{rating}", self_rating=rating, **skill_rating)
    reject(session, models.TechnicalSkillRating, "uq_technical_skill_rating", skill_id="skill-1", self_rating=0, **skill_rating)
    reject(session, models.TechnicalSkillRating, "ck_technical_skill_rating_range", skill_id="invalid", self_rating=-1, **skill_rating)

    evidence = {"source": "custom", "domain_id": "web_development", "role_id": "backend_developer",
                "submitted_choices": [{"technology": "Postgres"}],
                "normalized_choices": [{"technology_id": "postgresql", "purposes": ["server_persistence"]}],
                "supporting_dependencies": ["Local database"], "preference_snapshot": {"postgresql": 0},
                "catalogue_versions": VERSIONS, "fingerprint": FINGERPRINT}
    stack = add(session, models.TechnologyStackCandidate, profile_revision_id=current.id, **evidence)
    another = add(session, models.TechnologyStackCandidate, profile_revision_id=other.id, **evidence)
    validation = {
        "candidate_id": stack.id, "candidate_fingerprint": FINGERPRINT, "deterministic_passed": True,
        "deterministic_findings": {"issues": []},
    }
    accepted = add(session, models.TechnologyStackValidation, contextual_state="NOT_REQUIRED", overall_outcome="ACCEPTED", **validation)
    failed = add(session, models.TechnologyStackValidation, contextual_state="TIMEOUT", provider_failure={"code": "TIMEOUT"}, **validation)
    rejected = add(session, models.TechnologyStackValidation, contextual_state="NOT_RUN", overall_outcome="REJECTED",
                   **(validation | {"deterministic_passed": False}))
    reject(session, models.TechnologyStackValidation, "ck_stack_validation_approval|ck_stack_validation_provider_state",
           contextual_state="TIMEOUT", provider_failure={"code": "TIMEOUT"}, overall_outcome="ACCEPTED", **validation)
    reject(session, models.TechnologyStackValidation, "ck_stack_validation_approval",
           contextual_state="COMPLETED", contextual_findings={"fixture": True}, contextual_outcome="REJECTED",
           overall_outcome="ACCEPTED", **validation)
    confirmation = {"profile_revision_id": current.id, "candidate_id": stack.id,
                    "validation_id": accepted.id, "candidate_fingerprint": FINGERPRINT}
    for invalid in (failed, rejected):
        reject(session, models.ConfirmedTechnologyStack, "fk_confirmed_stack_successful_validation",
               **(confirmation | {"validation_id": invalid.id}))
    reject(session, models.ConfirmedTechnologyStack, "fk_confirmed_stack_owned_candidate",
           **(confirmation | {"profile_revision_id": other.id}))
    reject(session, models.ConfirmedTechnologyStack, "fk_confirmed_stack_successful_validation",
           **(confirmation | {"profile_revision_id": other.id, "candidate_id": another.id}))
    confirmed = add(session, models.ConfirmedTechnologyStack, **confirmation)
    assert confirmed.validation.candidate.submitted_choices == [{"technology": "Postgres"}]
    reject(session, models.ConfirmedTechnologyStack, "uq_confirmed_stack_revision", **confirmation)

    additional = {"profile_revision_id": current.id, "original_label": "Fixture", "normalized_label": "fixture",
                  "skill_id": "backend_fixture", "status": "approved", "classification": "DISTINCT_ADDITIONAL_SKILL",
                  "importance": "OPTIONAL", "validated_at": now, "validation_evidence": {"reviewed": True}}
    add(session, models.TechnicalAdditionalInput, **additional)
    reject(session, models.TechnicalAdditionalInput, "uq_approved_additional_skill",
           **(additional | {"normalized_label": "alternate"}))

    snapshot_fields = {"profile_revision_id": current.id, "confirmed_stack_id": confirmed.id, "role_id": current.role_id,
                       "snapshot_version": "2", "catalogue_versions": VERSIONS}
    snapshot = add(session, models.ApplicableSkillSnapshot, **snapshot_fields)
    reject(session, models.ApplicableSkillSnapshot, "fk_skill_snapshot_owned_stack",
           **(snapshot_fields | {"profile_revision_id": other.id}))
    entry = {"snapshot_id": snapshot.id, "role_id": current.role_id, "skill_id": "backend_stack_postgresql",
             "name": "Historical PostgreSQL label", "description": "Fixture preservation", "skill_source": "STACK_SPECIFIC",
             "importance": "CRITICAL", "assessment_weight": 3, "technology_id": "postgresql",
             "technology_label": "Historic Postgres", "display_order": 1, "self_rating": 1}
    saved_entry = add(session, models.ApplicableSkillSnapshotEntry, **entry)
    assert snapshot.skills[0].technology_label == "Historic Postgres"
    assert saved_entry.assessment_weight == 3
    reject(session, models.ApplicableSkillSnapshotEntry, "uq_snapshot_skill_identity", **(entry | {"display_order": 2}))
    reject(session, models.ApplicableSkillSnapshotEntry, "ck_snapshot_skill_weight",
           **(entry | {"skill_id": "invalid", "display_order": 2, "assessment_weight": 2}))

    fields = {"student_id": current.student_id, "record_format": "baseline_v2", "status": "generation_pending",
              "profile_revision_id": current.id, "skill_snapshot_id": snapshot.id,
              "assessment_spec_version": "2", "scoring_spec_version": "2"}
    pending = add(session, models.AssessmentAttempt, **fields)
    assert pending.started_at is None and pending.raw_correct_count is None
    reject(session, models.AssessmentAttempt, "uq_active_baseline_v2_attempt", **fields)
    reject(session, models.AssessmentAttempt, "fk_assessment_attempt_owned_revision", **(fields | {"student_id": "third"}))
    reject(session, models.AssessmentAttempt, "ck_assessment_attempt_v2_lifecycle",
           **(fields | {"status": "ready", "assessment_snapshot": None}))
    pending.status = "started"
    pending.assessment_snapshot = PrivateBaselineSnapshot(
        snapshot_version="2", questions=[make_question(n) for n in range(1, 25)],
    ).model_dump(mode="json")
    pending.started_at = now
    pending.deadline_at = now + timedelta(minutes=30)
    session.flush()
    answer = {"attempt": pending, "snapshot_question_id": "question-1", "saved_at": now, "selected_option_id": "b"}
    selected = add(session, models.AssessmentAnswer, **answer)
    assert selected.record_format == "baseline_v2" and selected.question_id is None
    reject(session, models.AssessmentAnswer, "uq_baseline_v2_answer_question", **answer)
    add(session, models.AssessmentAnswer, **(answer | {"snapshot_question_id": "question-2", "selected_option_id": None}))
    pending.status = "finalized"
    pending.submission_reason = "expired"
    pending.submitted_at = pending.completed_at = pending.deadline_at
    pending.raw_question_count, pending.raw_correct_count = 24, 0
    pending.weighted_maximum, pending.weighted_earned, pending.weighted_percentage = 65, 0, 0
    pending.foundational_correct = pending.application_correct = pending.analytical_correct = 0
    pending.initial_difficulty = "BEGINNER"
    session.flush()
    assert pending.raw_correct_count == 0 and selected.selected_option_id == "b"
    add(session, models.AssessmentAttempt, **fields)


def test_postgresql_seeded_upgrade_guard_downgrade_and_reapply(monkeypatch):
    engine = disposable_engine(monkeypatch, "aiwse_phase15_upgrade_test")
    cfg = migration_config()
    try:
        command.upgrade(cfg, PREVIOUS)
        legacy_rows(engine)
        command.upgrade(cfg, HEAD)
        with Session(engine) as session:
            assert_legacy_rows(session, upgraded=True)
        # Current ORM mappings include columns introduced after the historical
        # Phase 1.5 revision. Exercise those mappings only at the current head.
        command.upgrade(cfg, "head")
        with Session(engine) as session:
            exercise_v2(session)
            session.rollback()
        command.downgrade(cfg, HEAD)
        with engine.begin() as connection:
            connection.execute(text(
                "INSERT INTO technical_profile_revisions "
                "(id, student_id, revision_number, domain_id, role_id, domain_label, role_label, catalogue_version, "
                "skill_catalogue_version, technology_catalogue_version, rating_semantics_version) "
                "VALUES (:id, 'legacy', 90, 'web_development', 'backend_developer', 'Web Development', "
                "'Backend Developer', '1', '1', '1', '2')"
            ), {"id": uuid4()})
        with pytest.raises(DBAPIError, match="downgrade requires an empty v2 schema"):
            command.downgrade(cfg, PREVIOUS)
        # Delete only the fixture just committed to the dedicated test database.
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM technical_profile_revisions WHERE revision_number = 90"))
        command.downgrade(cfg, PREVIOUS)
        with engine.connect() as connection:
            assert_legacy_rows(connection, upgraded=False)
            assert not (NEW_TABLES & set(inspect(connection).get_table_names()))
        command.upgrade(cfg, HEAD)
        with engine.connect() as connection:
            # Downgrading the workplace lineage leaves the independent
            # communication branch applied.
            assert set(connection.execute(text("SELECT version_num FROM alembic_version")).scalars()) == {
                HEAD, "communication_context_001",
            }
            assert_legacy_rows(connection, upgraded=True)
        command.upgrade(cfg, MERGE_PARENTS[0])
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == MERGE_PARENTS[0]
            assert_legacy_rows(connection, upgraded=True)
        command.upgrade(cfg, "head")
        with engine.connect() as connection:
            assert connection.execute(text("SELECT version_num FROM alembic_version")).scalars().all() == [CURRENT]
            assert_legacy_rows(connection, upgraded=True)
        command.downgrade(cfg, HEAD)
        with engine.connect() as connection:
            assert_legacy_rows(connection, upgraded=True)
            assert "internship_workspaces" not in inspect(connection).get_table_names()
    finally:
        engine.dispose()


def test_postgresql_clean_migration_matches_registered_schema(monkeypatch):
    engine = disposable_engine(monkeypatch, "aiwse_phase15_clean_test")
    try:
        cfg = migration_config()
        command.upgrade(cfg, "baseline_results_progress_001")
        with engine.connect() as connection:
            assert "behaviour" not in {c["name"] for c in inspect(connection).get_columns("workplace_evidence")}
        command.upgrade(cfg, "workplace_reservations_001")
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == "workplace_reservations_001"
            assert any("reserved" in constraint["sqltext"] for constraint in inspect(connection).get_check_constraints("workplace_events"))
        command.upgrade(cfg, MERGE_PARENTS[1])
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == MERGE_PARENTS[1]
        command.upgrade(cfg, "head")
        with engine.connect() as connection:
            schema = inspect(connection)
            assert connection.execute(text("SELECT version_num FROM alembic_version")).scalars().all() == [CURRENT]
            assert {"simulation_id", "idempotency_key", "in_reply_to_id"} <= {
                column["name"] for column in schema.get_columns("messages")
            }
            assert "uq_messages_sender_idempotency" in {
                constraint["name"] for constraint in schema.get_unique_constraints("messages")
            }
            assert next(c for c in schema.get_columns("workplace_evidence") if c["name"] == "behaviour")["nullable"]
            phase2_tables = {
                "internship_blueprints", "internship_workspaces", "internship_sprints", "internship_slots",
                "internship_artifacts", "internship_artifact_versions", "internship_task_operations", "internship_task_specs",
                "internship_progression_events",
            }
            for name in NEW_TABLES | {"assessment_attempts", "assessment_answers"} | phase2_tables:
                table = Base.metadata.tables[name]
                assert {c["name"]: c["nullable"] for c in schema.get_columns(name)} == {
                    column.name: column.nullable for column in table.columns
                }
                assert {c["name"] for c in schema.get_check_constraints(name)} == {
                    c.name for c in table.constraints if c.__class__.__name__ == "CheckConstraint"
                }
    finally:
        engine.dispose()

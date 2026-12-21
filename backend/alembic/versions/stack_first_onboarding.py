"""Persist career-goal approvals and support personalized baseline complexity totals."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "stack_first_onboarding_001"
down_revision = "phase8_telemetry_001"


def upgrade():
    op.add_column("student_profiles", sa.Column("career_goal_review", postgresql.JSONB(), nullable=True))
    _replace_score_constraint(personalized=True)


def downgrade():
    _replace_score_constraint(personalized=False)
    op.drop_column("student_profiles", "career_goal_review")


def _replace_score_constraint(*, personalized):
    bounds = ("foundational_correct BETWEEN 0 AND 12 AND application_correct BETWEEN 0 AND 8 AND "
              "analytical_correct BETWEEN 0 AND 4")
    if personalized:
        bounds = ("foundational_correct BETWEEN 0 AND 24 AND application_correct BETWEEN 0 AND 24 AND "
                  "analytical_correct BETWEEN 0 AND 24 AND (assessment_spec_version = 'baseline-v2.2' OR (" + bounds + "))")
    name = "ck_assessment_attempt_v2_result"
    op.drop_constraint(name, "assessment_attempts", type_="check")
    op.create_check_constraint(
        name, "assessment_attempts",
        "record_format = 'legacy' OR (status = 'finalized' AND "
        "(raw_question_count = 24 AND raw_correct_count BETWEEN 0 AND raw_question_count AND "
        "weighted_maximum BETWEEN 1 AND 72 AND weighted_earned BETWEEN 0 AND weighted_maximum AND "
        "weighted_percentage BETWEEN 0 AND 100 AND " + bounds + " AND "
        "raw_correct_count = foundational_correct + application_correct + analytical_correct AND "
        "initial_difficulty IN ('BEGINNER', 'INTERMEDIATE', 'ADVANCED')) IS TRUE) OR "
        "(status <> 'finalized' AND raw_question_count IS NULL AND raw_correct_count IS NULL AND "
        "weighted_maximum IS NULL AND weighted_earned IS NULL AND weighted_percentage IS NULL AND "
        "foundational_correct IS NULL AND application_correct IS NULL AND analytical_correct IS NULL AND initial_difficulty IS NULL)",
    )

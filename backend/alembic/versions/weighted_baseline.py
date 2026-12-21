"""Allow variable difficulty counts for the weighted baseline methodology."""

from alembic import op
import sqlalchemy as sa


revision = "weighted_baseline_001"
down_revision = "stack_first_onboarding_001"


def _replace_constraint(*, weighted):
    personalized = "'baseline-v2.2', 'baseline-v2.3'" if weighted else "'baseline-v2.2'"
    name = "ck_assessment_attempt_v2_result"
    op.drop_constraint(name, "assessment_attempts", type_="check")
    op.create_check_constraint(
        name, "assessment_attempts",
        "record_format = 'legacy' OR (status = 'finalized' AND "
        "(raw_question_count = 24 AND raw_correct_count BETWEEN 0 AND raw_question_count AND "
        "weighted_maximum BETWEEN 1 AND 72 AND weighted_earned BETWEEN 0 AND weighted_maximum AND "
        "weighted_percentage BETWEEN 0 AND 100 AND foundational_correct BETWEEN 0 AND 24 AND "
        "application_correct BETWEEN 0 AND 24 AND analytical_correct BETWEEN 0 AND 24 AND "
        f"(assessment_spec_version IN ({personalized}) OR "
        "(foundational_correct <= 12 AND application_correct <= 8 AND analytical_correct <= 4)) AND "
        "raw_correct_count = foundational_correct + application_correct + analytical_correct AND "
        "initial_difficulty IN ('BEGINNER', 'INTERMEDIATE', 'ADVANCED')) IS TRUE) OR "
        "(status <> 'finalized' AND raw_question_count IS NULL AND raw_correct_count IS NULL AND "
        "weighted_maximum IS NULL AND weighted_earned IS NULL AND weighted_percentage IS NULL AND "
        "foundational_correct IS NULL AND application_correct IS NULL AND analytical_correct IS NULL AND initial_difficulty IS NULL)",
    )


def upgrade():
    _replace_constraint(weighted=True)


def downgrade():
    if op.get_bind().scalar(sa.text(
        "SELECT EXISTS (SELECT 1 FROM assessment_attempts WHERE assessment_spec_version = 'baseline-v2.3')"
    )):
        raise RuntimeError("Downgrading would make existing weighted baseline attempts unreadable by the old application.")
    _replace_constraint(weighted=False)

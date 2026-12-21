"""Persist the student's explicit continuation from baseline results."""

from alembic import op
import sqlalchemy as sa


revision = "baseline_results_progress_001"
down_revision = "weighted_baseline_001"


def upgrade():
    op.add_column("assessment_attempts", sa.Column("results_continued_at", sa.DateTime(timezone=True), nullable=True))


def downgrade():
    op.drop_column("assessment_attempts", "results_continued_at")

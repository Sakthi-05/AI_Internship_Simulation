"""Record authority and provenance for corrected practical task versions."""

from alembic import op


revision = "phase2_task_corrections_001"
down_revision = "phase2_blueprint_rounds_001"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE internship_progression_events DROP CONSTRAINT ck_internship_progression_kind,
        ADD CONSTRAINT ck_internship_progression_kind
            CHECK (kind IN ('task_evaluation', 'sprint_review', 'task_correction'))
    """)
    op.execute("""
        ALTER TABLE internship_task_operations
        ADD COLUMN correction_event_id UUID REFERENCES internship_progression_events(id)
    """)


def downgrade():
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM internship_progression_events WHERE kind = 'task_correction') THEN
                RAISE EXCEPTION 'Preserve authoritative task correction history before downgrading';
            END IF;
        END $$
    """)
    op.drop_column("internship_task_operations", "correction_event_id")
    op.execute("""
        ALTER TABLE internship_progression_events DROP CONSTRAINT ck_internship_progression_kind,
        ADD CONSTRAINT ck_internship_progression_kind CHECK (kind IN ('task_evaluation', 'sprint_review'))
    """)

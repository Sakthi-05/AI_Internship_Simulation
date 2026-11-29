"""Record authoritative task and sprint progression decisions."""

from alembic import op


revision = "phase2_progression_001"
down_revision = "phase2_tasks_001"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE internship_slots ADD COLUMN assigned_difficulty VARCHAR(20),
        ADD CONSTRAINT ck_internship_slot_difficulty
            CHECK (assigned_difficulty IN ('BEGINNER', 'INTERMEDIATE', 'ADVANCED', 'EXPERT'))
    """)
    op.execute("""
        CREATE TABLE internship_progression_events (
            id UUID PRIMARY KEY,
            workspace_id UUID NOT NULL REFERENCES internship_workspaces(id),
            authority_id UUID NOT NULL,
            kind VARCHAR(30) NOT NULL,
            details JSONB NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_internship_progression_authority UNIQUE (authority_id, kind),
            CONSTRAINT ck_internship_progression_kind CHECK (kind IN ('task_evaluation', 'sprint_review'))
        )
    """)


def downgrade():
    op.drop_table("internship_progression_events")
    op.drop_constraint("ck_internship_slot_difficulty", "internship_slots", type_="check")
    op.drop_column("internship_slots", "assigned_difficulty")

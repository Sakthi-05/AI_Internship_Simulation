"""Add Phase 2 internship workspaces without rewriting legacy simulations."""

from alembic import op


revision = "phase2_workspaces_001"
down_revision = "phase2_blueprints_001"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE internship_workspaces (
            id UUID PRIMARY KEY,
            student_id VARCHAR(100) NOT NULL,
            blueprint_id UUID NOT NULL UNIQUE,
            baseline_attempt_id UUID NOT NULL,
            locked_stack JSONB NOT NULL,
            initial_difficulty VARCHAR(20) NOT NULL,
            status VARCHAR(20) NOT NULL,
            started_at TIMESTAMPTZ NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT fk_workspace_blueprint_scope FOREIGN KEY (blueprint_id, student_id, baseline_attempt_id)
                REFERENCES internship_blueprints(id, student_id, baseline_attempt_id),
            CONSTRAINT ck_workspace_difficulty CHECK (initial_difficulty IN ('BEGINNER', 'INTERMEDIATE', 'ADVANCED')),
            CONSTRAINT ck_workspace_status CHECK (status IN ('active', 'paused', 'sprint_review', 'completed', 'discontinued'))
        )
    """)
    op.execute("""
        CREATE UNIQUE INDEX uq_workspace_student_in_progress ON internship_workspaces(student_id)
        WHERE status IN ('active', 'paused', 'sprint_review')
    """)
    op.execute("""
        CREATE TABLE internship_sprints (
            id UUID PRIMARY KEY,
            workspace_id UUID NOT NULL REFERENCES internship_workspaces(id),
            number INTEGER NOT NULL,
            status VARCHAR(20) NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_workspace_sprint UNIQUE (workspace_id, number),
            CONSTRAINT ck_internship_sprint_number CHECK (number BETWEEN 1 AND 4),
            CONSTRAINT ck_internship_sprint_status CHECK (status IN ('locked', 'active', 'review', 'completed'))
        )
    """)
    op.execute("""
        CREATE UNIQUE INDEX uq_workspace_sprint_in_progress ON internship_sprints(workspace_id)
        WHERE status IN ('active', 'review')
    """)
    op.execute("""
        CREATE TABLE internship_slots (
            id UUID PRIMARY KEY,
            workspace_id UUID NOT NULL,
            sprint_number INTEGER NOT NULL,
            number INTEGER NOT NULL,
            sequence INTEGER NOT NULL,
            framework_slot_id VARCHAR(80) NOT NULL,
            coverage JSONB NOT NULL,
            status VARCHAR(30) NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT fk_internship_slot_sprint FOREIGN KEY (workspace_id, sprint_number)
                REFERENCES internship_sprints(workspace_id, number),
            CONSTRAINT uq_internship_slot_number UNIQUE (workspace_id, sprint_number, number),
            CONSTRAINT uq_internship_slot_sequence UNIQUE (workspace_id, sequence),
            CONSTRAINT uq_internship_framework_slot UNIQUE (workspace_id, framework_slot_id),
            CONSTRAINT ck_internship_slot_number CHECK (number BETWEEN 1 AND 5 AND sequence = (sprint_number - 1) * 5 + number),
            CONSTRAINT ck_internship_slot_status CHECK (status IN (
                'locked', 'eligible', 'generating', 'generation_failed', 'available', 'started',
                'awaiting_evaluation', 'revision_required', 'accepted', 'conditional_pass'
            ))
        )
    """)


def downgrade():
    op.drop_table("internship_slots")
    op.drop_table("internship_sprints")
    op.drop_table("internship_workspaces")

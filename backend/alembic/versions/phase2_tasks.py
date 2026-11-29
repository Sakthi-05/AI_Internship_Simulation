"""Persist independently verified practical tasks and generation attempts."""

from alembic import op


revision = "phase2_tasks_001"
down_revision = "phase2_artifacts_001"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE internship_task_operations (
            id UUID PRIMARY KEY,
            slot_id UUID NOT NULL REFERENCES internship_slots(id),
            status VARCHAR(20) NOT NULL,
            lease_until TIMESTAMPTZ NOT NULL,
            failure_code VARCHAR(60),
            attempts JSONB NOT NULL DEFAULT '[]',
            finished_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT ck_internship_task_operation_status CHECK (status IN ('generating', 'failed', 'published'))
        )
    """)
    op.execute("""
        CREATE UNIQUE INDEX uq_internship_slot_generating_operation ON internship_task_operations(slot_id)
        WHERE status = 'generating'
    """)
    op.execute("""
        CREATE TABLE internship_task_specs (
            id UUID PRIMARY KEY,
            slot_id UUID NOT NULL REFERENCES internship_slots(id),
            operation_id UUID NOT NULL UNIQUE REFERENCES internship_task_operations(id),
            version INTEGER NOT NULL,
            specification_version VARCHAR(40) NOT NULL,
            content JSONB NOT NULL,
            dependency_snapshot JSONB NOT NULL,
            verification JSONB NOT NULL,
            assigned_at TIMESTAMPTZ NOT NULL,
            started_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_internship_task_slot_version UNIQUE (slot_id, version),
            CONSTRAINT uq_internship_task_spec_slot UNIQUE (id, slot_id),
            CONSTRAINT ck_internship_task_version CHECK (version > 0)
        )
    """)
    op.execute("""
        ALTER TABLE internship_artifact_versions ADD CONSTRAINT fk_artifact_task_specification
        FOREIGN KEY (specification_id, slot_id) REFERENCES internship_task_specs(id, slot_id)
    """)


def downgrade():
    op.drop_constraint("fk_artifact_task_specification", "internship_artifact_versions", type_="foreignkey")
    op.drop_table("internship_task_specs")
    op.drop_table("internship_task_operations")

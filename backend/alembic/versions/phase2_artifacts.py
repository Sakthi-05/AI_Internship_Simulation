"""Add the Phase 2 accepted project artifact registry."""

from alembic import op


revision = "phase2_artifacts_001"
down_revision = "phase2_workspaces_001"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE internship_slots ADD CONSTRAINT uq_internship_slot_workspace UNIQUE (id, workspace_id)
    """)
    op.execute("""
        CREATE TABLE internship_artifacts (
            id UUID PRIMARY KEY,
            workspace_id UUID NOT NULL REFERENCES internship_workspaces(id),
            category VARCHAR(40) NOT NULL,
            logical_path VARCHAR(240) NOT NULL,
            latest_accepted_version INTEGER NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT uq_internship_artifact_identity UNIQUE (workspace_id, category, logical_path),
            CONSTRAINT uq_internship_artifact_workspace UNIQUE (id, workspace_id),
            CONSTRAINT ck_internship_artifact_current_version CHECK (latest_accepted_version > 0)
        )
    """)
    op.execute("""
        CREATE TABLE internship_artifact_versions (
            id UUID PRIMARY KEY,
            artifact_id UUID NOT NULL,
            workspace_id UUID NOT NULL,
            slot_id UUID NOT NULL,
            specification_id UUID NOT NULL,
            submission_id UUID NOT NULL,
            evaluation_id UUID NOT NULL,
            version INTEGER NOT NULL,
            content_hash VARCHAR(64),
            capabilities JSONB NOT NULL,
            requirement_refs JSONB NOT NULL,
            accepted_at TIMESTAMPTZ NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT fk_artifact_version_workspace FOREIGN KEY (artifact_id, workspace_id)
                REFERENCES internship_artifacts(id, workspace_id),
            CONSTRAINT fk_artifact_origin_workspace FOREIGN KEY (slot_id, workspace_id)
                REFERENCES internship_slots(id, workspace_id),
            CONSTRAINT uq_internship_artifact_version UNIQUE (artifact_id, version),
            CONSTRAINT uq_internship_artifact_evaluation UNIQUE (artifact_id, evaluation_id),
            CONSTRAINT ck_internship_artifact_version CHECK (version > 0)
        )
    """)
    op.execute("""
        ALTER TABLE internship_artifacts ADD CONSTRAINT fk_artifact_latest_accepted_version
        FOREIGN KEY (id, latest_accepted_version) REFERENCES internship_artifact_versions(artifact_id, version)
        DEFERRABLE INITIALLY DEFERRED
    """)


def downgrade():
    op.drop_constraint("fk_artifact_latest_accepted_version", "internship_artifacts", type_="foreignkey")
    op.drop_table("internship_artifact_versions")
    op.drop_table("internship_artifacts")
    op.drop_constraint("uq_internship_slot_workspace", "internship_slots", type_="unique")

"""Persist final synthesis, report bytes and atomic completion."""

from alembic import op

revision = "phase6_final_001"
down_revision = "phase5_defence_001"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE internship_finals (
            id UUID PRIMARY KEY, workspace_id UUID NOT NULL UNIQUE REFERENCES internship_workspaces(id),
            version INTEGER NOT NULL CHECK (version > 0),
            status VARCHAR(20) NOT NULL CHECK (status IN ('blocked', 'pending', 'failed', 'synthesized', 'completed')),
            blockers JSONB NOT NULL, snapshot JSONB, synthesis JSONB, report_data JSONB, pdf BYTEA,
            generated_at TIMESTAMPTZ, completed_at TIMESTAMPTZ, lease_token UUID,
            lease_until TIMESTAMPTZ, failure_code VARCHAR(80), operations JSONB NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CHECK ((status = 'pending') = (lease_token IS NOT NULL AND lease_until IS NOT NULL)),
            CHECK (synthesis IS NULL OR snapshot IS NOT NULL),
            CHECK ((status = 'completed') =
                (synthesis IS NOT NULL AND report_data IS NOT NULL AND pdf IS NOT NULL
                 AND generated_at IS NOT NULL AND completed_at IS NOT NULL))
        )
    """)


def downgrade():
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM internship_finals) THEN
                RAISE EXCEPTION 'Preserve final internship reports before downgrading';
            END IF;
        END $$;
    """)
    op.drop_table("internship_finals")

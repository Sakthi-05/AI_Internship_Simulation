"""Add versioned practical evidence and canonical evaluation operations."""

from alembic import op

revision = "phase3_submissions_001"
down_revision = "phase2_task_corrections_001"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE internship_submission_drafts (
            id UUID PRIMARY KEY,
            task_id UUID NOT NULL UNIQUE REFERENCES internship_task_specs(id),
            revision INTEGER NOT NULL CHECK (revision > 0),
            document TEXT NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
        )
    """)
    op.execute("""
        CREATE TABLE internship_submissions (
            id UUID PRIMARY KEY,
            task_id UUID NOT NULL REFERENCES internship_task_specs(id),
            version INTEGER NOT NULL CHECK (version > 0),
            request_id UUID NOT NULL,
            format VARCHAR(10) NOT NULL CHECK (format IN ('document', 'zip')),
            digest VARCHAR(64) NOT NULL,
            evidence JSONB NOT NULL,
            manifest JSONB NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (task_id, version),
            UNIQUE (task_id, request_id),
            UNIQUE (task_id, digest)
        )
    """)
    op.execute("""
        CREATE TABLE internship_evaluations (
            id UUID PRIMARY KEY,
            submission_id UUID NOT NULL UNIQUE REFERENCES internship_submissions(id),
            status VARCHAR(20) NOT NULL CHECK (status IN ('evaluating', 'failed', 'completed')),
            lease_token UUID,
            lease_until TIMESTAMPTZ,
            failure_code VARCHAR(60),
            model VARCHAR(120),
            schema_version VARCHAR(40) NOT NULL,
            rubric_version VARCHAR(40) NOT NULL,
            result JSONB,
            outcome VARCHAR(30),
            operations JSONB NOT NULL DEFAULT '[]',
            completed_at TIMESTAMPTZ,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CHECK ((status = 'evaluating') = (lease_token IS NOT NULL AND lease_until IS NOT NULL)),
            CHECK ((status = 'completed') = (result IS NOT NULL AND outcome IS NOT NULL AND completed_at IS NOT NULL))
        )
    """)
    op.execute("ALTER TABLE internship_task_specs ADD COLUMN adaptation JSONB")


def downgrade():
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM internship_submissions)
               OR EXISTS (SELECT 1 FROM internship_submission_drafts) THEN
                RAISE EXCEPTION 'Preserve Phase 3 submissions and drafts before downgrading';
            END IF;
        END $$
    """)
    op.drop_column("internship_task_specs", "adaptation")
    op.drop_table("internship_evaluations")
    op.drop_table("internship_submissions")
    op.drop_table("internship_submission_drafts")

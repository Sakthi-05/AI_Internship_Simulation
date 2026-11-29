"""Store frozen evidence, written defence and canonical sprint assessment."""

from alembic import op

revision = "phase5_defence_001"
down_revision = "phase4_workplace_001"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE internship_defences (
            id UUID PRIMARY KEY,
            workspace_id UUID NOT NULL,
            sprint_number INTEGER NOT NULL,
            evidence JSONB NOT NULL,
            questions JSONB,
            answers JSONB NOT NULL,
            answer_revision INTEGER NOT NULL CHECK (answer_revision >= 0),
            status VARCHAR(20) NOT NULL CHECK (status IN (
                'generating', 'generation_failed', 'ready', 'started', 'submitted',
                'evaluating', 'evaluation_failed', 'reviewed'
            )),
            started_at TIMESTAMPTZ,
            deadline_at TIMESTAMPTZ,
            finalized_at TIMESTAMPTZ,
            lease_token UUID,
            lease_until TIMESTAMPTZ,
            failure_code VARCHAR(60),
            assessment JSONB,
            operations JSONB NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (workspace_id, sprint_number),
            FOREIGN KEY (workspace_id, sprint_number) REFERENCES internship_sprints (workspace_id, number),
            CHECK ((status IN ('generating', 'evaluating')) = (lease_token IS NOT NULL AND lease_until IS NOT NULL)),
            CHECK ((status = 'reviewed') = (assessment IS NOT NULL)),
            CHECK ((started_at IS NULL AND deadline_at IS NULL)
                OR (started_at IS NOT NULL AND deadline_at = started_at + interval '30 minutes'))
        );
    """)


def downgrade():
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM internship_defences) THEN
                RAISE EXCEPTION 'Preserve internship defence records before downgrading';
            END IF;
        END $$
    """)
    op.drop_table("internship_defences")

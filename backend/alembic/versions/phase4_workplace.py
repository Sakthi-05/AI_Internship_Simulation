"""Persist internship workplace conversations, responsibilities and evidence."""

from alembic import op

revision = "phase4_workplace_001"
down_revision = "phase3_submissions_001"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE workplace_agents (
            id VARCHAR(30) PRIMARY KEY, name VARCHAR(80) NOT NULL, responsibility TEXT NOT NULL
        );
        INSERT INTO workplace_agents VALUES
            ('manager', 'Manager', 'Priorities, expectations, progress and responsibilities'),
            ('technical_lead', 'Technical Lead', 'Requirements, concepts and technical decisions'),
            ('quality_reviewer', 'Quality Reviewer', 'Testing, validation, defects and edge cases'),
            ('peer', 'Peer Teammate', 'Collaboration, interfaces and dependencies');

        CREATE TABLE workplace_messages (
            id UUID PRIMARY KEY, workspace_id UUID NOT NULL, slot_id UUID NOT NULL,
            student_id VARCHAR(100) NOT NULL, agent_id VARCHAR(30) NOT NULL REFERENCES workplace_agents(id),
            request_id UUID NOT NULL, digest VARCHAR(64) NOT NULL, message TEXT NOT NULL,
            status VARCHAR(16) NOT NULL CHECK (status IN ('pending','failed','completed')),
            lease_token UUID, lease_until TIMESTAMPTZ, failure_code VARCHAR(64), reply TEXT,
            refused BOOLEAN, finished_at TIMESTAMPTZ, operations JSONB NOT NULL DEFAULT '[]',
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            FOREIGN KEY (slot_id, workspace_id) REFERENCES internship_slots(id, workspace_id),
            UNIQUE (slot_id, request_id), UNIQUE (slot_id, digest),
            CHECK ((status = 'pending') = (lease_token IS NOT NULL AND lease_until IS NOT NULL)),
            CHECK ((status = 'completed') = (reply IS NOT NULL AND refused IS NOT NULL))
        );
        CREATE UNIQUE INDEX uq_workplace_pending_chat ON workplace_messages(student_id) WHERE status = 'pending';

        CREATE TABLE workplace_events (
            id UUID PRIMARY KEY, workspace_id UUID NOT NULL, sprint_number INTEGER NOT NULL,
            schedule_key VARCHAR(100) NOT NULL, category VARCHAR(16) NOT NULL
                CHECK (category IN ('light','substantial','reactive')),
            status VARCHAR(16) NOT NULL CHECK
                (status IN ('pending','failed','deferred','delivered','resolved','skipped','cancelled')),
            mode VARCHAR(24), specification JSONB, verification JSONB,
            lease_token UUID, lease_until TIMESTAMPTZ, failure_code VARCHAR(64),
            delivered_at TIMESTAMPTZ, acknowledged_at TIMESTAMPTZ, resolved_at TIMESTAMPTZ,
            active_seconds INTEGER CHECK (active_seconds >= 0), acknowledgement_late BOOLEAN, resolution_late BOOLEAN,
            operations JSONB NOT NULL DEFAULT '[]',
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            FOREIGN KEY (workspace_id, sprint_number) REFERENCES internship_sprints(workspace_id, number),
            UNIQUE (workspace_id, schedule_key),
            CHECK ((status = 'pending') = (lease_token IS NOT NULL AND lease_until IS NOT NULL)),
            CHECK (mode IS NULL OR mode IN ('informational','acknowledgement','written','decision','technical_change'))
        );
        CREATE UNIQUE INDEX uq_workplace_substantial_per_sprint ON workplace_events(workspace_id, sprint_number)
            WHERE category = 'substantial';

        CREATE TABLE workplace_responses (
            id UUID PRIMARY KEY, event_id UUID NOT NULL REFERENCES workplace_events(id),
            version INTEGER NOT NULL CHECK (version > 0), request_id UUID NOT NULL, digest VARCHAR(64) NOT NULL,
            format VARCHAR(12) NOT NULL CHECK (format IN ('written','document','zip')),
            evidence JSONB NOT NULL, manifest JSONB NOT NULL,
            status VARCHAR(16) NOT NULL CHECK (status IN ('submitted','pending','failed','completed')),
            lease_token UUID, lease_until TIMESTAMPTZ, failure_code VARCHAR(64), evaluation JSONB,
            finished_at TIMESTAMPTZ, operations JSONB NOT NULL DEFAULT '[]',
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            UNIQUE (event_id, version), UNIQUE (event_id, request_id), UNIQUE (event_id, digest),
            CHECK ((status = 'pending') = (lease_token IS NOT NULL AND lease_until IS NOT NULL)),
            CHECK ((status = 'completed') = (evaluation IS NOT NULL))
        );
        CREATE UNIQUE INDEX uq_workplace_pending_response ON workplace_responses(event_id) WHERE status = 'pending';

        CREATE TABLE workplace_evidence (
            id UUID PRIMARY KEY, workspace_id UUID NOT NULL, sprint_number INTEGER NOT NULL,
            source_id UUID NOT NULL, source_type VARCHAR(24) NOT NULL,
            dimension VARCHAR(30) NOT NULL, observation TEXT NOT NULL,
            exclusion_reason VARCHAR(64),
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(), updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            FOREIGN KEY (workspace_id, sprint_number) REFERENCES internship_sprints(workspace_id, number),
            UNIQUE (workspace_id, source_type, source_id, dimension)
        );
        ALTER TABLE internship_artifact_versions
            ADD COLUMN workplace_event_id UUID REFERENCES workplace_events(id),
            ADD COLUMN workplace_response_id UUID REFERENCES workplace_responses(id);
    """)


def downgrade():
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM workplace_messages) OR EXISTS (SELECT 1 FROM workplace_events)
               OR EXISTS (SELECT 1 FROM workplace_evidence) THEN
                RAISE EXCEPTION 'Preserve workplace history before downgrading';
            END IF;
        END $$
    """)
    op.drop_column("internship_artifact_versions", "workplace_response_id")
    op.drop_column("internship_artifact_versions", "workplace_event_id")
    for table in ("workplace_evidence", "workplace_responses", "workplace_events", "workplace_messages", "workplace_agents"):
        op.drop_table(table)

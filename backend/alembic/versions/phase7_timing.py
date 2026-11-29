"""Add authoritative internship clocks and administrative monitoring."""

from alembic import op

from app.models.internship_timing import InternshipAdminAction, InternshipAIRequest, InternshipClockEvent, StudentSuspension

revision = "phase7_timing_001"
down_revision = "phase6_final_001"
branch_labels = None
depends_on = None
TABLES = (InternshipClockEvent, StudentSuspension, InternshipAdminAction, InternshipAIRequest)


def upgrade():
    for model in TABLES:
        if model is InternshipAIRequest:
            continue
        model.__table__.create(op.get_bind())
    op.execute("""
        CREATE TABLE internship_ai_requests (
            id UUID PRIMARY KEY, workspace_id UUID NOT NULL REFERENCES internship_workspaces(id),
            operation_id UUID NOT NULL, operation VARCHAR(48) NOT NULL, model VARCHAR(120) NOT NULL,
            attempt INTEGER NOT NULL, started_at TIMESTAMPTZ NOT NULL, finished_at TIMESTAMPTZ NOT NULL,
            latency_ms INTEGER NOT NULL, http_status INTEGER, usage JSONB NOT NULL, outcome VARCHAR(80) NOT NULL
        );
        CREATE INDEX ix_internship_ai_requests_workspace_id ON internship_ai_requests(workspace_id);
        CREATE INDEX ix_internship_ai_requests_operation_id ON internship_ai_requests(operation_id);
    """)


def downgrade():
    for model in TABLES:
        table = model.__tablename__
        op.execute(f"""DO $$ BEGIN IF EXISTS (SELECT 1 FROM {table}) THEN
            RAISE EXCEPTION 'Preserve Phase 7 records before downgrading'; END IF; END $$""")
    for model in reversed(TABLES):
        op.drop_table(model.__tablename__)

"""Correlate pre-workspace AI requests and canonical publication."""

import sqlalchemy as sa
from alembic import op

revision = "phase8_telemetry_001"
down_revision = "phase7_timing_001"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column("internship_ai_requests", "workspace_id", nullable=True)
    op.add_column("internship_ai_requests", sa.Column("reference_id", sa.Uuid()))
    op.add_column("internship_ai_requests", sa.Column("published_at", sa.DateTime(timezone=True)))
    op.create_index("ix_internship_ai_requests_reference_id", "internship_ai_requests", ["reference_id"])
    op.create_check_constraint("ck_ai_request_scope", "internship_ai_requests",
                               "(workspace_id IS NULL) <> (reference_id IS NULL)")


def downgrade():
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT 1 FROM internship_ai_requests
        WHERE reference_id IS NOT NULL OR published_at IS NOT NULL) THEN
        RAISE EXCEPTION 'Preserve correlated request records before downgrading'; END IF; END $$""")
    op.drop_constraint("ck_ai_request_scope", "internship_ai_requests", type_="check")
    op.drop_index("ix_internship_ai_requests_reference_id", table_name="internship_ai_requests")
    op.drop_column("internship_ai_requests", "published_at")
    op.drop_column("internship_ai_requests", "reference_id")
    op.alter_column("internship_ai_requests", "workspace_id", nullable=False)

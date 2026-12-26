"""Prospective behavioural evidence provenance; historical rows remain unchanged."""

from alembic import op
from sqlalchemy.dialects import postgresql

revision = "workplace_behaviour_001"
down_revision = "workplace_reservations_001"
branch_labels = None
depends_on = None


def upgrade():
    import sqlalchemy as sa

    op.add_column("workplace_evidence", sa.Column("behaviour", postgresql.JSONB(none_as_null=True), nullable=True))


def downgrade():
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM workplace_evidence WHERE behaviour IS NOT NULL) THEN
                RAISE EXCEPTION 'Downgrade requires preserving the versioned workplace evidence';
            END IF;
        END $$;
    """)
    op.drop_column("workplace_evidence", "behaviour")

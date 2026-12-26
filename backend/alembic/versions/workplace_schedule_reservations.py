"""Allow explicit undelivered workplace schedule reservations."""

from alembic import op

revision = "workplace_reservations_001"
down_revision = "baseline_results_progress_001"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("workplace_events_status_check", "workplace_events", type_="check")
    op.create_check_constraint(
        "workplace_events_status_check", "workplace_events",
        "status IN ('reserved','pending','failed','deferred','delivered','resolved','skipped','cancelled')",
    )


def downgrade():
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM workplace_events WHERE status='reserved') THEN
                RAISE EXCEPTION 'Resolve workplace reservations before downgrade';
            END IF;
        END $$;
    """)
    op.drop_constraint("workplace_events_status_check", "workplace_events", type_="check")
    op.create_check_constraint(
        "workplace_events_status_check", "workplace_events",
        "status IN ('pending','failed','deferred','delivered','resolved','skipped','cancelled')",
    )

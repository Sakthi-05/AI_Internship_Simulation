"""Allow a new blueprint selection after an internship reaches a terminal state."""

from alembic import op


revision = "phase2_blueprint_rounds_001"
down_revision = "phase2_progression_001"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE internship_blueprints
        ADD COLUMN round_number INTEGER NOT NULL DEFAULT 1,
        ADD CONSTRAINT ck_blueprint_round CHECK (round_number > 0),
        DROP CONSTRAINT fk_blueprint_original_scope,
        DROP CONSTRAINT uq_blueprint_ordinal,
        ADD CONSTRAINT uq_blueprint_round_scope UNIQUE (id, student_id, baseline_attempt_id, round_number),
        ADD CONSTRAINT uq_blueprint_ordinal UNIQUE (student_id, baseline_attempt_id, round_number, ordinal),
        ADD CONSTRAINT fk_blueprint_original_scope FOREIGN KEY (original_id, student_id, baseline_attempt_id, round_number)
            REFERENCES internship_blueprints(id, student_id, baseline_attempt_id, round_number)
    """)


def downgrade():
    op.execute("""
        ALTER TABLE internship_blueprints
        DROP CONSTRAINT fk_blueprint_original_scope,
        DROP CONSTRAINT uq_blueprint_ordinal,
        DROP CONSTRAINT uq_blueprint_round_scope,
        DROP CONSTRAINT ck_blueprint_round,
        DROP COLUMN round_number,
        ADD CONSTRAINT uq_blueprint_ordinal UNIQUE (student_id, baseline_attempt_id, ordinal),
        ADD CONSTRAINT fk_blueprint_original_scope FOREIGN KEY (original_id, student_id, baseline_attempt_id)
            REFERENCES internship_blueprints(id, student_id, baseline_attempt_id)
    """)

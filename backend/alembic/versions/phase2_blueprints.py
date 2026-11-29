"""Persist versioned Phase 2 internship blueprint candidates."""

from alembic import op


revision = "phase2_blueprints_001"
down_revision = "phase1_persistence_001"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE internship_blueprints (
            id UUID PRIMARY KEY,
            student_id VARCHAR(100) NOT NULL,
            profile_revision_id UUID NOT NULL,
            confirmed_stack_id UUID NOT NULL,
            skill_snapshot_id UUID NOT NULL,
            baseline_attempt_id UUID NOT NULL REFERENCES assessment_attempts(id),
            specification_versions JSONB NOT NULL,
            framework_version VARCHAR(40) NOT NULL,
            blueprint_version VARCHAR(40) NOT NULL,
            ordinal INTEGER NOT NULL,
            original_id UUID,
            status VARCHAR(20) NOT NULL,
            lease_token UUID,
            lease_until TIMESTAMPTZ,
            content JSONB,
            generation_metadata JSONB NOT NULL DEFAULT '[]',
            verification_metadata JSONB,
            verified_at TIMESTAMPTZ,
            failure_code VARCHAR(60),
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            CONSTRAINT fk_blueprint_owned_profile FOREIGN KEY (profile_revision_id, student_id)
                REFERENCES technical_profile_revisions(id, student_id),
            CONSTRAINT fk_blueprint_owned_stack FOREIGN KEY (confirmed_stack_id, profile_revision_id)
                REFERENCES confirmed_technology_stacks(id, profile_revision_id),
            CONSTRAINT fk_blueprint_owned_snapshot FOREIGN KEY (skill_snapshot_id, profile_revision_id)
                REFERENCES applicable_skill_snapshots(id, profile_revision_id),
            CONSTRAINT uq_blueprint_scope UNIQUE (id, student_id, baseline_attempt_id),
            CONSTRAINT fk_blueprint_original_scope FOREIGN KEY (original_id, student_id, baseline_attempt_id)
                REFERENCES internship_blueprints(id, student_id, baseline_attempt_id),
            CONSTRAINT uq_blueprint_ordinal UNIQUE (student_id, baseline_attempt_id, ordinal),
            CONSTRAINT ck_blueprint_ordinal CHECK (
                (ordinal = 1 AND original_id IS NULL) OR (ordinal = 2 AND original_id IS NOT NULL AND original_id <> id)
            ),
            CONSTRAINT ck_blueprint_status CHECK (status IN ('generating', 'verified', 'failed')),
            CONSTRAINT ck_blueprint_lease CHECK (
                (status = 'generating' AND lease_token IS NOT NULL AND lease_until IS NOT NULL)
                OR (status <> 'generating' AND lease_token IS NULL AND lease_until IS NULL)
            ),
            CONSTRAINT ck_blueprint_publication CHECK (
                (status = 'verified' AND content IS NOT NULL AND verification_metadata IS NOT NULL AND verified_at IS NOT NULL)
                OR (status <> 'verified' AND content IS NULL AND verification_metadata IS NULL AND verified_at IS NULL)
            )
        )
    """)


def downgrade():
    op.drop_table("internship_blueprints")

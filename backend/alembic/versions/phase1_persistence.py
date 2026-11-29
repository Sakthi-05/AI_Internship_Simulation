"""Add versioned technical profiles and baseline v2 persistence.

Revision ID: phase1_persistence_001
Revises: sprint_blocked_status_001
"""

import sqlalchemy as sa
from alembic import op


revision = "phase1_persistence_001"
down_revision = "sprint_blocked_status_001"
branch_labels = None
depends_on = None


# Frozen PostgreSQL DDL. Keep this revision independent of future ORM changes.
_NEW_SCHEMA = (
    """
        CREATE TABLE technical_profile_revisions (
            student_id VARCHAR(100) NOT NULL,
            revision_number INTEGER NOT NULL,
            domain_id VARCHAR(80) NOT NULL,
            role_id VARCHAR(100) NOT NULL,
            domain_label VARCHAR(150) NOT NULL,
            role_label VARCHAR(150) NOT NULL,
            catalogue_version VARCHAR(40) NOT NULL,
            skill_catalogue_version VARCHAR(40) NOT NULL,
            technology_catalogue_version VARCHAR(40) NOT NULL,
            rating_semantics_version VARCHAR(40) NOT NULL,
            status VARCHAR(20) DEFAULT 'draft' NOT NULL,
            finalized_at TIMESTAMP WITH TIME ZONE,
            id UUID NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT uq_technical_revision_number UNIQUE (student_id, revision_number),
            CONSTRAINT uq_technical_revision_owner UNIQUE (id, student_id),
            CONSTRAINT uq_technical_revision_rating_version UNIQUE (id, rating_semantics_version),
            CONSTRAINT uq_technical_revision_role UNIQUE (id, role_id),
            CONSTRAINT uq_technical_revision_selection UNIQUE (id, domain_id, role_id),
            CONSTRAINT ck_technical_revision_number CHECK (revision_number > 0),
            CONSTRAINT ck_technical_revision_lifecycle CHECK ((status IN ('draft', 'abandoned')
                AND finalized_at IS NULL) OR (status IN ('finalized', 'superseded')
                AND finalized_at IS NOT NULL
                AND finalized_at >= created_at)),
            FOREIGN KEY(student_id) REFERENCES student_profiles (student_id)
        )
    """,
    """
        CREATE UNIQUE INDEX uq_technical_revision_current ON technical_profile_revisions (student_id) WHERE status = 'finalized'
    """,
    """
        CREATE UNIQUE INDEX uq_technical_revision_draft ON technical_profile_revisions (student_id) WHERE status = 'draft'
    """,
    """
        CREATE TABLE technical_technology_preferences (
            profile_revision_id UUID NOT NULL,
            technology_id VARCHAR(120),
            original_label VARCHAR(200),
            normalized_label VARCHAR(200),
            self_rating INTEGER,
            rating_semantics_version VARCHAR(40) NOT NULL,
            resolution_status VARCHAR(20) NOT NULL,
            id UUID NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT fk_technology_preference_revision FOREIGN KEY(profile_revision_id, rating_semantics_version) REFERENCES technical_profile_revisions (id, rating_semantics_version),
            CONSTRAINT uq_technology_preference_canonical UNIQUE (profile_revision_id, technology_id),
            CONSTRAINT ck_technology_preference_rating CHECK (self_rating BETWEEN 0 AND 5),
            CONSTRAINT ck_technology_preference_resolution CHECK ((resolution_status = 'recognized'
                AND technology_id IS NOT NULL) OR (resolution_status = 'unresolved'
                AND technology_id IS NULL
                AND original_label IS NOT NULL
                AND normalized_label IS NOT NULL))
        )
    """,
    """
        CREATE UNIQUE INDEX uq_technology_preference_unresolved ON technical_technology_preferences (profile_revision_id, normalized_label) WHERE technology_id IS NULL
    """,
    """
        CREATE TABLE technical_skill_ratings (
            profile_revision_id UUID NOT NULL,
            skill_id VARCHAR(180) NOT NULL,
            skill_source VARCHAR(20) NOT NULL,
            self_rating INTEGER NOT NULL,
            rating_semantics_version VARCHAR(40) NOT NULL,
            skill_catalogue_version VARCHAR(40) NOT NULL,
            id UUID NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT fk_technical_skill_rating_revision FOREIGN KEY(profile_revision_id, rating_semantics_version) REFERENCES technical_profile_revisions (id, rating_semantics_version),
            CONSTRAINT uq_technical_skill_rating UNIQUE (profile_revision_id, skill_id),
            CONSTRAINT ck_technical_skill_rating_range CHECK (self_rating BETWEEN 0 AND 5),
            CONSTRAINT ck_technical_skill_rating_source CHECK (skill_source IN ('ROLE_SPECIFIC', 'STACK_SPECIFIC', 'ADDITIONAL'))
        )
    """,
    """
        CREATE TABLE technology_stack_candidates (
            profile_revision_id UUID NOT NULL,
            domain_id VARCHAR(80) NOT NULL,
            role_id VARCHAR(100) NOT NULL,
            source VARCHAR(20) NOT NULL,
            template_id VARCHAR(120),
            submitted_choices JSONB NOT NULL,
            normalized_choices JSONB NOT NULL,
            supporting_dependencies JSONB NOT NULL,
            preference_snapshot JSONB NOT NULL,
            catalogue_versions JSONB NOT NULL,
            explanation TEXT,
            fingerprint VARCHAR(64) NOT NULL,
            status VARCHAR(20) DEFAULT 'submitted' NOT NULL,
            id UUID NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT uq_stack_candidate_revision UNIQUE (id, profile_revision_id),
            CONSTRAINT uq_stack_candidate_fingerprint UNIQUE (id, fingerprint),
            CONSTRAINT ck_stack_candidate_source CHECK ((source = 'recommended'
                AND template_id IS NOT NULL) OR (source = 'custom'
                AND template_id IS NULL)),
            CONSTRAINT ck_stack_candidate_status CHECK (status IN ('submitted', 'superseded', 'withdrawn')),
            CONSTRAINT ck_stack_candidate_fingerprint CHECK (fingerprint ~ '^[0-9a-f]{64}$'),
            CONSTRAINT ck_stack_candidate_json_shape CHECK (jsonb_typeof(submitted_choices) = 'array'
                AND jsonb_typeof(normalized_choices) = 'array'
                AND jsonb_typeof(supporting_dependencies) = 'array'
                AND jsonb_typeof(preference_snapshot) = 'object'
                AND jsonb_typeof(catalogue_versions) = 'object'),
            CONSTRAINT fk_stack_candidate_revision_selection FOREIGN KEY(profile_revision_id, domain_id, role_id)
                REFERENCES technical_profile_revisions (id, domain_id, role_id)
        )
    """,
    """
        CREATE INDEX ix_stack_candidate_history ON technology_stack_candidates (profile_revision_id, created_at)
    """,
    """
        CREATE TABLE technology_stack_validations (
            candidate_id UUID NOT NULL,
            candidate_fingerprint VARCHAR(64) NOT NULL,
            deterministic_passed BOOLEAN NOT NULL,
            deterministic_findings JSONB NOT NULL,
            contextual_state VARCHAR(30) NOT NULL,
            contextual_outcome VARCHAR(30),
            overall_outcome VARCHAR(30),
            contextual_findings JSONB,
            provider_failure JSONB,
            model_identifier VARCHAR(120),
            validation_schema_version VARCHAR(40),
            validated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            id UUID NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT fk_stack_validation_exact_candidate FOREIGN KEY(candidate_id, candidate_fingerprint) REFERENCES technology_stack_candidates (id, fingerprint),
            CONSTRAINT uq_stack_validation_confirmation UNIQUE (id, candidate_id, candidate_fingerprint, overall_outcome),
            CONSTRAINT ck_stack_validation_context_state CHECK (contextual_state IN ('NOT_REQUIRED', 'NOT_RUN', 'COMPLETED', 'INCONCLUSIVE', 'PROVIDER_UNAVAILABLE', 'TIMEOUT', 'INVALID_RESPONSE')),
            CONSTRAINT ck_stack_validation_outcome CHECK (overall_outcome IN ('ACCEPTED', 'MODIFICATION_REQUIRED', 'REJECTED', 'CLARIFICATION_REQUIRED')
                AND (contextual_outcome IS NULL OR contextual_outcome IN ('ACCEPTED', 'MODIFICATION_REQUIRED', 'REJECTED', 'CLARIFICATION_REQUIRED'))),
            CONSTRAINT ck_stack_validation_provider_state CHECK ((contextual_state IN ('PROVIDER_UNAVAILABLE', 'TIMEOUT', 'INVALID_RESPONSE')
                AND overall_outcome IS NULL
                AND contextual_outcome IS NULL
                AND jsonb_typeof(provider_failure) IS NOT DISTINCT FROM 'object') OR (contextual_state IN ('NOT_REQUIRED', 'NOT_RUN', 'COMPLETED', 'INCONCLUSIVE')
                AND overall_outcome IS NOT NULL
                AND provider_failure IS NULL)),
            CONSTRAINT ck_stack_validation_approval CHECK (overall_outcome IS DISTINCT FROM 'ACCEPTED' OR (deterministic_passed
                AND (contextual_state = 'NOT_REQUIRED' OR (contextual_state = 'COMPLETED'
                AND contextual_outcome IS NOT DISTINCT FROM 'ACCEPTED')))),
            CONSTRAINT ck_stack_validation_review_evidence CHECK ((contextual_state IN ('COMPLETED', 'INCONCLUSIVE')
                AND jsonb_typeof(contextual_findings) IS NOT DISTINCT FROM 'object'
                AND contextual_outcome IS NOT NULL) OR (contextual_state NOT IN ('COMPLETED', 'INCONCLUSIVE')
                AND contextual_outcome IS NULL))
        )
    """,
    """
        CREATE INDEX ix_stack_validation_history ON technology_stack_validations (candidate_id, validated_at)
    """,
    """
        CREATE TABLE confirmed_technology_stacks (
            profile_revision_id UUID NOT NULL,
            candidate_id UUID NOT NULL,
            validation_id UUID NOT NULL,
            candidate_fingerprint VARCHAR(64) NOT NULL,
            validation_outcome VARCHAR(30) DEFAULT 'ACCEPTED' NOT NULL,
            confirmed_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            id UUID NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT fk_confirmed_stack_owned_candidate FOREIGN KEY(candidate_id, profile_revision_id) REFERENCES technology_stack_candidates (id, profile_revision_id),
            CONSTRAINT fk_confirmed_stack_successful_validation FOREIGN KEY(validation_id, candidate_id, candidate_fingerprint, validation_outcome) REFERENCES technology_stack_validations (id, candidate_id, candidate_fingerprint, overall_outcome),
            CONSTRAINT uq_confirmed_stack_revision UNIQUE (profile_revision_id),
            CONSTRAINT uq_confirmed_stack_owner UNIQUE (id, profile_revision_id),
            CONSTRAINT ck_confirmed_stack_accepted CHECK (validation_outcome = 'ACCEPTED')
        )
    """,
    """
        CREATE TABLE technical_additional_inputs (
            profile_revision_id UUID NOT NULL,
            original_label VARCHAR(200) NOT NULL,
            normalized_label VARCHAR(200) NOT NULL,
            technology_id VARCHAR(120),
            skill_id VARCHAR(180),
            classification VARCHAR(40),
            status VARCHAR(30) DEFAULT 'pending' NOT NULL,
            self_rating INTEGER,
            importance VARCHAR(20),
            validation_evidence JSONB,
            validated_at TIMESTAMP WITH TIME ZONE,
            id UUID NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT ck_additional_input_rating CHECK (self_rating BETWEEN 0 AND 5),
            CONSTRAINT ck_additional_input_importance CHECK (importance IN ('CRITICAL', 'INTERMEDIATE', 'OPTIONAL')),
            CONSTRAINT ck_additional_input_classification CHECK (classification IN ('TECHNOLOGY_ALIAS', 'ROLE_SKILL', 'STACK_SKILL', 'DISTINCT_ADDITIONAL_SKILL', 'SUPPORTING_TECHNOLOGY', 'UNKNOWN_TECHNOLOGY', 'IRRELEVANT_OR_CONFLICTING')),
            CONSTRAINT ck_additional_input_status CHECK (status IN ('pending', 'advisory', 'approved', 'rejected', 'unresolved')),
            CONSTRAINT ck_additional_input_approval CHECK (status <> 'approved' OR (classification IS NOT DISTINCT FROM 'DISTINCT_ADDITIONAL_SKILL'
                AND skill_id IS NOT NULL
                AND importance IS NOT NULL
                AND validated_at IS NOT NULL
                AND jsonb_typeof(validation_evidence) IS NOT DISTINCT FROM 'object')),
            FOREIGN KEY(profile_revision_id) REFERENCES technical_profile_revisions (id)
        )
    """,
    """
        CREATE INDEX ix_additional_input_history ON technical_additional_inputs (profile_revision_id, created_at)
    """,
    """
        CREATE UNIQUE INDEX uq_approved_additional_label ON technical_additional_inputs (profile_revision_id, normalized_label) WHERE status = 'approved'
    """,
    """
        CREATE UNIQUE INDEX uq_approved_additional_skill ON technical_additional_inputs (profile_revision_id, skill_id) WHERE status = 'approved'
    """,
    """
        CREATE TABLE applicable_skill_snapshots (
            profile_revision_id UUID NOT NULL,
            confirmed_stack_id UUID NOT NULL,
            role_id VARCHAR(100) NOT NULL,
            snapshot_version VARCHAR(40) NOT NULL,
            catalogue_versions JSONB NOT NULL,
            id UUID NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT fk_skill_snapshot_owned_stack FOREIGN KEY(confirmed_stack_id, profile_revision_id) REFERENCES confirmed_technology_stacks (id, profile_revision_id),
            CONSTRAINT fk_skill_snapshot_revision_role FOREIGN KEY(profile_revision_id, role_id) REFERENCES technical_profile_revisions (id, role_id),
            CONSTRAINT uq_skill_snapshot_profile_owner UNIQUE (id, profile_revision_id),
            CONSTRAINT uq_skill_snapshot_role UNIQUE (id, role_id),
            CONSTRAINT ck_skill_snapshot_versions CHECK (jsonb_typeof(catalogue_versions) = 'object')
        )
    """,
    """
        CREATE INDEX ix_skill_snapshot_history ON applicable_skill_snapshots (profile_revision_id, created_at)
    """,
    """
        CREATE TABLE applicable_skill_snapshot_entries (
            snapshot_id UUID NOT NULL,
            role_id VARCHAR(100) NOT NULL,
            skill_id VARCHAR(180) NOT NULL,
            name VARCHAR(180) NOT NULL,
            description TEXT NOT NULL,
            skill_source VARCHAR(20) NOT NULL,
            importance VARCHAR(20) NOT NULL,
            assessment_weight INTEGER NOT NULL,
            technology_id VARCHAR(120),
            technology_label VARCHAR(150),
            self_rating INTEGER,
            display_order INTEGER NOT NULL,
            id UUID NOT NULL,
            created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL,
            PRIMARY KEY (id),
            CONSTRAINT fk_snapshot_entry_role FOREIGN KEY(snapshot_id, role_id) REFERENCES applicable_skill_snapshots (id, role_id),
            CONSTRAINT uq_snapshot_skill_identity UNIQUE (snapshot_id, skill_id),
            CONSTRAINT uq_snapshot_skill_order UNIQUE (snapshot_id, display_order),
            CONSTRAINT ck_snapshot_skill_order CHECK (display_order > 0),
            CONSTRAINT ck_snapshot_skill_rating CHECK (self_rating BETWEEN 0 AND 5),
            CONSTRAINT ck_snapshot_skill_source CHECK (skill_source IN ('ROLE_SPECIFIC', 'STACK_SPECIFIC', 'ADDITIONAL')),
            CONSTRAINT ck_snapshot_skill_weight CHECK ((importance = 'CRITICAL'
                AND assessment_weight = 3) OR (importance = 'INTERMEDIATE'
                AND assessment_weight = 2) OR (importance = 'OPTIONAL'
                AND assessment_weight = 1)),
            CONSTRAINT ck_snapshot_skill_technology CHECK ((technology_id IS NULL
                AND technology_label IS NULL
                AND skill_source <> 'STACK_SPECIFIC') OR (technology_id IS NOT NULL
                AND technology_label IS NOT NULL))
        )
    """,
)

_ATTEMPT_SCHEMA = (
    """
        ALTER TABLE assessment_attempts ADD COLUMN record_format VARCHAR(20) DEFAULT 'legacy' NOT NULL
    """,
    """
        ALTER TABLE assessment_attempts ADD COLUMN profile_revision_id UUID
    """,
    """
        ALTER TABLE assessment_attempts ADD COLUMN skill_snapshot_id UUID
    """,
    """
        ALTER TABLE assessment_attempts ADD COLUMN assessment_spec_version VARCHAR(40)
    """,
    """
        ALTER TABLE assessment_attempts ADD COLUMN scoring_spec_version VARCHAR(40)
    """,
    """
        ALTER TABLE assessment_attempts ADD COLUMN deadline_at TIMESTAMP WITH TIME ZONE
    """,
    """
        ALTER TABLE assessment_attempts ADD COLUMN submitted_at TIMESTAMP WITH TIME ZONE
    """,
    """
        ALTER TABLE assessment_attempts ADD COLUMN submission_reason VARCHAR(20)
    """,
    """
        ALTER TABLE assessment_attempts ADD COLUMN failure_info JSONB
    """,
    """
        ALTER TABLE assessment_attempts ADD COLUMN raw_correct_count INTEGER
    """,
    """
        ALTER TABLE assessment_attempts ADD COLUMN raw_question_count INTEGER
    """,
    """
        ALTER TABLE assessment_attempts ADD COLUMN weighted_earned INTEGER
    """,
    """
        ALTER TABLE assessment_attempts ADD COLUMN weighted_maximum INTEGER
    """,
    """
        ALTER TABLE assessment_attempts ADD COLUMN weighted_percentage NUMERIC(7, 4)
    """,
    """
        ALTER TABLE assessment_attempts ADD COLUMN foundational_correct INTEGER
    """,
    """
        ALTER TABLE assessment_attempts ADD COLUMN application_correct INTEGER
    """,
    """
        ALTER TABLE assessment_attempts ADD COLUMN analytical_correct INTEGER
    """,
    """
        ALTER TABLE assessment_attempts ADD COLUMN initial_difficulty VARCHAR(20)
    """,
    """
        ALTER TABLE assessment_attempts ADD CONSTRAINT uq_assessment_attempt_format UNIQUE (id, record_format)
    """,
    """
        ALTER TABLE assessment_attempts ADD CONSTRAINT ck_assessment_attempt_format CHECK ((record_format = 'legacy'
                AND profile_revision_id IS NULL
                AND skill_snapshot_id IS NULL
                AND started_at IS NOT NULL) OR (record_format = 'baseline_v2'
                AND profile_revision_id IS NOT NULL
                AND skill_snapshot_id IS NOT NULL
                AND assessment_spec_version IS NOT NULL
                AND scoring_spec_version IS NOT NULL
                AND status IN ('generation_pending', 'generating', 'generation_failed', 'ready', 'started', 'submitted', 'finalized', 'cancelled')))
    """,
    """
        ALTER TABLE assessment_attempts ADD CONSTRAINT ck_assessment_attempt_v2_lifecycle CHECK (record_format = 'legacy' OR (((started_at IS NULL
                AND deadline_at IS NULL) OR (started_at IS NOT NULL
                AND deadline_at IS NOT NULL
                AND started_at >= created_at
                AND deadline_at = started_at + interval '30 minutes'))
                AND (status NOT IN ('generation_pending', 'generating', 'generation_failed', 'ready') OR started_at IS NULL)
                AND (status NOT IN ('started', 'submitted', 'finalized') OR started_at IS NOT NULL)
                AND (status NOT IN ('ready', 'started', 'submitted', 'finalized') OR
                    (CASE WHEN jsonb_typeof(assessment_snapshot -> 'questions') = 'array'
                        THEN jsonb_array_length(assessment_snapshot -> 'questions') = 24 ELSE false END))
                AND ((status IN ('submitted', 'finalized')
                AND submitted_at IS NOT NULL
                AND started_at IS NOT NULL
                AND submitted_at >= started_at
                AND submission_reason IS NOT NULL
                AND submission_reason IN ('early', 'expired')
                AND ((submission_reason = 'early'
                AND submitted_at < deadline_at) OR (submission_reason = 'expired'
                AND submitted_at >= deadline_at))) OR (status NOT IN ('submitted', 'finalized')
                AND submitted_at IS NULL
                AND submission_reason IS NULL))
                AND ((status = 'finalized'
                AND completed_at IS NOT NULL
                AND completed_at >= submitted_at) OR (status <> 'finalized'
                AND completed_at IS NULL))))
    """,
    """
        ALTER TABLE assessment_attempts ADD CONSTRAINT ck_assessment_attempt_v2_result CHECK (record_format = 'legacy' OR (status = 'finalized'
                AND (raw_question_count = 24
                AND raw_correct_count BETWEEN 0
                AND raw_question_count
                AND weighted_maximum BETWEEN 1
                AND 72
                AND weighted_earned BETWEEN 0
                AND weighted_maximum
                AND weighted_percentage BETWEEN 0
                AND 100
                AND foundational_correct BETWEEN 0
                AND 12
                AND application_correct BETWEEN 0
                AND 8
                AND analytical_correct BETWEEN 0
                AND 4
                AND raw_correct_count = foundational_correct + application_correct + analytical_correct
                AND initial_difficulty IN ('BEGINNER', 'INTERMEDIATE', 'ADVANCED')) IS TRUE) OR (status <> 'finalized'
                AND raw_question_count IS NULL
                AND raw_correct_count IS NULL
                AND weighted_maximum IS NULL
                AND weighted_earned IS NULL
                AND weighted_percentage IS NULL
                AND foundational_correct IS NULL
                AND application_correct IS NULL
                AND analytical_correct IS NULL
                AND initial_difficulty IS NULL))
    """,
    """
        ALTER TABLE assessment_attempts ADD CONSTRAINT fk_assessment_attempt_owned_revision FOREIGN KEY(profile_revision_id, student_id) REFERENCES technical_profile_revisions (id, student_id)
    """,
    """
        ALTER TABLE assessment_attempts ADD CONSTRAINT fk_assessment_attempt_owned_snapshot FOREIGN KEY(skill_snapshot_id, profile_revision_id) REFERENCES applicable_skill_snapshots (id, profile_revision_id)
    """,
    """
        CREATE INDEX ix_baseline_v2_attempt_history ON assessment_attempts (student_id, completed_at DESC) WHERE record_format = 'baseline_v2'
                AND status = 'finalized'
    """,
    """
        CREATE UNIQUE INDEX uq_active_baseline_v2_attempt ON assessment_attempts (student_id) WHERE record_format = 'baseline_v2'
                AND status IN ('generation_pending', 'generating', 'generation_failed', 'ready', 'started', 'submitted')
    """,
)

_ANSWER_SCHEMA = (
    """
        ALTER TABLE assessment_answers ADD COLUMN record_format VARCHAR(20) DEFAULT 'legacy' NOT NULL
    """,
    """
        ALTER TABLE assessment_answers ADD COLUMN snapshot_question_id VARCHAR(120)
    """,
    """
        ALTER TABLE assessment_answers ADD COLUMN selected_option_id VARCHAR(80)
    """,
    """
        ALTER TABLE assessment_answers ADD COLUMN saved_at TIMESTAMP WITH TIME ZONE
    """,
    """
        ALTER TABLE assessment_answers ADD COLUMN finalized_at TIMESTAMP WITH TIME ZONE
    """,
    """
        ALTER TABLE assessment_answers ADD CONSTRAINT ck_assessment_answer_format CHECK ((record_format = 'legacy'
                AND question_id IS NOT NULL
                AND competency IS NOT NULL
                AND snapshot_question_id IS NULL
                AND selected_option_id IS NULL
                AND saved_at IS NULL
                AND finalized_at IS NULL) OR (record_format = 'baseline_v2'
                AND question_id IS NULL
                AND snapshot_question_id IS NOT NULL
                AND length(snapshot_question_id) > 0
                AND saved_at IS NOT NULL
                AND (selected_option_id IS NULL OR length(selected_option_id) > 0)
                AND (finalized_at IS NULL OR finalized_at >= saved_at)))
    """,
    """
        ALTER TABLE assessment_answers ADD CONSTRAINT fk_assessment_answer_attempt_format FOREIGN KEY(attempt_id, record_format) REFERENCES assessment_attempts (id, record_format) ON DELETE CASCADE
    """,
    """
        CREATE UNIQUE INDEX uq_baseline_v2_answer_question ON assessment_answers (attempt_id, snapshot_question_id) WHERE record_format = 'baseline_v2'
    """,
)

_NEW_TABLES = (
    "technical_profile_revisions",
    "technical_technology_preferences",
    "technical_skill_ratings",
    "technology_stack_candidates",
    "technology_stack_validations",
    "confirmed_technology_stacks",
    "technical_additional_inputs",
    "applicable_skill_snapshots",
    "applicable_skill_snapshot_entries",
)

_ATTEMPT_COLUMNS = (
    "record_format",
    "profile_revision_id",
    "skill_snapshot_id",
    "assessment_spec_version",
    "scoring_spec_version",
    "deadline_at",
    "submitted_at",
    "submission_reason",
    "failure_info",
    "raw_correct_count",
    "raw_question_count",
    "weighted_earned",
    "weighted_maximum",
    "weighted_percentage",
    "foundational_correct",
    "application_correct",
    "analytical_correct",
    "initial_difficulty",
)

_ANSWER_COLUMNS = ("record_format", "snapshot_question_id", "selected_option_id", "saved_at", "finalized_at")


def upgrade() -> None:
    for statement in _NEW_SCHEMA:
        op.execute(statement)
    op.alter_column("assessment_attempts", "started_at", existing_type=sa.DateTime(timezone=True), nullable=True)
    for statement in _ATTEMPT_SCHEMA:
        op.execute(statement)
    op.alter_column("assessment_answers", "question_id", existing_type=sa.UUID(), nullable=True)
    op.alter_column("assessment_answers", "competency", existing_type=sa.String(80), nullable=True)
    for statement in _ANSWER_SCHEMA:
        op.execute(statement)
    # The composite FK already enforces existence and retains delete cascade.
    op.drop_constraint("assessment_answers_attempt_id_fkey", "assessment_answers", type_="foreignkey")


def downgrade() -> None:
    # Refuse to discard Phase 1.5 data. Archived/exported records must be
    # explicitly handled through an approved recovery procedure before rollback.
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM technical_profile_revisions) OR
               EXISTS (SELECT 1 FROM assessment_attempts WHERE record_format = 'baseline_v2') THEN
                RAISE EXCEPTION 'Phase 1.5 downgrade requires an empty v2 schema';
            END IF;
        END
        $$
    """)
    op.drop_index("uq_baseline_v2_answer_question", table_name="assessment_answers")
    op.drop_constraint("ck_assessment_answer_format", "assessment_answers", type_="check")
    op.drop_constraint("fk_assessment_answer_attempt_format", "assessment_answers", type_="foreignkey")
    op.create_foreign_key(
        "assessment_answers_attempt_id_fkey", "assessment_answers", "assessment_attempts",
        ["attempt_id"], ["id"], ondelete="CASCADE",
    )
    for column in reversed(_ANSWER_COLUMNS):
        op.drop_column("assessment_answers", column)
    op.alter_column("assessment_answers", "question_id", existing_type=sa.UUID(), nullable=False)
    op.alter_column("assessment_answers", "competency", existing_type=sa.String(80), nullable=False)

    op.drop_index("ix_baseline_v2_attempt_history", table_name="assessment_attempts")
    op.drop_index("uq_active_baseline_v2_attempt", table_name="assessment_attempts")
    for name in ("ck_assessment_attempt_v2_result", "ck_assessment_attempt_v2_lifecycle", "ck_assessment_attempt_format"):
        op.drop_constraint(name, "assessment_attempts", type_="check")
    for name in ("fk_assessment_attempt_owned_snapshot", "fk_assessment_attempt_owned_revision"):
        op.drop_constraint(name, "assessment_attempts", type_="foreignkey")
    op.drop_constraint("uq_assessment_attempt_format", "assessment_attempts", type_="unique")
    for column in reversed(_ATTEMPT_COLUMNS):
        op.drop_column("assessment_attempts", column)
    op.alter_column("assessment_attempts", "started_at", existing_type=sa.DateTime(timezone=True), nullable=False)
    for table in reversed(_NEW_TABLES):
        op.drop_table(table)

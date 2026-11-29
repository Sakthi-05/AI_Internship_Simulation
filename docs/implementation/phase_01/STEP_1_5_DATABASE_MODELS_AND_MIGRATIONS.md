# Phase 1 · Step 1.5 — Database models and migrations

## Repository and inspection

- Root — `C:/Sakthi Mageswari V/Major_Project/AI_Internship_Simulation_Final`.
- Branch — `multi-agent-system`, HEAD `05f29dc63aec6d8bb8c5f169cc1ccaabb7c2cd59`.
- Initial status — modified `backend/app/api/routes/students.py`, `backend/app/main.py`, and `backend/app/services/technical_domain_catalog.py`. Untracked Step 1.2–1.4 catalogue routes, schemas, services, tests and earlier reports. These changes were preserved.
- Inspected prior implementation reports, SQLAlchemy model registry and shared UUID/time mixins, account/profile models, legacy ratings and assessment models, technical profile and assessment snapshot services, database session configuration, test fixtures and the Alembic graph. The database uses caller-owned transactions and closes sessions on request completion.
- The original single source head was `sprint_blocked_status_001`. The new sole head is `phase1_persistence_001`, a direct child. The graph starts at `d65ed6a2bc18` and includes the branch merge at `add_sim_interaction_001`. Both disposable databases reached the new head. No deployed database was inspected.

## Logical and physical schema inventory

| Logical entity | Physical representation |
|---|---|
| Technical profile revision | `technical_profile_revisions` |
| Technology preference | `technical_technology_preferences` |
| Skill self-rating | `technical_skill_ratings` |
| Stack candidate and submitted evidence | `technology_stack_candidates` |
| Deterministic and contextual validation | `technology_stack_validations` |
| Student-confirmed stack | `confirmed_technology_stacks` |
| Additional technology/skill input | `technical_additional_inputs` |
| Applicable skills | `applicable_skill_snapshots` and `applicable_skill_snapshot_entries` |
| Legacy and v2 attempts, private questions and scoring | `assessment_attempts`, including private `assessment_snapshot` |
| Legacy and v2 answers | `assessment_answers` |

```mermaid
erDiagram
    STUDENT_PROFILES ||--o{ TECHNICAL_PROFILE_REVISIONS : owns
    TECHNICAL_PROFILE_REVISIONS ||--o{ TECHNICAL_TECHNOLOGY_PREFERENCES : records
    TECHNICAL_PROFILE_REVISIONS ||--o{ TECHNICAL_SKILL_RATINGS : records
    TECHNICAL_PROFILE_REVISIONS ||--o{ TECHNICAL_ADDITIONAL_INPUTS : owns
    TECHNICAL_PROFILE_REVISIONS ||--o{ TECHNOLOGY_STACK_CANDIDATES : owns
    TECHNOLOGY_STACK_CANDIDATES ||--o{ TECHNOLOGY_STACK_VALIDATIONS : validates
    TECHNOLOGY_STACK_CANDIDATES ||--o{ CONFIRMED_TECHNOLOGY_STACKS : confirms
    TECHNOLOGY_STACK_VALIDATIONS ||--o{ CONFIRMED_TECHNOLOGY_STACKS : authorizes
    CONFIRMED_TECHNOLOGY_STACKS ||--o{ APPLICABLE_SKILL_SNAPSHOTS : binds
    APPLICABLE_SKILL_SNAPSHOTS ||--o{ APPLICABLE_SKILL_SNAPSHOT_ENTRIES : contains
    TECHNICAL_PROFILE_REVISIONS o|--o{ ASSESSMENT_ATTEMPTS : owns_v2
    APPLICABLE_SKILL_SNAPSHOTS o|--o{ ASSESSMENT_ATTEMPTS : bounds_v2
    ASSESSMENT_ATTEMPTS ||--o{ ASSESSMENT_ANSWERS : contains
    ASSESSMENT_QUESTIONS o|--o{ ASSESSMENT_ANSWERS : links_legacy
```

### Revisions and ratings

New revisions reference existing `student_profiles.student_id` and use the established student identity. Industry context stays on the existing profile. Partial indexes enforce one finalized revision and one draft independently. Superseded finalized revisions and abandoned drafts remain readable. A candidate's composite domain/role reference protects the revision selection once a candidate exists. The revision records IDs, labels and catalogue/rating semantics versions.

New preference and skill-rating records use 0–5. Missing or null preference differs from 0 (unwilling) and 1 (willing to learn). Canonical preferences are unique per revision. Unresolved rows retain original and normalized labels and cannot claim a canonical ID. Skill ratings are unique by revision and skill ID, and preserve the source and skill-catalogue version. Composite FKs bind rating semantics to the revision. Additional input ratings inherit the revision semantics. Legacy ratings keep their original meaning, and no rating creates a competency score.

### Candidates, validation, confirmation and additional inputs

Candidates preserve submitted choices, normalized canonical selections and purposes, dependencies, preferences, versions and fingerprints. Validation ties the exact candidate ID and fingerprint to deterministic findings, contextual state/outcome, explainable evidence, model/schema identity and sanitized failure information. An accepted outcome requires deterministic success plus contextual acceptance or a documented not-required state.

Confirmation requires an owned candidate and exact accepted validation row. Composite FKs bind revision, candidate, validation, fingerprint and accepted status. Confirmation references the version evidence on that candidate. Unique revision ownership prevents conflicting confirmations. Future application code must authenticate the student's confirmation, finalize the owning revision transactionally and bind any internship lock. A fingerprint alone grants no authorization.

Additional inputs represent original and normalized labels, classification/status, canonical references, a self-rating and validation evidence. Database-approved additional skills must be distinct classifications with identity, importance, validation timestamp and evidence. Approved IDs and normalized labels are independently unique per revision. Semantic equivalence and validation provenance remain service responsibilities.

### Skill and question snapshots

An applicable snapshot is paired with the same-revision confirmed stack and revision role. Relational skill entries preserve stable IDs, names, descriptions, source, importance, derived weights, technology ID and label where applicable, optional rating and order. The schema has no master catalogue count or cross-row capacity constraint. Snapshot assembly and capacity checks remain in deterministic services.

V2 reuses the existing private attempt JSONB for question snapshots. Ready or started/submitted/finalized attempts require 24 entries in the snapshot array. The private Pydantic contracts support contiguous order, unique question IDs, four distinct option IDs and one matching key, explanation, primary and optional secondary skill IDs, derived weight, complexity and generation/verification evidence. Future services must invoke those contracts and enforce allocation, option/skill membership, immutable finalized content and private projections. Existing public serializers were untouched.

### Assessment lifecycle, answers and results

- `generation_pending`, `generating`, `generation_failed`, `ready`, `started`, and `submitted` are active. `finalized` and `cancelled` release the active slot. Legacy routes use their existing status vocabulary. Failures can retain structured recovery data in the same attempt.
- V2 preparation has no start or deadline. Once started, the deadline column is constrained to 30 minutes after the start timestamp. Submission timestamp and reason distinguish early and expired attempts. Existing `completed_at` stores finalization. No worker, timer or submission endpoint was added.
- The composite answer FK binds attempt ID and format. V2 answers have unique snapshot-question identity per attempt and support optional selected option, required save time and optional finalization metadata. A missing row or null selection represents unanswered. Legacy response and score defaults retain their prior meaning and are ignored for v2.
- Finalized results store raw correct out of 24, weighted earned/maximum/percentage, three complexity counts and Beginner, Intermediate or Advanced. These fields are null until finalization. The DB checks score ranges and raw-count consistency. Scoring rules and difficulty thresholds remain deferred.
- PostgreSQL enforces key, ownership, lifecycle, timestamp, scope uniqueness, weight and score-range checks. Application services must own authorization, immutable evidence after confirmation/finalization, trusted catalogue selection/versions, capacity, membership inside question JSON, finalization idempotency and expiry recovery. Future autosave can use the v2 partial unique index as its upsert conflict target. Keep database transactions short and outside Gemini calls.

## Migration policy and tests

Upgrade adds nine tables and extends the existing attempt and answer tables. It adds an explicit `legacy` format marker using a safe default and scopes v2 rules by format, preserving all historical ratings, identifiers, snapshots, scores and duplicate records. The answer FK keeps the previous cascade. Downgrade restores the old attempt/answer structure and drops the new tables. It explicitly refuses to run when technical revisions or v2 attempts are present. A rollback after v2 launch requires a separate approved preservation procedure because removing the v2 schema would otherwise discard new-format data.

Exact test command from the repository root:

```powershell
$env:PHASE15_TEST_DATABASE_URL = 'postgresql+psycopg://phase15@127.0.0.1:56415/aiwse_phase15_upgrade_test'
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider backend/tests/test_phase1_persistence.py backend/tests/test_technology_stacks.py backend/tests/test_technical_skill_catalogue.py backend/tests/test_technical_catalogue_routes.py backend/tests/test_technical_domain_catalog.py backend/tests/test_technical_profile_service.py backend/tests/test_technical_profile_routes.py backend/tests/test_student_skill_validation.py backend/tests/test_domain_aware_baseline.py backend/tests/test_assessment_snapshots.py backend/tests/test_assessment_history_projection.py
```

Tested against a newly initialized PostgreSQL 18 cluster on loopback port 56415, using dedicated databases `aiwse_phase15_upgrade_test` and `aiwse_phase15_clean_test`. The initial run reported 258 passes and one assertion failure: PostgreSQL rejected an accepted timeout through a different applicable check than the test expected. Broadened that assertion to either enforcing check and recreated only the two disposable databases. Final result **259 passed in 4.18 seconds** (9 Step 1.5 cases and 250 regressions). Pytest emitted 29 dependency warnings and a pytest-asyncio startup configuration warning.

- Seeded upgrade from the prior head preserved account/profile records, legacy rating value 1, prior score and private snapshot, duplicate answers, and two simultaneous legacy active attempts.
- PostgreSQL verified v2 ratings and null semantics, revision/draft uniqueness, exact stack evidence, failed/cross-owner confirmation rejection, snapshot entries, v2 active/answer uniqueness, 30-minute timestamp consistency and expiry result persistence with saved answers.
- Downgrade refused with v2 data. After fixture removal, downgrade preserved legacy rows, and reapplying reached the new head. A separate clean migration traversed the full source graph and matched the affected ORM column names/nullability and check names.
- Existing catalogue, stack, profile, legacy skill, assessment generation, snapshot and history tests passed. No live Gemini calls ran. The test cluster was stopped and removed.

## Files, limitations and final Git status

Created `backend/app/models/technical_profile.py`, `backend/app/schemas/baseline_snapshot.py`, `backend/alembic/versions/phase1_persistence.py`, `backend/tests/test_phase1_persistence.py`, and this report. Modified `backend/app/models/assessment.py` and `backend/app/models/__init__.py`. Final Git status contains these changes plus all initial Step 1.2–1.4 files. HEAD was unchanged. No commit or push was made.

No deployment or legacy data transition occurred. The legacy active-attempt policy remains open before enabling v2. Confirmation, authenticated writes, immutable application workflows, question generation, timer enforcement, autosave, scoring, frontend and internship locking are deferred. Technology-to-skill mappings remain code-defined and adaptable without new schema columns.

## Step 1.5 acceptance checklist

- [x] Versioned profile and 0–5 preference/skill persistence.
- [x] Owned candidate, validation, confirmed stack and skill snapshot integrity.
- [x] Existing attempt/answer storage extended with scoped v2 constraints.
- [x] Populated legacy upgrade, clean migration, guarded downgrade and reapplication on disposable PostgreSQL.
- [x] Regression tests passed. No deployed schema or historical data changed.
- [x] Implementation report and physical inventory completed. Step 1.6 awaits review.

## Physical column, key, constraint and index inventory

Each table has UUID primary key `id`, generated by the ORM with `uuid.uuid4` and no server default. Timezone-aware `created_at` and `updated_at` default to `now()`. The ORM updates `updated_at` on writes. Other defaults below are server defaults. History indexes support retrieval by parent identity and creation/validation time. Partial indexes support current profile, draft, v2 active attempts, finalized v2 history, v2 answer upserts and approved additional inputs. Composite unique keys with primary ID prefixes support the ownership foreign keys.


### technical_profile_revisions

| Column | PostgreSQL type | Nullable | Database default |
|---|---|---|---|
| `student_id` | `VARCHAR(100)` | No | — |
| `revision_number` | `INTEGER` | No | — |
| `domain_id` | `VARCHAR(80)` | No | — |
| `role_id` | `VARCHAR(100)` | No | — |
| `domain_label` | `VARCHAR(150)` | No | — |
| `role_label` | `VARCHAR(150)` | No | — |
| `catalogue_version` | `VARCHAR(40)` | No | — |
| `skill_catalogue_version` | `VARCHAR(40)` | No | — |
| `technology_catalogue_version` | `VARCHAR(40)` | No | — |
| `rating_semantics_version` | `VARCHAR(40)` | No | — |
| `status` | `VARCHAR(20)` | No | `draft` |
| `finalized_at` | `TIMESTAMP WITH TIME ZONE` | Yes | — |
| `id` | `UUID` | No | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | No | `now()` |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | No | `now()` |

- `FOREIGN KEY(student_id) REFERENCES student_profiles (student_id)`
- `CONSTRAINT ck_technical_revision_lifecycle CHECK ((status IN ('draft', 'abandoned') AND finalized_at IS NULL) OR (status IN ('finalized', 'superseded') AND finalized_at IS NOT NULL AND finalized_at >= created_at))`
- `CONSTRAINT ck_technical_revision_number CHECK (revision_number > 0)`
- `CONSTRAINT uq_technical_revision_number UNIQUE (student_id, revision_number)`
- `CONSTRAINT uq_technical_revision_owner UNIQUE (id, student_id)`
- `CONSTRAINT uq_technical_revision_rating_version UNIQUE (id, rating_semantics_version)`
- `CONSTRAINT uq_technical_revision_role UNIQUE (id, role_id)`
- `CONSTRAINT uq_technical_revision_selection UNIQUE (id, domain_id, role_id)`
- `CREATE UNIQUE INDEX uq_technical_revision_current ON technical_profile_revisions (student_id) WHERE status = 'finalized'`
- `CREATE UNIQUE INDEX uq_technical_revision_draft ON technical_profile_revisions (student_id) WHERE status = 'draft'`

### technical_technology_preferences

| Column | PostgreSQL type | Nullable | Database default |
|---|---|---|---|
| `profile_revision_id` | `UUID` | No | — |
| `technology_id` | `VARCHAR(120)` | Yes | — |
| `original_label` | `VARCHAR(200)` | Yes | — |
| `normalized_label` | `VARCHAR(200)` | Yes | — |
| `self_rating` | `INTEGER` | Yes | — |
| `rating_semantics_version` | `VARCHAR(40)` | No | — |
| `resolution_status` | `VARCHAR(20)` | No | — |
| `id` | `UUID` | No | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | No | `now()` |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | No | `now()` |

- `CONSTRAINT ck_technology_preference_rating CHECK (self_rating BETWEEN 0 AND 5)`
- `CONSTRAINT ck_technology_preference_resolution CHECK ((resolution_status = 'recognized' AND technology_id IS NOT NULL) OR (resolution_status = 'unresolved' AND technology_id IS NULL AND original_label IS NOT NULL AND normalized_label IS NOT NULL))`
- `CONSTRAINT fk_technology_preference_revision FOREIGN KEY(profile_revision_id, rating_semantics_version) REFERENCES technical_profile_revisions (id, rating_semantics_version)`
- `CONSTRAINT uq_technology_preference_canonical UNIQUE (profile_revision_id, technology_id)`
- `CREATE UNIQUE INDEX uq_technology_preference_unresolved ON technical_technology_preferences (profile_revision_id, normalized_label) WHERE technology_id IS NULL`

### technical_skill_ratings

| Column | PostgreSQL type | Nullable | Database default |
|---|---|---|---|
| `profile_revision_id` | `UUID` | No | — |
| `skill_id` | `VARCHAR(180)` | No | — |
| `skill_source` | `VARCHAR(20)` | No | — |
| `self_rating` | `INTEGER` | No | — |
| `rating_semantics_version` | `VARCHAR(40)` | No | — |
| `skill_catalogue_version` | `VARCHAR(40)` | No | — |
| `id` | `UUID` | No | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | No | `now()` |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | No | `now()` |

- `CONSTRAINT ck_technical_skill_rating_range CHECK (self_rating BETWEEN 0 AND 5)`
- `CONSTRAINT ck_technical_skill_rating_source CHECK (skill_source IN ('ROLE_SPECIFIC', 'STACK_SPECIFIC', 'ADDITIONAL'))`
- `CONSTRAINT fk_technical_skill_rating_revision FOREIGN KEY(profile_revision_id, rating_semantics_version) REFERENCES technical_profile_revisions (id, rating_semantics_version)`
- `CONSTRAINT uq_technical_skill_rating UNIQUE (profile_revision_id, skill_id)`



### technology_stack_candidates

| Column | PostgreSQL type | Nullable | Database default |
|---|---|---|---|
| `profile_revision_id` | `UUID` | No | — |
| `domain_id` | `VARCHAR(80)` | No | — |
| `role_id` | `VARCHAR(100)` | No | — |
| `source` | `VARCHAR(20)` | No | — |
| `template_id` | `VARCHAR(120)` | Yes | — |
| `submitted_choices` | `JSONB` | No | — |
| `normalized_choices` | `JSONB` | No | — |
| `supporting_dependencies` | `JSONB` | No | — |
| `preference_snapshot` | `JSONB` | No | — |
| `catalogue_versions` | `JSONB` | No | — |
| `explanation` | `TEXT` | Yes | — |
| `fingerprint` | `VARCHAR(64)` | No | — |
| `status` | `VARCHAR(20)` | No | `submitted` |
| `id` | `UUID` | No | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | No | `now()` |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | No | `now()` |

- `CONSTRAINT ck_stack_candidate_fingerprint CHECK (fingerprint ~ '^[0-9a-f]{64}$')`
- `CONSTRAINT ck_stack_candidate_json_shape CHECK (jsonb_typeof(submitted_choices) = 'array' AND jsonb_typeof(normalized_choices) = 'array' AND jsonb_typeof(supporting_dependencies) = 'array' AND jsonb_typeof(preference_snapshot) = 'object' AND jsonb_typeof(catalogue_versions) = 'object')`
- `CONSTRAINT ck_stack_candidate_source CHECK ((source = 'recommended' AND template_id IS NOT NULL) OR (source = 'custom' AND template_id IS NULL))`
- `CONSTRAINT ck_stack_candidate_status CHECK (status IN ('submitted', 'superseded', 'withdrawn'))`
- `CONSTRAINT fk_stack_candidate_revision_selection FOREIGN KEY(profile_revision_id, domain_id, role_id) REFERENCES technical_profile_revisions (id, domain_id, role_id)`
- `CONSTRAINT uq_stack_candidate_fingerprint UNIQUE (id, fingerprint)`
- `CONSTRAINT uq_stack_candidate_revision UNIQUE (id, profile_revision_id)`
- `CREATE INDEX ix_stack_candidate_history ON technology_stack_candidates (profile_revision_id, created_at)`

### technology_stack_validations

| Column | PostgreSQL type | Nullable | Database default |
|---|---|---|---|
| `candidate_id` | `UUID` | No | — |
| `candidate_fingerprint` | `VARCHAR(64)` | No | — |
| `deterministic_passed` | `BOOLEAN` | No | — |
| `deterministic_findings` | `JSONB` | No | — |
| `contextual_state` | `VARCHAR(30)` | No | — |
| `contextual_outcome` | `VARCHAR(30)` | Yes | — |
| `overall_outcome` | `VARCHAR(30)` | Yes | — |
| `contextual_findings` | `JSONB` | Yes | — |
| `provider_failure` | `JSONB` | Yes | — |
| `model_identifier` | `VARCHAR(120)` | Yes | — |
| `validation_schema_version` | `VARCHAR(40)` | Yes | — |
| `validated_at` | `TIMESTAMP WITH TIME ZONE` | No | `now()` |
| `id` | `UUID` | No | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | No | `now()` |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | No | `now()` |

- `CONSTRAINT ck_stack_validation_approval CHECK (overall_outcome IS DISTINCT FROM 'ACCEPTED' OR (deterministic_passed AND (contextual_state = 'NOT_REQUIRED' OR (contextual_state = 'COMPLETED' AND contextual_outcome IS NOT DISTINCT FROM 'ACCEPTED'))))`
- `CONSTRAINT ck_stack_validation_context_state CHECK (contextual_state IN ('NOT_REQUIRED', 'NOT_RUN', 'COMPLETED', 'INCONCLUSIVE', 'PROVIDER_UNAVAILABLE', 'TIMEOUT', 'INVALID_RESPONSE'))`
- `CONSTRAINT ck_stack_validation_outcome CHECK (overall_outcome IN ('ACCEPTED', 'MODIFICATION_REQUIRED', 'REJECTED', 'CLARIFICATION_REQUIRED') AND (contextual_outcome IS NULL OR contextual_outcome IN ('ACCEPTED', 'MODIFICATION_REQUIRED', 'REJECTED', 'CLARIFICATION_REQUIRED')))`
- `CONSTRAINT ck_stack_validation_provider_state CHECK ((contextual_state IN ('PROVIDER_UNAVAILABLE', 'TIMEOUT', 'INVALID_RESPONSE') AND overall_outcome IS NULL AND contextual_outcome IS NULL AND jsonb_typeof(provider_failure) IS NOT DISTINCT FROM 'object') OR (contextual_state IN ('NOT_REQUIRED', 'NOT_RUN', 'COMPLETED', 'INCONCLUSIVE') AND overall_outcome IS NOT NULL AND provider_failure IS NULL))`
- `CONSTRAINT ck_stack_validation_review_evidence CHECK ((contextual_state IN ('COMPLETED', 'INCONCLUSIVE') AND jsonb_typeof(contextual_findings) IS NOT DISTINCT FROM 'object' AND contextual_outcome IS NOT NULL) OR (contextual_state NOT IN ('COMPLETED', 'INCONCLUSIVE') AND contextual_outcome IS NULL))`
- `CONSTRAINT fk_stack_validation_exact_candidate FOREIGN KEY(candidate_id, candidate_fingerprint) REFERENCES technology_stack_candidates (id, fingerprint)`
- `CONSTRAINT uq_stack_validation_confirmation UNIQUE (id, candidate_id, candidate_fingerprint, overall_outcome)`
- `CREATE INDEX ix_stack_validation_history ON technology_stack_validations (candidate_id, validated_at)`

### confirmed_technology_stacks

| Column | PostgreSQL type | Nullable | Database default |
|---|---|---|---|
| `profile_revision_id` | `UUID` | No | — |
| `candidate_id` | `UUID` | No | — |
| `validation_id` | `UUID` | No | — |
| `candidate_fingerprint` | `VARCHAR(64)` | No | — |
| `validation_outcome` | `VARCHAR(30)` | No | `ACCEPTED` |
| `confirmed_at` | `TIMESTAMP WITH TIME ZONE` | No | `now()` |
| `id` | `UUID` | No | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | No | `now()` |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | No | `now()` |

- `CONSTRAINT ck_confirmed_stack_accepted CHECK (validation_outcome = 'ACCEPTED')`
- `CONSTRAINT fk_confirmed_stack_owned_candidate FOREIGN KEY(candidate_id, profile_revision_id) REFERENCES technology_stack_candidates (id, profile_revision_id)`
- `CONSTRAINT fk_confirmed_stack_successful_validation FOREIGN KEY(validation_id, candidate_id, candidate_fingerprint, validation_outcome) REFERENCES technology_stack_validations (id, candidate_id, candidate_fingerprint, overall_outcome)`
- `CONSTRAINT uq_confirmed_stack_owner UNIQUE (id, profile_revision_id)`
- `CONSTRAINT uq_confirmed_stack_revision UNIQUE (profile_revision_id)`



### technical_additional_inputs

| Column | PostgreSQL type | Nullable | Database default |
|---|---|---|---|
| `profile_revision_id` | `UUID` | No | — |
| `original_label` | `VARCHAR(200)` | No | — |
| `normalized_label` | `VARCHAR(200)` | No | — |
| `technology_id` | `VARCHAR(120)` | Yes | — |
| `skill_id` | `VARCHAR(180)` | Yes | — |
| `classification` | `VARCHAR(40)` | Yes | — |
| `status` | `VARCHAR(30)` | No | `pending` |
| `self_rating` | `INTEGER` | Yes | — |
| `importance` | `VARCHAR(20)` | Yes | — |
| `validation_evidence` | `JSONB` | Yes | — |
| `validated_at` | `TIMESTAMP WITH TIME ZONE` | Yes | — |
| `id` | `UUID` | No | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | No | `now()` |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | No | `now()` |

- `FOREIGN KEY(profile_revision_id) REFERENCES technical_profile_revisions (id)`
- `CONSTRAINT ck_additional_input_approval CHECK (status <> 'approved' OR (classification IS NOT DISTINCT FROM 'DISTINCT_ADDITIONAL_SKILL' AND skill_id IS NOT NULL AND importance IS NOT NULL AND validated_at IS NOT NULL AND jsonb_typeof(validation_evidence) IS NOT DISTINCT FROM 'object'))`
- `CONSTRAINT ck_additional_input_classification CHECK (classification IN ('TECHNOLOGY_ALIAS', 'ROLE_SKILL', 'STACK_SKILL', 'DISTINCT_ADDITIONAL_SKILL', 'SUPPORTING_TECHNOLOGY', 'UNKNOWN_TECHNOLOGY', 'IRRELEVANT_OR_CONFLICTING'))`
- `CONSTRAINT ck_additional_input_importance CHECK (importance IN ('CRITICAL', 'INTERMEDIATE', 'OPTIONAL'))`
- `CONSTRAINT ck_additional_input_rating CHECK (self_rating BETWEEN 0 AND 5)`
- `CONSTRAINT ck_additional_input_status CHECK (status IN ('pending', 'advisory', 'approved', 'rejected', 'unresolved'))`
- `CREATE INDEX ix_additional_input_history ON technical_additional_inputs (profile_revision_id, created_at)`
- `CREATE UNIQUE INDEX uq_approved_additional_label ON technical_additional_inputs (profile_revision_id, normalized_label) WHERE status = 'approved'`
- `CREATE UNIQUE INDEX uq_approved_additional_skill ON technical_additional_inputs (profile_revision_id, skill_id) WHERE status = 'approved'`

### applicable_skill_snapshots

| Column | PostgreSQL type | Nullable | Database default |
|---|---|---|---|
| `profile_revision_id` | `UUID` | No | — |
| `confirmed_stack_id` | `UUID` | No | — |
| `role_id` | `VARCHAR(100)` | No | — |
| `snapshot_version` | `VARCHAR(40)` | No | — |
| `catalogue_versions` | `JSONB` | No | — |
| `id` | `UUID` | No | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | No | `now()` |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | No | `now()` |

- `CONSTRAINT ck_skill_snapshot_versions CHECK (jsonb_typeof(catalogue_versions) = 'object')`
- `CONSTRAINT fk_skill_snapshot_owned_stack FOREIGN KEY(confirmed_stack_id, profile_revision_id) REFERENCES confirmed_technology_stacks (id, profile_revision_id)`
- `CONSTRAINT fk_skill_snapshot_revision_role FOREIGN KEY(profile_revision_id, role_id) REFERENCES technical_profile_revisions (id, role_id)`
- `CONSTRAINT uq_skill_snapshot_profile_owner UNIQUE (id, profile_revision_id)`
- `CONSTRAINT uq_skill_snapshot_role UNIQUE (id, role_id)`
- `CREATE INDEX ix_skill_snapshot_history ON applicable_skill_snapshots (profile_revision_id, created_at)`

### applicable_skill_snapshot_entries

| Column | PostgreSQL type | Nullable | Database default |
|---|---|---|---|
| `snapshot_id` | `UUID` | No | — |
| `role_id` | `VARCHAR(100)` | No | — |
| `skill_id` | `VARCHAR(180)` | No | — |
| `name` | `VARCHAR(180)` | No | — |
| `description` | `TEXT` | No | — |
| `skill_source` | `VARCHAR(20)` | No | — |
| `importance` | `VARCHAR(20)` | No | — |
| `assessment_weight` | `INTEGER` | No | — |
| `technology_id` | `VARCHAR(120)` | Yes | — |
| `technology_label` | `VARCHAR(150)` | Yes | — |
| `self_rating` | `INTEGER` | Yes | — |
| `display_order` | `INTEGER` | No | — |
| `id` | `UUID` | No | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | No | `now()` |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | No | `now()` |

- `CONSTRAINT ck_snapshot_skill_order CHECK (display_order > 0)`
- `CONSTRAINT ck_snapshot_skill_rating CHECK (self_rating BETWEEN 0 AND 5)`
- `CONSTRAINT ck_snapshot_skill_source CHECK (skill_source IN ('ROLE_SPECIFIC', 'STACK_SPECIFIC', 'ADDITIONAL'))`
- `CONSTRAINT ck_snapshot_skill_technology CHECK ((technology_id IS NULL AND technology_label IS NULL AND skill_source <> 'STACK_SPECIFIC') OR (technology_id IS NOT NULL AND technology_label IS NOT NULL))`
- `CONSTRAINT ck_snapshot_skill_weight CHECK ((importance = 'CRITICAL' AND assessment_weight = 3) OR (importance = 'INTERMEDIATE' AND assessment_weight = 2) OR (importance = 'OPTIONAL' AND assessment_weight = 1))`
- `CONSTRAINT fk_snapshot_entry_role FOREIGN KEY(snapshot_id, role_id) REFERENCES applicable_skill_snapshots (id, role_id)`
- `CONSTRAINT uq_snapshot_skill_identity UNIQUE (snapshot_id, skill_id)`
- `CONSTRAINT uq_snapshot_skill_order UNIQUE (snapshot_id, display_order)`



### assessment_attempts

| Column | PostgreSQL type | Nullable | Database default |
|---|---|---|---|
| `student_id` | `VARCHAR(100)` | No | — |
| `status` | `VARCHAR(30)` | No | `'in_progress'` |
| `question_ids` | `JSONB` | No | `'[]'::jsonb` |
| `overall_score` | `FLOAT` | Yes | — |
| `competencies` | `JSONB` | No | `'{}'::jsonb` |
| `generation_metadata` | `JSONB` | Yes | `'{}'::jsonb` |
| `assessment_snapshot` | `JSONB` | Yes | — |
| `started_at` | `TIMESTAMP WITH TIME ZONE` | Yes | — |
| `completed_at` | `TIMESTAMP WITH TIME ZONE` | Yes | — |
| `record_format` | `VARCHAR(20)` | No | `legacy` |
| `profile_revision_id` | `UUID` | Yes | — |
| `skill_snapshot_id` | `UUID` | Yes | — |
| `assessment_spec_version` | `VARCHAR(40)` | Yes | — |
| `scoring_spec_version` | `VARCHAR(40)` | Yes | — |
| `deadline_at` | `TIMESTAMP WITH TIME ZONE` | Yes | — |
| `submitted_at` | `TIMESTAMP WITH TIME ZONE` | Yes | — |
| `submission_reason` | `VARCHAR(20)` | Yes | — |
| `failure_info` | `JSONB` | Yes | — |
| `raw_correct_count` | `INTEGER` | Yes | — |
| `raw_question_count` | `INTEGER` | Yes | — |
| `weighted_earned` | `INTEGER` | Yes | — |
| `weighted_maximum` | `INTEGER` | Yes | — |
| `weighted_percentage` | `NUMERIC(7, 4)` | Yes | — |
| `foundational_correct` | `INTEGER` | Yes | — |
| `application_correct` | `INTEGER` | Yes | — |
| `analytical_correct` | `INTEGER` | Yes | — |
| `initial_difficulty` | `VARCHAR(20)` | Yes | — |
| `id` | `UUID` | No | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | No | `now()` |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | No | `now()` |

- `CONSTRAINT ck_assessment_attempt_format CHECK ((record_format = 'legacy' AND profile_revision_id IS NULL AND skill_snapshot_id IS NULL AND started_at IS NOT NULL) OR (record_format = 'baseline_v2' AND profile_revision_id IS NOT NULL AND skill_snapshot_id IS NOT NULL AND assessment_spec_version IS NOT NULL AND scoring_spec_version IS NOT NULL AND status IN ('generation_pending', 'generating', 'generation_failed', 'ready', 'started', 'submitted', 'finalized', 'cancelled')))`
- `CONSTRAINT ck_assessment_attempt_v2_lifecycle CHECK (record_format = 'legacy' OR (((started_at IS NULL AND deadline_at IS NULL) OR (started_at IS NOT NULL AND deadline_at IS NOT NULL AND started_at >= created_at AND deadline_at = started_at + interval '30 minutes')) AND (status NOT IN ('generation_pending', 'generating', 'generation_failed', 'ready') OR started_at IS NULL) AND (status NOT IN ('started', 'submitted', 'finalized') OR started_at IS NOT NULL) AND (status NOT IN ('ready', 'started', 'submitted', 'finalized') OR (CASE WHEN jsonb_typeof(assessment_snapshot -> 'questions') = 'array' THEN jsonb_array_length(assessment_snapshot -> 'questions') = 24 ELSE false END)) AND ((status IN ('submitted', 'finalized') AND submitted_at IS NOT NULL AND started_at IS NOT NULL AND submitted_at >= started_at AND submission_reason IS NOT NULL AND submission_reason IN ('early', 'expired') AND ((submission_reason = 'early' AND submitted_at < deadline_at) OR (submission_reason = 'expired' AND submitted_at >= deadline_at))) OR (status NOT IN ('submitted', 'finalized') AND submitted_at IS NULL AND submission_reason IS NULL)) AND ((status = 'finalized' AND completed_at IS NOT NULL AND completed_at >= submitted_at) OR (status <> 'finalized' AND completed_at IS NULL))))`
- `CONSTRAINT ck_assessment_attempt_v2_result CHECK (record_format = 'legacy' OR (status = 'finalized' AND (raw_question_count = 24 AND raw_correct_count BETWEEN 0 AND raw_question_count AND weighted_maximum BETWEEN 1 AND 72 AND weighted_earned BETWEEN 0 AND weighted_maximum AND weighted_percentage BETWEEN 0 AND 100 AND foundational_correct BETWEEN 0 AND 12 AND application_correct BETWEEN 0 AND 8 AND analytical_correct BETWEEN 0 AND 4 AND raw_correct_count = foundational_correct + application_correct + analytical_correct AND initial_difficulty IN ('BEGINNER', 'INTERMEDIATE', 'ADVANCED')) IS TRUE) OR (status <> 'finalized' AND raw_question_count IS NULL AND raw_correct_count IS NULL AND weighted_maximum IS NULL AND weighted_earned IS NULL AND weighted_percentage IS NULL AND foundational_correct IS NULL AND application_correct IS NULL AND analytical_correct IS NULL AND initial_difficulty IS NULL))`
- `CONSTRAINT fk_assessment_attempt_owned_revision FOREIGN KEY(profile_revision_id, student_id) REFERENCES technical_profile_revisions (id, student_id)`
- `CONSTRAINT fk_assessment_attempt_owned_snapshot FOREIGN KEY(skill_snapshot_id, profile_revision_id) REFERENCES applicable_skill_snapshots (id, profile_revision_id)`
- `CONSTRAINT uq_assessment_attempt_format UNIQUE (id, record_format)`
- `CREATE INDEX ix_assessment_attempts_student_id ON assessment_attempts (student_id)`
- `CREATE INDEX ix_baseline_v2_attempt_history ON assessment_attempts (student_id, completed_at DESC) WHERE record_format = 'baseline_v2' AND status = 'finalized'`
- `CREATE UNIQUE INDEX uq_active_baseline_v2_attempt ON assessment_attempts (student_id) WHERE record_format = 'baseline_v2' AND status IN ('generation_pending', 'generating', 'generation_failed', 'ready', 'started', 'submitted')`

### assessment_answers

| Column | PostgreSQL type | Nullable | Database default |
|---|---|---|---|
| `attempt_id` | `UUID` | No | — |
| `question_id` | `UUID` | Yes | — |
| `response` | `TEXT` | No | `''` |
| `score` | `FLOAT` | No | `0` |
| `competency` | `VARCHAR(80)` | Yes | — |
| `record_format` | `VARCHAR(20)` | No | `legacy` |
| `snapshot_question_id` | `VARCHAR(120)` | Yes | — |
| `selected_option_id` | `VARCHAR(80)` | Yes | — |
| `saved_at` | `TIMESTAMP WITH TIME ZONE` | Yes | — |
| `finalized_at` | `TIMESTAMP WITH TIME ZONE` | Yes | — |
| `id` | `UUID` | No | — |
| `created_at` | `TIMESTAMP WITH TIME ZONE` | No | `now()` |
| `updated_at` | `TIMESTAMP WITH TIME ZONE` | No | `now()` |

- `FOREIGN KEY(question_id) REFERENCES assessment_questions (id) ON DELETE CASCADE`
- `CONSTRAINT ck_assessment_answer_format CHECK ((record_format = 'legacy' AND question_id IS NOT NULL AND competency IS NOT NULL AND snapshot_question_id IS NULL AND selected_option_id IS NULL AND saved_at IS NULL AND finalized_at IS NULL) OR (record_format = 'baseline_v2' AND question_id IS NULL AND snapshot_question_id IS NOT NULL AND length(snapshot_question_id) > 0 AND saved_at IS NOT NULL AND (selected_option_id IS NULL OR length(selected_option_id) > 0) AND (finalized_at IS NULL OR finalized_at >= saved_at)))`
- `CONSTRAINT fk_assessment_answer_attempt_format FOREIGN KEY(attempt_id, record_format) REFERENCES assessment_attempts (id, record_format) ON DELETE CASCADE`
- `CREATE INDEX ix_assessment_answers_attempt_id ON assessment_answers (attempt_id)`
- `CREATE UNIQUE INDEX uq_baseline_v2_answer_question ON assessment_answers (attempt_id, snapshot_question_id) WHERE record_format = 'baseline_v2'`


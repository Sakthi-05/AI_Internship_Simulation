# Phase 1 · Step 1.6 — Authentication and student profile

## Repository and inspection

- Root — `C:/Sakthi Mageswari V/Major_Project/AI_Internship_Simulation_Final`.
- Branch — `multi-agent-system`, HEAD `05f29dc63aec6d8bb8c5f169cc1ccaabb7c2cd59`.
- Initial working tree — modified students router, application entrypoint, model registry, assessment models and technical-domain catalogue. Untracked Step 1.2–1.5 catalogue/API/service/schema/test files, Phase 1.5 migration and reports for Steps 1.1–1.5. Earlier changes were preserved.
- Inspected the five reports, authentication/password service, JWT and dev token handlers, student profile and technical-profile routes, all three catalogues, stack assembly/validation, Gemini service, profile and assessment persistence models, private baseline snapshot contract, Alembic Phase 1.5 revision, and assessment/intelligence/internship route entry points.
- Source migration head remains `phase1_persistence_001`. The separate onboarding test database was migrated from empty to this head. No deployed database was inspected or changed.

## Authentication and authorization

Existing registration, login, password hashing and PBKDF2-to-bcrypt upgrade behavior remain in use. JWT access keeps the existing signing algorithm and 24-hour expiry. Signature validation now requires both a subject and expiration, rejects expired or conflicting identity claims, and returns a sanitized HTTP 401. `/api/auth/me` loads the current account. Onboarding requires an existing persisted student account with matching token permissions. Account state is checked again before locked writes, including after AI calls. The legacy intelligence administrator listing now uses the persisted administrator-role dependency. Test-only signers use the application issuer.

The public `/api/dev/token` route and module were removed in every environment. Previously minted tokens without expiration are rejected. The old development login control remains in the frontend pending its scheduled integration. It will receive HTTP 404; normal registration and sign-in are available.

Personal profile PUT is explicitly allowlisted and rejects extra fields. The existing `domain` is business/industry context. The legacy `role` can be edited by legacy students, while versioned students change technical role through the revision workflow. New accounts initialize empty baseline and current competency maps. Ordinary versioned profile responses cannot use legacy scores, flags, recommended level or recommendations to indicate assessment completion. Historical results remain available through the legacy history API.

## Revision lifecycle and persisted selections

The authenticated student's existing account row is the serialization lock. Draft allocation reads the highest revision number only after acquiring that lock. An equivalent draft is returned idempotently. Changing the role/domain requires the draft's current `updated_at` token. An evidence-free draft can change in place. Once preferences, skill ratings, candidates or additional inputs exist, the previous draft becomes abandoned and the replacement starts without copied selections. Abandoned drafts, candidate evidence and validation history remain readable by ID. Draft mutations require the current UTC version token. The current finalized revision can coexist with a newer draft.

Technology preference updates use canonical aliases and strict 0–5 ratings. JSON null remains unrated. Unresolved labels are stored separately and cannot become trusted technology IDs. Duplicate aliases in one submission are rejected. Role-skill ratings resolve against the canonical catalogue. Stack-specific and additional ratings resolve against the current accepted stack and approved applicable scope, with source and catalogue version taken from the server. Rating 0 on a mandatory role skill blocks finalization. Critical rating 1 returns an informational warning and satisfies completeness.

Recommendations use saved preferences and role ratings, preserve curated ordering and make no AI call or candidate write. Candidate submission accepts either a template ID or custom choices. It preserves original and normalized choices, purpose assignments, supporting prerequisites, an authoritative preference snapshot, version metadata, optional explanation and a server-computed content fingerprint. A materially different candidate supersedes the earlier submission without updating its evidence. For safety, changes to any persisted technology preference require a new current candidate, even if that technology was unused in the previous candidate.

## Stack validation and AI transaction boundaries

Validation checks the owned mutable draft and exact candidate under the account lock, captures the immutable request, and commits before using the bounded Step 1.4 Gemini path. Definitive deterministic failures and unchanged templates skip Gemini. Existing accepted decisions for unchanged candidates can be reused. A second short transaction rechecks the owner, fingerprint, draft, current preferences and catalogue versions. A result completed against changed context is preserved as historical and cannot authorize confirmation. Concurrent identical submissions can reuse the first completed accepted record. External Gemini calls are not exactly-once.

Persisted outcomes include deterministic findings, contextual state and decision, corrections, model and schema version, and the candidate fingerprint. Provider failures persist a sanitized retryable record and return HTTP 503. Corrections stay advisory and require a separate submission. No raw prompt, provider credentials or hidden system instructions are returned. The ordinary draft view publishes only scoped validation projections.

## Additional skill validation and scope

Input preserves original and normalized labels. Exact normalized duplicates are rejected before review. Canonical aliases, existing role skills, stack skills and supporting technologies resolve deterministically where possible. Resolution does not change an existing rating. A distinct or ambiguous input uses the structured Gemini reviewer against the current validated candidate and applicable skills, with untrusted labels embedded as JSON data and canonical references checked. No student profile or account identity is sent.

Distinct findings are advisory until the student explicitly includes the input through the scope endpoint. The backend then requires matching candidate ID and fingerprint, a supported importance, a nonzero or currently unset rating, and a deterministically valid assembled catalogue. IDs are the canonical role plus `_additional_` and the SHA-256 digest of the normalized label. Approved inputs preserve the description and importance for future snapshot materialization. Previously approved evidence bound to a replaced candidate requires revalidation. Rating 0 excludes the input. Pending, rejected or unresolved items may be explicitly excluded so they no longer block confirmation. Capacity conflicts return the contributing IDs and preserve mandatory skills. Semantic duplicate judgements use contextual review and canonical reference checking. No unverifiable technology becomes approved through AI.

## Preview, confirmation and frozen profile

The preview combines mandatory role skills, current validated stack skills and approved included additions. It includes stable identity, labels, source, importance, weight, technology links, ratings, missing values, notices, capacity and blockers. The scope token binds revision, candidate, validation, current preferences, catalogue versions, skill identities, ratings and additional input decisions. No client-supplied skill list or approval flags are accepted.

Finalization checks personal name/career goal, exact owned validation, current candidate and complete rated scope, then writes the confirmation, snapshot, snapshot entries and revision transition in one transaction. The prior current revision is superseded only within a successful replacement transaction. Repeated identical confirmation returns the same snapshot. Conflicting or stale confirmation returns HTTP 409. Revision timestamps are serialized in UTC for stable replays. Later changes require a new draft. Historical snapshots keep their original definitions independently of future catalogue mappings.

Onboarding status is derived from personal data, draft/candidate/validation records, preferences, applicable ratings and additional scope. A finalized revision reports that baseline assessment is required and internship eligibility is false. No assessment attempt, score, initial difficulty, competency result, or internship is created.

## Endpoint security matrix

Routes below use prefix `/api/students/me`. Every new endpoint requires a current persisted student account. Ownership derives from the signed-in account and every referenced revision, candidate, validation and input is checked within that scope. Cross-owner resources return 404. All write requests reject undeclared fields. Protected across the matrix are identity, status, scores, competency, eligibility, validation evidence and approved scope. Only server decisions write those fields.

| Method and suffix | Lifecycle and ownership | Writable inputs | Gemini | DB changes |
|---|---|---|---|---|
| GET `/onboarding-status` | Own account, any | None | No | No |
| GET `/technical-profile-v2` | Own finalized and active draft | None | No | No |
| GET `/technical-profile-v2/history` | Own finalized and superseded revisions | None | No | No |
| POST `/technical-profile-v2/drafts` | Own account and active draft if any | Domain ID, role ID, expected version for replacement | No | Create, update or abandon draft |
| GET `/technical-profile-v2/drafts/{id}` | Own revision, including abandoned | None | No | No |
| PUT `/technical-profile-v2/drafts/{id}/technology-preferences` | Own mutable draft | Expected version, preference patch | No | Preferences and draft version |
| PUT `/technical-profile-v2/drafts/{id}/skill-ratings` | Own mutable draft | Expected version, optional candidate ID, ratings patch | No | Ratings and draft version |
| GET `/technical-profile-v2/drafts/{id}/stack-recommendations` | Own active draft | None | No | No |
| POST `/technical-profile-v2/drafts/{id}/stack-candidates` | Own mutable draft | Expected version, template or choices, optional explanation | No | Candidate history and draft version |
| POST `/technical-profile-v2/drafts/{id}/stack-candidates/{candidate_id}/validate` | Own active draft/candidate | Expected version | Conditional | Validation or recoverable failure |
| POST `/technical-profile-v2/drafts/{id}/additional-inputs` | Own mutable draft | Expected version, label, optional rating | No | Additional input and draft version |
| POST `/technical-profile-v2/drafts/{id}/additional-inputs/{input_id}/validate` | Own active draft/input, accepted stack for distinct inputs | Expected version | Conditional | Classification and evidence |
| PUT `/technical-profile-v2/drafts/{id}/additional-inputs/{input_id}/scope` | Own mutable draft/input | Expected version, exclusion and optional rating | No | Selected scope, rating and draft version |
| GET `/technical-profile-v2/drafts/{id}/applicable-skills` | Own active draft and owned candidate | Optional candidate query selector | No | No |
| POST `/technical-profile-v2/drafts/{id}/finalize` | Own active draft, or exact replay on finalized or superseded revision | Candidate ID, validation ID, fingerprint and preview version | No | Atomic confirmation, snapshot and revision transition |
| POST `/technical-profile-v2/drafts/{id}/abandon` | Own mutable draft | Expected version | No | Abandon draft, retain evidence |

Draft and candidate creation return 200 for deterministic replay. New additional inputs return 201. Success reads and processed decisions return 200. Missing/invalid authentication returns 401, insufficient role returns 403, unowned resources return 404, stale/lifecycle conflicts return 409, malformed input returns 422 and recoverable provider failures return 503.

Example successful status: `{"state":"TECHNICAL_PROFILE_FINALIZED","requirements":["BASELINE_ASSESSMENT_REQUIRED"],"baseline_assessment_required":true,"internship_eligible":false,"draft_id":null,"finalized_revision_id":"<revision UUID>"}`. An outdated confirmation returns HTTP 409 with `{"detail":{"code":"STALE_CONFIRMATION","message":"Reload and explicitly confirm the current applicable skill preview."}}`. An incompatible submitted candidate returns a validation record with outcome `MODIFICATION_REQUIRED`, deterministic issues, no approval and contextual state `NOT_RUN`.

## Legacy compatibility and transition policy

Students with no versioned history retain the existing assessment and generation flow. After a student enters versioned onboarding, the old technical profile and student skill PUTs, intelligence profile PUT and alternative assessment POST, and legacy assessment start/submit are gated. General personal updates remain available, except legacy role writes. Legacy recommendation and new direct internship generation are blocked for versioned students. Existing generation request replay can return the already stored internship to its owner. Slow legacy write paths recheck the transition gate at commit without keeping the new account lock open across their AI work. Existing practical internship interactions use their existing context. Versioned finalization is deferred while a not-started/in-progress internship or v2 baseline is active.

Historical reads and stored ratings, answers, snapshots and scores are preserved. Existing unfinished legacy attempts are left unchanged and cannot confer new-format completion. The decision to resume, archive or otherwise handle those attempts remains open before Step 1.9. If several exist, no canonical attempt is chosen. Catalogue compatibility, primary-language assessment mapping refinement, and finer Optional coverage policy remain for Step 1.7. No migration was added and no technology-to-skill mappings changed.

## Verification and demonstrated onboarding

The tests ran against a disposable PostgreSQL 18 cluster on loopback port 56416. The two migration regression databases were separately created and reset before their clean/seeded migration checks. The root regression suite used a fourth isolated database with live Gemini disabled. No application database or live Gemini endpoint was used.

Exact backend suite command:

```powershell
$env:PHASE15_TEST_DATABASE_URL = 'postgresql+psycopg://phase15@127.0.0.1:56416/aiwse_phase15_upgrade_test'
$env:PHASE16_TEST_DATABASE_URL = 'postgresql+psycopg://phase16@127.0.0.1:56416/aiwse_phase16_test'
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider --tb=short backend/tests/test_technical_onboarding.py backend/tests/test_password_migration.py backend/tests/test_phase1_persistence.py backend/tests/test_technology_stacks.py backend/tests/test_technical_skill_catalogue.py backend/tests/test_technical_catalogue_routes.py backend/tests/test_technical_domain_catalog.py backend/tests/test_technical_profile_service.py backend/tests/test_technical_profile_routes.py backend/tests/test_student_skill_validation.py backend/tests/test_domain_aware_baseline.py backend/tests/test_assessment_snapshots.py backend/tests/test_assessment_history_projection.py
```

Exact root integration command:

```powershell
$env:TEST_DATABASE_URL = 'postgresql+psycopg://phase16@127.0.0.1:56416/aiwse_phase16_legacy_test'
$env:GEMINI_API_KEY = ''
.\.venv\Scripts\python.exe -B -m pytest -p no:cacheprovider --tb=short tests/test_module1_student_assessment.py::test_register_login_and_reject_duplicates tests/test_assessment_snapshot_integration.py
```

The full backend suite passed **313 tests** (16 onboarding cases and 297 regressions), including the two live PostgreSQL Step 1.5 migration tests. The first onboarding run found that equal finalization timestamps serialized with different UTC offsets on immediate and replay responses. Normalizing the revision response to UTC corrected the issue. The final backend run reported 428 dependency warnings and a pytest-asyncio configuration startup warning. The separate registration and legacy assessment snapshot suite passed **6 tests**, with 16 dependency warnings and the same startup warning.

| Role | Demonstrated curated stack | Result |
|---|---|---|
| Frontend Developer | React frontend | Finalized, snapshot retrieved, baseline required |
| Backend Developer | Python backend | Finalized, snapshot retrieved, baseline required |
| Full Stack Developer | React and Python | Finalized, snapshot retrieved, baseline required |
| Data Analyst | Python analytics | Finalized, snapshot retrieved, baseline required |
| Mobile Application Developer | React Native | Finalized, snapshot retrieved, baseline required |

The role flows used willingness rating 1 for required technologies and applicable skills, validated a canonical additional input, finished scope and replayed finalization. The separate mocked Django custom flow verified no transaction during provider operation, advisory vs explicit additional approval, exclusion and prevention of stale confirmation. Negative cases covered incompatible stacks, timeouts, invalid AI output, changed preferences during review, missing/invalid/expired authentication, wrong roles, protected fields, cross-owner resources, mandatory rating zero, alternate legacy writes, obsolete confirmation, finalized mutation, semantic duplicate advisory, tier capacity, rollback after snapshot writes and concurrent draft/finalization. Tests confirmed no baseline attempt was generated by onboarding.

## Files, final Git state and acceptance

- Created `backend/app/api/routes/technical_onboarding.py`, `backend/app/schemas/technical_onboarding.py`, `backend/app/services/{onboarding_access,onboarding_validation,technical_onboarding}.py`, `backend/tests/test_technical_onboarding.py`, and this report.
- Modified JWT/account security, auth, students, assessments, intelligence and generation route guards, application router registration, empty unassessed profile competency defaults, and contextual review contract/model provenance. Removed `backend/app/api/routes/dev_auth.py`. Updated legacy test token helpers to issue expiring tokens.
- The working tree contains these changes and previously present Step 1.2–1.5 changes. Migration head remains unchanged. No commit, push, production operation, frontend work, baseline allocation, or internship locking was performed.

- [x] Account-owned authenticated onboarding, strict ratings and immutable revision workflow implemented.
- [x] Persisted recommendation inputs, stack validation evidence, safe contextual AI boundary, and explicit scope selection implemented.
- [x] All five authenticated PostgreSQL flows finalized with canonical snapshots and baseline required.
- [x] Legacy bypasses were gated while legacy assessment history and original record values remain readable.
- [x] PostgreSQL, regression and mocked-provider results documented. Live Gemini behavior remains unverified.
- [x] Step 1.6 ends here. Step 1.7 awaits review.


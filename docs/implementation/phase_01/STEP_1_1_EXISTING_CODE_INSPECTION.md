# Phase 1 · Step 1.1 — Existing code inspection

## 1. Executive summary

Module 1 already connects account registration and login, profile editing, technical-domain selection and familiarity ratings, baseline generation and submission, saved results, and internship generation. Preserve bearer authentication, the technical-profile transaction pattern, private question snapshots, ownership checks, and completed-history projections. The current seven-question mixed-format assessment, domain model, AI fallback and grading, and mean-based classification conflict with the finalized methodology. A second assessment API writes the same completion and recommendation fields and must be included in the transition.

## 2. Repository verification

- Root — `C:/Sakthi Mageswari V/Major_Project/AI_Internship_Simulation_Final`.
- Active and target branch — `multi-agent-system`.
- Inspected commit — `05f29dc63aec6d8bb8c5f169cc1ccaabb7c2cd59`.
- Initial Git status — clean, including untracked files. No pre-existing changes were reported.
- Evidence is static at this commit. No service, test, database, migration or Gemini call was run. Deployed settings, revision, data and provider behavior remain unverified.

## 3. Existing architecture

```mermaid
flowchart LR
    O[React Onboarding] --> A[AuthContext and Axios]
    H[AssessmentHistory] --> A
    A --> R[FastAPI auth, students and assessments routers]
    R --> S[Auth, technical profile and assessment services]
    S --> C[Python domain catalogue]
    S --> P[SQLAlchemy and PostgreSQL]
    S --> G[AIService provider factory]
    G --> M[Gemini or MockAIService]
    S --> F[Domain-specific generation fallback]
    A --> I[Internship generation router]
    I --> P
    I --> D[Company, project, task and scenario generators]
```

## 4. Source and configuration inventory

Paths in the evidence below are relative to the repository. Backend shorthand: **AS** = `backend/app/services/assessment_service.py`, **TP** = `backend/app/services/technical_profile_service.py`, **CAT** = `backend/app/services/technical_domain_catalog.py`, **REC** = `backend/app/services/recommendation.py`, **INT** = `backend/app/services/intelligence_service.py`. Route filenames refer to `backend/app/api/routes/` unless indicated. **UI** = `frontend/src/pages/Onboarding.jsx`, **HIST** = `frontend/src/components/AssessmentHistory.jsx`. Symbols and line ranges refer to the inspected commit.

- Backend composition and dependencies — `backend/app/main.py` mounts routers, `core/database.py` supplies sessions, `core/config.py` defines settings, `core/security.py` supplies identity and role checks, and `api/deps.py` contains downstream ownership helpers. Dependencies are in `backend/requirements.txt`. Configuration entry points include `backend/alembic.ini`, `backend/alembic/env.py`, `docker/docker-compose.yml` and the Dockerfiles.
- Backend implementation — auth/student/assessment/intelligence/generate/admin routes, AS, TP, CAT, REC, INT, `services/auth_service.py`, `core/passwords.py`, `services/ai/ai_service.py`, `models/{user,assessment,intelligence,technical_domain_rating,base,enums}.py`, `schemas/generation.py`, and Alembic revisions described below.
- Frontend — `frontend/package.json`, Vite config, `src/App.jsx`, UI, HIST, `src/lib/{technicalProfile,assessmentHistory}.js`, `src/context/{AuthContext,SimulationContext}.jsx`, `src/api/client.js`, and `src/components/{RequireSimulation,RequireAdmin}.jsx`. Auth, profile and assessment are stages on the entry page. Playwright config lives in `frontend/playwright.module1.config.js`.
- Reference documentation — `README.md`, `docs/{API,ARCHITECTURE,DATABASE_SCHEMA,INSTALLATION,INTEGRATION,VERIFICATION}.md`, `docs/integration/{MODULE_CONTRACT,LOCAL_TEST_PLAN,ADAPTIVE_INTELLIGENCE}.md`, and `backend/TESTING_POSTGRES.md`. Executable source takes precedence over documentation.

## 5. Backend implementation

Registration normalizes email, creates a student account, hashes the password and returns a bearer token. Login verifies modern bcrypt or legacy PBKDF2 and upgrades an eligible hash after successful verification. The JWT dependency checks signature and claims. The privileged role dependency additionally checks the persisted account. Student routes scope reads and writes to the token subject. Profile creation is lazy via INT `get_or_create_profile`. Its default baseline and current competency values are prepopulated before evidence exists. [Evidence: `auth.py`, `services/auth_service.py:17–79`, `core/passwords.py:23–116`, `core/security.py:33–106`, INT `get_or_create_profile`.]

CAT defines five technical-domain IDs: `software_development`, `debugging_code_review`, `devops_cloud_operations`, `cybersecurity_incident_response`, `data_analysis_qa_testing`. It uses immutable dataclasses and slug-derived technology IDs. It has no role entity. Student `domain` is a separate industry context. `role` is a mutable string; the UI array and REC `ROLE_STACKS` contain eight labels, including AI Engineer, Data Engineer, Cybersecurity, DevOps Engineer and Mobile Developer. TP validates exact domain membership, duplicates and the complete set of integer 1–5 technology ratings. It uses a locked profile, a PostgreSQL upsert and a savepoint; former-domain ratings survive. Unavailable IDs remain visible as unavailable. AS `SKILL_CATALOG` defines 12 seed entries, including Communication. `replace_student_skills` accepts names, rejects duplicate normalized names and creates missing skill rows. No connected additional-skill semantic validation, alias canonicalization or role linkage was found. [Evidence: CAT `TECHNICAL_DOMAINS`, TP `validate_technical_domain_ratings`, `save_technical_domain_ratings`, `get_student_technical_profile`; UI:75–93; REC `ROLE_STACKS`; AS:282–295,405–465; `students.py:23–168`.]

## 6. Frontend implementation

`App.jsx` routes onboarding and wraps simulation and administrative pages with route guards. `AuthContext.jsx` stores the bearer session locally, hydrates it and clears it on logout/auth failures via the Axios client integration. Onboarding keeps profile fields, selected domain/ratings, attempt and answers in component state. It saves the free-text/selected profile first, then loads catalogue and persisted technical profile through `lib/technicalProfile.js`. Technical editing rates every listed technology. The screen has no role-specific skill selector or additional-skill validation call. All assessment questions render in one form with editable radio/short-text responses. Start resets local answers even when the API returns an existing attempt. There is no countdown, dedicated navigation or autosave. The result view uses the returned assessment evaluation and refreshed profile. HIST retrieves saved history and an individual result, guards against stale responses and handles missing historical values. Ready state is driven by profile assessment state plus technical-profile readiness. [Evidence: UI:96–155,183–192,250–430,513–514,610–890; HIST:24–46,76–139,197–245; `src/context/AuthContext.jsx:9–99`; `src/api/client.js`; `src/App.jsx`.]

## 7. Database schema and relationships

All listed tables use UUID `id` primary keys and timestamp mixins. Column lengths below follow the ORM. Names in the diagram connected by edges are actual foreign keys.

```mermaid
erDiagram
    USERS { 
        uuid id PK
        string student_id UK
    }
    STUDENT_PROFILES ||--o{ STUDENT_TECHNICAL_TECHNOLOGY_RATINGS : owns
    SKILLS ||--o{ STUDENT_SKILLS : referenced_by
    ASSESSMENT_ATTEMPTS ||--o{ ASSESSMENT_ANSWERS : owns
    ASSESSMENT_QUESTIONS ||--o{ ASSESSMENT_ANSWERS : referenced_by
```

| Table and source | Columns and integrity | Phase 1 implications |
|---|---|---|
| `users` · `models/user.py:13–29` | Email varchar(255), password hash varchar(255), full name varchar(200), role varchar(30), student ID varchar(100). Unique email and student ID indexes. | Retain student ID across identity contracts. Profile/attempt/student skill ownership uses the string identity without a user FK. |
| `student_profiles` · `models/intelligence.py:13–35` | Unique indexed student ID varchar(100); nullable personal/academic strings, industry domain varchar(150), technical domain varchar(80), role varchar(150), integer year, text summary; JSONB skills, strengths, weaknesses, baseline/current competencies and recommendation; difficulty varchar(30), timezone-aware last assessed. | Add canonical role and applicable selection context. Preserve industry and legacy technical domain. Split verified baseline classification from mutable adaptation state. |
| `student_technical_technology_ratings` · `models/technical_domain_rating.py:9–36` | Student ID FK → profile student ID (cascade); domain varchar(80), technology varchar(120), integer rating checked 1–5. Unique student/domain/technology tuple; separate student and domain indexes. | Extend compatibility and rating policy while retaining rows for retired IDs. No technology or domain FK. |
| `skills` · `models/assessment.py:14–22` | Name varchar(120) with unique index, category varchar(80), nullable text description. | Needs stable role-specific identity, role relation, importance and weight; global name uniqueness conflicts with repeated labels across roles. |
| `student_skills` · `models/assessment.py:25–40` | Student ID varchar(100) indexed, skill UUID FK (cascade), integer self-rating, unique student/skill tuple; ORM relationship to skill. | No range check and no selection provenance or approval state. |
| `assessment_questions` · `models/assessment.py:43–56` | Text prompt, competency varchar(80) indexed, type and difficulty varchar(30), options/rubric JSONB, nullable key varchar(20), domain varchar(80), Boolean active. | Needs primary skill, complexity, importance, assigned weight, correctness explanation and verification provenance for new records. |
| `assessment_attempts` · `models/assessment.py:59–79` | Indexed student ID varchar(100), status varchar(30), JSONB question IDs/competencies/metadata/private snapshot, nullable float overall score, timezone-aware start and completion. ORM answers cascade/delete-orphan. | Membership currently uses JSONB rather than an attempt–question join. Add durable deadlines, ready/failure state, versioned metrics and active-attempt uniqueness. |
| `assessment_answers` · `models/assessment.py:82–100` | Attempt and question UUID FKs (cascade); attempt index and ORM back-reference; text response, float score, competency varchar(80). | Add unique attempt/question, draft timestamps or revision and finalization rules. Define retention before changing delete behavior. |

Results and AI generation/evaluation provenance live on attempts and answers. No dedicated baseline result, AI-operation, domain, role or technology tables were found. User/profile and user/attempt links are logical student-ID joins. Snapshots currently include ordered questions and private keys, technical domain and technology ratings, and completion metrics. Full profile, role, catalogue and skill context are absent.

Migration evidence: `add_adaptive_intelligence.py` creates student profiles, `add_module1_student_management.py:13–102` adds academic/recommendation fields and account/skill/assessment tables. After the subsequent revisions and `alembic_version_width.py`, `student_technical_domain_ratings.py:18–55` adds selected technical domain and ratings. `baseline_attempt_snapshots.py:18–22` adds nullable JSONB without historical backfill. The source graph continues through notification cooldown and company templates to `sprint_blocked_status_001`. This is source revision ancestry. The deployed schema revision is unknown.

## 8. API inventory and workflow traces

These are actual router connections. Except where specified, response shapes below are service dictionaries, with Pydantic for input and dependencies for access.

| Workflow and frontend entry | HTTP → handler → service | Persistence, response, UI and failure handling |
|---|---|---|
| 1. Register/login — UI auth submit → AuthContext | POST `/api/auth/register` → `register` → `register_student`; POST `/api/auth/login` → `login_route` → `login`; GET `/api/auth/me` → `me`. `RegisterRequest`/`LoginRequest`. | Account insert or lookup and legacy hash update. Token plus identity hydrates auth state; invalid credentials and duplicate email surface as form errors. |
| 2. Profile — UI initial load and `saveProfile` | GET/PUT `/api/students/me` → `my_profile`/`update_my_profile` → INT `get_or_create_profile`, AS `list_student_skills`; `ProfileUpdate`. | GET can create/commit a profile; PUT updates academic and role/industry fields and optionally recomputes recommendation. Returned `profile_complete` and `assessed` determine UI stage. |
| 3. Domain/role — UI role dropdown and technical domain selection | Profile PUT stores role string; GET `/api/technical-domains` → `technical_domains` → CAT `list_technical_domains`. | Domain catalogue read returns `{domains}` without DB writes. No API binds role to technical domain. |
| 4. Technology and skills — UI technical-profile helpers | GET/PUT `/api/students/me/technical-profile` → `my_technical_profile`/`update_my_technical_profile` → TP. Separate GET `/api/skills` → `skills`; PUT `/api/students/me/skills` → `update_my_skills` → AS. | TP PUT checks complete 1–5 sets, upserts then projects/commits or rolls back with 422 for catalogue errors; UI sets active profile. Skills GET seeds/commits. Skills PUT replaces ratings and updates profile; no live calls from UI for these separate skills endpoints. |
| 5. Additional skills | No dedicated frontend or API path. `SkillUpdate` and AS `replace_student_skills` are the closest existing path. | Strict 1–5 and normalized duplicate checks, with persistence by name; unknown names may be inserted. No independent AI relevance/alias/compatibility decision. |
| 6–7. Generate/initiate — UI `beginAssessment` | POST `/api/assessments/start` → `start` → AS `start_attempt`, `generate_dynamic_baseline_questions`, `_create_snapshot_attempt`. | Returns active attempt or validates technical profile, seeds bank, obtains a generated/fallback set and commits questions + attempt + private snapshot. Returned public id/status/start/questions/generation populate UI; keys/rubrics excluded. Start and generation are one action. |
| 8. Submit — UI `submitAssessment` | POST `/api/assessments/{attempt_id}/submit` → `submit` → AS `submit_attempt`. `SubmitAttempt` contains question ID + response pairs. | Attempt row lock, owner/state checks, require every expected ID once with nonblank response. 404 for inaccessible, 409 for finalized, 400 for incomplete. UI retains local answers on errors, and re-reads profile/latest after an ambiguous transport failure. |
| 9–11. Grade, classify and persist — same submit | AS `_evaluate_attempt_answers` → `calculate_baseline_results` → `baseline_difficulty` → REC `build_simulation_recommendation`. | MCQ keys compare on server; rubric responses need Gemini. Provider errors return retryable 503. Writes answers, completion snapshot, scores, profile recommendation/time, current and baseline competencies before handler commit. Response contains overall, competencies, profile and evaluation. UI merges profile and moves to ready. |
| 12. Results/history — UI and HIST | GET `/api/assessments/latest` → `latest`; GET `/api/assessments/history` → `history`; GET `/api/assessments/{attempt_id}` → `result`; AS `latest_result`, `assessment_history`, `historical_result`. | Owner-scoped completed projections, latest result envelope, history items with total/limit/offset and detail projection. Legacy fields remain unavailable if absent; UI renders details, competency comparisons and pagination/error states. |
| 13. Internship — UI `startInternship` | GET `/api/students/me/recommendation` is available and returns 409 before assessment; UI instead uses profile recommendation and POSTs `/api/generate` → `generate_internship_simulation` → `_resolve_generation_inputs` and `_build_internship`. | Generation validates owner, uses request idempotency where supplied, prefers assessed profile parameters, builds company/project/team/simulation/task paths/scenario and returns `GenerationResponse`. UI updates SimulationContext and navigates. A direct request without an assessed profile uses posted parameters. |
| Legacy alternate assessment | POST `/api/intelligence/assessment` → `run_assessment` → INT `assess_student`; GET/PUT `/api/intelligence/profile` → `profile`/`update_profile`. | Authenticated profile writes; Gemini or heuristic scoring can stamp completion without an assessment-attempt history record. Profile PUT separately changes role/domain/skills. |
| Administration | GET/POST `/api/admin/questions`, PUT/DELETE `/api/admin/questions/{question_id}` → admin handlers in `assessments.py:86–115`. | Privileged persisted-account check; reads key/rubric, writes via AS question functions or deactivates. Separate from generated per-attempt question selection. |

```mermaid
flowchart TD
    A[Register or sign in] --> B[Load and save student profile]
    B --> C[Choose technical domain and rate its technologies]
    C --> D[Click Start assessment]
    D --> E{Active attempt exists}
    E -->|Yes| H[Return public questions]
    E -->|No| F[Validate technical profile and generate seven questions]
    F -->|Invalid or failed generation| G[Build domain fallback]
    F -->|Accepted response| S[Persist attempt and private snapshot]
    G --> S
    S --> H
    H --> I[Edit answers in React state]
    I --> J[Submit all nonblank answers]
    J --> K[Lock attempt and evaluate]
    K -->|Provider failure| I
    K -->|Success| L[Commit answers, result and profile recommendation]
    L --> M[Display results and history]
    L --> N[Start internship on request]
```

## 9. AI integration and scoring

AS:615–751 validates exact set size, normalized duplicate prompts, selected-domain concept/technology coverage, competency/category vocabulary, four distinct MCQ options with a matching key, and short-answer rubrics. It checks structure and text signals. It has no independent technical, semantic or answer-key verification. The prompt is inline, uses familiarity to vary question focus and difficulty, and instructs seven mixed-format questions. On provider or validation failure it substitutes domain-specific short-answer content; outer attempt generation can also substitute. Mock provider support is selected by `get_ai_service` and generation can label an accepted mock set as AI. `GeminiAIService._call` and `generate_json` already provide HTTP handling, transient retries, JSON parsing and cache policy. AS `_evaluate_attempt_answers` rejects MockAIService, then sends a post-answer evaluation request even when its short-answer set is empty. That request is rubric grading and supplies keys as context. It does not verify questions before publication. MCQ grades are 100/35, then `calculate_baseline_results` computes a mean of question scores and mapped competency means. `baseline_difficulty` uses 78/58 cutoffs. INT `assess_student` has a separate AI-or-heuristic competency path. REC has an Expert-capable fallback, while the regular AS submission assigns only Beginner through Advanced. [Evidence: AS:35–47,237–279,681–835,930–1198; `services/ai/ai_service.py:48–97,271–287,536–695`; INT `assess_student`; REC `_difficulty`.]

The specialist registry/orchestrator and context manager serve downstream review, adaptation, scenario, manager, competency and career workflows. AS calls the provider factory directly. Provider plumbing, output validation patterns and typed contracts can be reused for the two baseline operations. Baseline-specific slot, generator and verifier schemas are needed, with fresh verification input and independently returned per-slot verdicts.

## 10. Requirement-level gap analysis

| Requirement ID | Target requirement | Existing implementation | Status | Source evidence | Required action | Step |
|---|---|---|---|---|---|---|
| 4.1a | Register, log in, hash passwords securely, maintain authenticated session | Local accounts, bcrypt/legacy rehash, signed bearer | IMPLEMENTED | auth.py; auth_service `register_student`/`login`; security `get_current_user`; AuthContext | Retain and test | 1.6 |
| 4.1b | Create/edit persistent personal and academic profile | Lazy creation and owner-scoped academic update | IMPLEMENTED | students.py `my_profile`, `update_my_profile`; INT `get_or_create_profile` | Retain and extend selection contract | 1.6 |
| 4.1c | Select domain, role, stack and skills | Independent role/domain inputs; complete domain technology ratings; separate skills API | PARTIAL | UI:280–355,610–746; students.py; CAT | Drive selection from compatible IDs | 1.2–1.6, 1.11 |
| 4.1d | Persistent 0–5 contextual self-rating | Both write paths enforce 1–5; familiarity shapes question focus and difficulty | REFACTOR | students.py:33–60; TP validation; AS:681–725 | Accept zero and keep contextual evidence separate | 1.3–1.6 |
| 4.1e | Owned profile, attempts and history | Subject-based route scope, completed projections, attempt owner checks | IMPLEMENTED | students.py; AS:1070–1083,1284–1334 | Retain, add explicit active/draft access checks | 1.6, 1.9 |
| 4.2a | Exactly Web Development (Frontend, Backend, Full Stack), Data Analytics (Data Analyst), and Mobile Application Development (Mobile Application Developer) | Five older domains and eight UI roles independently defined | REFACTOR | CAT `TECHNICAL_DOMAINS`; UI `ROLES`; REC `ROLE_STACKS` | Publish canonical compatibility mapping | 1.2 |
| 4.2b | Retain historical identifiers | Prior ratings survive switches and history uses captured IDs | PARTIAL | TP `save_technical_domain_ratings`/`get_student_technical_profile`; AS `_assessment_result_projection` | Preserve legacy rows, labels and IDs across upgrade | 1.2, 1.5 |
| 4.3a | Enforce exact role stacks deterministically | Domain membership only; recommendation can use declared skills instead | REFACTOR | TP validation; REC `build_simulation_recommendation` | Validate role–stack mapping and reject incompatible choices | 1.4 |
| 4.3b | Validate added relevance, compatibility, duplication and aliases using AI where needed | Normalized exact duplicate check; unknown names inserted | PARTIAL | students.py `SkillUpdate`; AS `replace_student_skills` | Canonicalize and validate before write | 1.4 |
| 4.3c | Avoid silent substitutions | Technical-profile invalid selection rejected; recommendation falls back to backend stack or declared skills | PARTIAL | TP `validate_technical_domain_ratings`; REC `ROLE_STACKS`, builder | Return explicit incompatibility and require choice | 1.4, 1.6 |
| 4.4a | 71 role skills with stable IDs, descriptions, importance and weights 3/2/1 | 12 seeds, generic UUID skills and optional descriptions | REFACTOR | AS `SKILL_CATALOG`; `models/assessment.py` `Skill` | Add role-specific versioned entries and constraints | 1.3, 1.5 |
| 4.4b | Mandatory Critical/Intermediate and validated Optional/additional scope | No applicable-skill selection or tiers | MISSING | AS `generate_dynamic_baseline_questions`; TP payload | Build applicable set and tier-aware eligibility | 1.3, 1.4, 1.7 |
| 4.4c | Low Critical warning without blocking | No Critical tier or warning | MISSING | UI:678–752; TP validation | Add nonblocking warning after threshold is agreed | 1.3, 1.11 |
| 4.5a | 24 four-option one-key MCQs and stable question IDs | Seven mixed format; UUIDs, four options and one structurally valid key on MCQs | REFACTOR | AS `BASELINE_QUESTION_COUNT`, `_validate_generated_baseline_questions`; AssessmentQuestion | Allocate and validate all 24 MCQs | 1.7, 1.8 |
| 4.5b | One primary skill, complexity, importance, weight and explanation per question | Competency label and task-like difficulty; no weight/skill/explanation on question | REFACTOR | `models/assessment.py` AssessmentQuestion; AS `_build_assessment_snapshot` | Add slot metadata and capture validated explanations | 1.5, 1.7, 1.8 |
| 4.5c | Preallocate 12/8/4 with exact standard and alternate importance matrices | One generation prompt; topic/technology coverage checked afterward | MISSING | AS:615–751 | Allocate deterministic slots and auditable coverage | 1.7 |
| 4.5d | Immutable assessment and context snapshots | Private question snapshot and partial profile context | PARTIAL | AS `_build_assessment_snapshot`, `_assessment_result_projection` | Version and extend capture | 1.5, 1.8 |
| 4.6a | Generate, then independently verify technical correctness, relevance, complexity, key, ambiguity, uniqueness, options and explanation | Single generation call with local structural checks; post-submit grading is separate | MISSING | AS:615–751,978–1069 | Add independent verdict and publication gate | 1.8 |
| 4.6b | Regenerate failed slots, recover from AI failure, no live-use fabrication | Provider transient retry, batch fallback, retryable grading errors | REFACTOR | AS:681–835,978–1069; ai_service `_call` | Bound regeneration and expose retryable unavailable state | 1.8 |
| 4.7a | Explicit start, 30 minutes, authoritative expiry even if closed, no pause | Explicit start and persisted start timestamp; no enforced duration or pause action | PARTIAL | UI `beginAssessment`; AS `start_attempt`, `submit_attempt`; AssessmentAttempt | Activate verified instance atomically and add durable deadline/finalizer | 1.9 |
| 4.7b | Navigate, edit, autosave, recover and submit early/automatically | All questions editable in one form; local state lost on reload; explicit complete-only submit | PARTIAL | UI:362–430,774–813; assessments.py:47–85 | Add owned resume and draft endpoints, deadline-based submission | 1.9, 1.11 |
| 4.7c | One final attempt, no AI assistance while active, answers hidden | Row lock and completed status protect finalization; public question key/rubric redaction; no assessment assistant in UI | PARTIAL | AS:837–929,1070–1083; UI:754–814; chat/simulation routes separate | Retain redaction; enforce lifecycle across drafts and resume; define assistance scope | 1.9 |
| 4.7d | Verified system-failure recovery | Retryable grading failure leaves attempt active; unsaved responses not durable | PARTIAL | AS:1035–1060; UI `submitAssessment` | Preserve acknowledged drafts and record auditable recovery | 1.9 |
| 4.8a | Backend full weight for correct, zero incorrect/unanswered, deterministic | 100/35 MCQs, required answers, Gemini short-answer scores, equal mean | REFACTOR | AS:41–42,237–277,978–1140 | Use verified snapshot and no provider in scoring | 1.10 |
| 4.8b | Raw /24, weighted points and max/percentage, counts by complexity, skill observations, time and full context | Overall float, mapped competency means, timestamps and partial snapshot | PARTIAL | AS:1130–1198; AssessmentAttempt | Persist versioned score and evidence fields | 1.5, 1.10 |
| 4.9a | Advanced first (10/12, 6/8, 3/4, ≥80%); Intermediate (7/12, 4/8, 1/4); else Beginner; no Expert | One-dimensional 78/58; normal baseline has no Expert; recommendation and other paths can differ | REFACTOR | AS `baseline_difficulty`; REC `_difficulty`; INT `assess_student` | Single verified classification policy and separate adaptive level | 1.10 |
| 4.9b | Contextual ratings only and no fabricated practical competencies | Ratings affect generated mix; AS copies baseline to current; profile defaults and alternate assessment fill competency maps | REFACTOR | INT `get_or_create_profile`, `assess_student`; AS:681–725,1141–1149 | Decouple ratings and separate theoretical observations from practical evidence | 1.6–1.10 |
| 4.10a | Results include raw, weighted, complexity, classification, correct/incorrect, explanation and skill observations | Legacy score, difficulty, competencies and feedback; incorrect MCQ key in feedback; no exact score breakdown | PARTIAL | UI:832–860; HIST:197–245; AS `_safe_result_evaluation` | Add finalized-only correct key, explanation and metrics | 1.10, 1.11 |
| 4.10b | History retains profile, role, stack and skill context | Completed owner-scoped pagination, preserved domain and ratings with legacy nulls | PARTIAL | AS:1224–1334; HIST | Add frozen full context and maintain legacy projection | 1.5, 1.11 |
| Deployment | Verify actual DB revision, Gemini settings and deployed behavior | Source only | UNVERIFIED | Alembic graph and local configuration declarations | Verify on isolated infrastructure in acceptance | 1.12 |
| Later practical Expert progression | Practical performance may reach Expert | Later adaptation uses existing difficulty vocabulary | OUT OF SCOPE | `models/enums.py` DifficultyLevel; technical adaptation service | Preserve current integration | 1.10 compatibility tests |

## 11. Conflicts and fixed-allocation constraints

- Standard slots (Critical / Intermediate / Optional) are Foundational 8/3/1, Application 5/2/1, Analytical 3/1/0. Totals are 16/6/2. Without applicable Optional skills use 9/3, 5/3 and 3/1, totaling 17/7. Both use 12/8/4 complexity counts. With 3/2/1 weights, the denominators are 62 and 65.
- Since a question maps to one primary skill, even perfect distribution covers at most 16 Critical and 6 Intermediate skills in the standard matrix or 17 and 7 in the alternate matrix. Repeated skills can reduce coverage. The 71-entry cross-role total cannot resolve whether any one role exceeds its per-tier budget. Step 1.3 must enumerate counts and Step 1.7 must report uncovered skills deterministically. A role with only two technologies also conflicts with the existing four-technology generation gate.
- With one applicable Optional skill, both standard Optional slots may need to measure that skill using different questions. An empty mandatory tier or more applicable skills than its capacity needs an explicit policy while preserving the fixed allocation. No individual skill definitions or alternative matrices are introduced here.
- Existing score meaning, familiarity-driven question difficulty, active attempt semantics and legacy direct assessment writes conflict with the new policy. Retain old results as versioned historical evidence and ensure new assessments read their own frozen context.

## 12. Cross-module dependencies and impact

| Consumer and source | Coupling and transition |
|---|---|
| Internship handoff · `generate.py` `_resolve_generation_inputs` and `_generation_response`, `schemas/generation.py` | Consumes role labels, technology strings, `recommended_parameters`, difficulty enum and baseline maps. Keep display labels and value enums at the boundary while storing canonical IDs. Decide direct manual generation policy separately. |
| Project/blueprint, company/team/task paths · `generate.py:181–314`, `services/generators/{project_generator,project_catalog,team_generator,dynamic_task_generator}.py`, `services/simulation/task_path_builder.py` | Stack and role feed generator inputs; recommend preserving descriptive strings and focus field shape. Audit stack cardinality and template fallback for each new role. |
| Workplace simulation · `generate.py` `_link_workplace_scenario`, `services/workplace_scenarios.py`, `agents/context_manager.py` | Scenario setup consumes role, difficulty and technology-derived required skills. Keep industry/company domain separate from technical catalogue identity. Preserve context contracts without populating invented evidence. |
| Technical evaluation/adaptation · `services/ai/review_service.py`, `services/technical_adaptation_service.py:73–175`, `agents/specialists/{technical_review_agent,adaptation_agent,competency_agent}.py` | Review and adaptation depend on task stack, competency maps and difficulty. Adaptation updates mutable recommended difficulty. Carry immutable initial difficulty separately; handle empty practical evidence explicitly and retain Expert in practical progression. |
| Analytics/reporting/admin · INT `skill_gap_fields`, `update_competencies`, `calculate_readiness`, `get_analytics`; `services/admin_service.py` `list_students`, `student_detail`, `analytics`; `frontend/src/pages/Admin.jsx` | Existing averages, filters and widgets consume overall score and current/profile difficulty. Preserve compatibility fields with clear scoring-policy provenance and avoid combining legacy means and weighted results as equivalent. |
| Frontend state and legacy API · UI, HIST, SimulationContext, intelligence.py `update_profile` and `run_assessment` | Selection changes can coexist with assessment completion flags and in-flight attempts. Bind new handoff to a finalized frozen context, prevent stale state, and explicitly gate/version legacy writers. |
| Historical data and references · ORM, CAT, AS projections | Keep original IDs, FKs, snapshots and missing legacy values. Add versioned catalogue records or retain read-only labels. Use additive migration and dual-read projections through rollout. |

Direct old technical IDs occur in CAT and AS coverage/anchor/action/fallback maps, with fixtures in `tests/{conftest,test_module1_student_assessment,test_personalized_baseline,test_e2e_dynamic_workflow,test_assessment_snapshot_integration}.py`, `backend/tests/test_{technical_domain_catalog,technical_profile_routes,technical_profile_service,assessment_snapshots,assessment_history_projection}.py`, `frontend/src/lib/assessmentHistory.test.js` and live scratch verification scripts. Role vocabulary also appears in `schemas/{generation,review}.py`, `services/{ai/ai_manager,ai/review_service,generators/team_generator}.py` and project JSON fixtures under `backend/app/data/projects/`. Those occurrences can describe company/team/review roles; update only where they serve the student role contract.

## 13. Security and reliability findings

Severity reflects impact if the source path is reachable in the relevant deployment. No exploit reproduction or live validation was performed.

| Severity | Finding and evidence | Required handling |
|---|---|---|
| Critical, conditional | Development token minting is mounted and accepts caller-supplied student identity when the environment is development. Its JWT lacks expiry. Persisted-role checks protect privileged endpoints, while ordinary student endpoints trust the JWT subject. `main.py:89`, `dev_auth.py` `mint_dev_token`, `core/security.py` `get_current_user`/`require_role`. Production reachability unverified. | Restrict dev signing to isolated environments; assert disabled in deployment acceptance. |
| High | Legacy intelligence assessment can set completion/difficulty without a finalized baseline attempt, and direct generation accepts requested input without an assessed profile. `intelligence.py:81–90`, INT `assess_student`, `generate.py:316–336`. | Define the approved entry points and enforce verified completion for the Phase 1 handoff. |
| High | No deadline enforcement, saved drafts or expiry processing. Source has no timer to manipulate; the deadline is simply unenforced. AS start/submit, AssessmentAttempt, UI:362–430. | Authoritative deadline, transactional drafts and restart-safe expiry. |
| High | Generation can publish mock or fallback content with no independent verification. AS:708–835; ai_service `get_ai_service`. | Fail recoverably and publish only fully verified questions. |
| Medium | Simultaneous starts can race the active lookup; no uniqueness constraint. Submission uses row locking and checks completed state, but no database unique attempt/question constraint. AS:753–774,1070–1130; AssessmentAttempt/Answer. | Enforce singleton active attempt and unique answer identity. Test concurrent starts, saves, expiry and submits. |
| Medium | Provider-dependent grading occurs while the attempt row is locked and can keep finalization pending; draft state is client-only. AS:978–1110; UI `submitAssessment`. | Keep provider work outside finalization; maintain durable attempt outcome and drafts. |
| Medium | Free-form role enters generation prompt; free-form answers enter grading prompt. Additional skill text currently persists through the separate skill API, with downstream text exposure possible. No independent dedicated validator exists. AS `replace_student_skills`, generation/evaluation functions; REC. | Bound and delimit untrusted text, validate strict outputs and protect frozen selections against AI-suggested changes. |
| Medium | Provider diagnostics include redacted debug output; generation logs exceptions and grading logs exception stacks. Effective logging and redaction of real provider data remain unverified. AS generation/evaluation exception branches; ai_service:75–97. | Verify logs omit secrets, prompts with identifying data, answers and keys; use stable error categories. |
| Low | Client bearer persistence increases exposure if injected script executes. `AuthContext.jsx:9–27`; `api/client.js`. | Retain current flow with appropriate deployed controls or plan a separately validated session migration. |
| Low / existing safeguards | Password hashing with legacy upgrade, JWT signature/expiry for normal login, owner-derived queries, public question allowlists, server-computed scores, duplicate submit check, savepoints for profile and snapshot writes. `core/passwords.py`, `auth_service.py`, AS:753–929,1070–1198, TP. | Preserve protections and add negative tests. Verify end-to-end response redaction under new schemas. |


## 14. Existing test inventory and gaps

The following is a static inventory. Root pytest integration files share `tests/conftest.py`, which creates schema and manages data in a dedicated PostgreSQL test database, with protective URL/connection checks in `core/test_db_config.py`. Those fixtures write data. Backend unit tests use pytest, fake sessions or monkeypatch where indicated. None were run. The live Playwright flow registers and submits against configured servers, and the optional Gemini smoke test can make a real provider request.

| File | Framework and dependencies | Expected behavior and Phase 1 disposition |
|---|---|---|
| `backend/tests/test_password_migration.py` | pytest, fake users/sessions, no live DB or AI | Bcrypt and legacy PBKDF2, long passwords, failed login and transparent rehash. Retain. |
| `backend/tests/test_technical_domain_catalog.py` | pytest, catalogue and route inspection, no live DB/AI | Five old domains and stable technologies, additive route. Replace active scope assertions and keep legacy fixtures. |
| `backend/tests/test_technical_profile_service.py` | pytest, patched persistence/fake sessions and PostgreSQL SQL construction, no live AI | Exact old technology sets, duplicate rejection, 1–5, prior domain retention and rollback. Add role-scoped stack and zero-value cases. |
| `backend/tests/test_technical_profile_routes.py` | pytest/FastAPI TestClient with service and DB overrides | Authentication, identity derived from token, active/unavailable profiles, validation errors and transaction failures. Extend to role/stack/skill selections. |
| `backend/tests/test_student_skill_validation.py` | pytest, Pydantic and mocked persistence | Strict 1–5 and case-insensitive duplicates. Extend for 0, stable ID, aliases, relevance and provider failure. |
| `backend/tests/test_domain_aware_baseline.py` | pytest, fake service/provider and session | Old domain fallback, textual validation, malformed response, savepoint failures and familiarity behavior. Replace fallback-success rules with controlled recovery and verification gate. |
| `backend/tests/test_assessment_snapshots.py` | pytest, built question objects and monkeypatch | Snapshot content/order, public filtering and legacy handling. Retain original fixtures and add new version coverage. |
| `backend/tests/test_assessment_history_projection.py` | pytest, in-memory attempt objects | Allowlisted history, missing fields and legacy isolation. Add role/skill/stack context and rating 0. |
| `backend/tests/test_baseline_scoring_unit.py` | pytest, pure functions | Legacy mean, mapped competencies and 78/58 cutoffs. Keep only for maintained legacy policy; add deterministic weighted math. |
| `backend/tests/test_agent_orchestration.py` | pytest, fake agents/provider | Registry, typed contracts, errors and timeout handling. Reuse patterns for signature and failure tests. |
| `backend/tests/test_agent_context_manager.py` | pytest, constructed/fake evidence context | Downstream owner/context behavior. Extend for empty practical maps and frozen theoretical evidence. |
| `backend/tests/test_postgres_integration_infra.py` | pytest, fake connections and environment fixtures | Reject unsafe database targets, verify test isolation. Retain. |
| `tests/test_module1_student_assessment.py` | pytest/TestClient, PostgreSQL, baseline evaluator fixture | Auth, profile and skills, completion and generation recommendation. Rework happy path for 24 validated slots and preserve ownership. |
| `tests/test_personalized_baseline.py` | pytest, PostgreSQL, provider fakes | Domain coverage, fallback, familiarity focus and retry/resume. Replace prompt/fallback expectations and prove resume retains draft/deadline. |
| `tests/test_assessment_snapshot_integration.py` | pytest, PostgreSQL, evaluator/monkeypatch and alternate user headers | Immutable questions, atomic rollback, legacy submission, ownership and redaction. Extend to full context and expiry. |
| `tests/test_baseline_ai_evaluation.py` | pytest, PostgreSQL, fake provider/evaluator | Provider errors and malformed evaluation keep attempt open, duplicate success rejected. Transfer AI failure checks to prestart verification; retain duplicate finalization. |
| `tests/test_baseline_score_consistency.py` | pytest, pure cases plus PostgreSQL and evaluator | Equal mean and persistence agreement, reject blanks, isolated attempts. Replace blanks assertion with zero points, add exact denominators and all threshold edges. |
| `tests/test_gemini_overload_retry.py` | pytest-asyncio, mocked HTTP and sleep, no DB or live AI | Transient retry vs terminal error. Retain and extend for generation and verification error propagation. |
| `tests/test_gemini_optional.py`, `backend/test_gemini.py`, `backend/test_mock2.py` | Optional pytest-asyncio Gemini smoke or manual provider scripts | Check response/transport basics, not baseline policy. Keep real Gemini opt-in and use explicit fakes in baseline acceptance. |
| `tests/test_module2_profile_simulation.py` | pytest/TestClient and PostgreSQL, seeded assessed profile | Recommendation overrides client inputs, path and ownership/WebSocket behavior. Add new handoff contract and legacy compatibility. |
| `tests/test_generate_ai_fallback.py` | pytest/TestClient, PostgreSQL, failed/slow AI doubles | Internship fallback and request idempotency. Preserve coverage separately from strict baseline readiness. |
| `tests/test_dynamic_adaptive_journey.py`, `tests/test_e2e_dynamic_workflow.py` | pytest, PostgreSQL and journey fixtures/provider controls | Baseline and downstream generation/adaptation flow. Update obsolete counts, domains and result assumptions, preserve downstream integration. |
| `tests/test_dynamic_integration_verification.py` | pytest structural checks under root harness | Endpoint/service existence. Supplement with behavioral assertions. |
| `tests/test_profile_scenario_and_manager_review.py`, `tests/test_technical_submission_adaptation.py` | pytest, Postgres test fixtures and mocked or seeded assessment/review dependencies | Scenario linkage, review and practical adaptation. Add no-practical-evidence regression at baseline handoff. |
| `frontend/src/lib/technicalProfile.test.js` | Node test runner, fake API client | Catalogue loading, old rating ranges, stale domain and retries. Update role/stack/skill flows and zero. |
| `frontend/src/lib/assessmentHistory.test.js` | Node test runner, fixture payloads | History, pagination, detail ID validation and legacy missing data. Extend for new metrics and selection snapshots. |
| `frontend/tests/e2e/module1-registration.spec.js` | Playwright with running frontend/API and configured database/provider behind API | Register/login, baseline submission and history. Run on isolated services with deterministic provider doubles. Add refresh, expiry and redaction. |

Missing acceptance coverage includes all five roles, authoritative compatibility and alias/relevance decisions, both exact allocation matrices, independent semantic verification with controlled regeneration, weighted score boundaries and complexity thresholds, expiry with closed browser, draft persistence/replay, concurrent start/save/submit/expiry, cross-owner denial, provider recovery and legacy/new historical preservation during schema upgrade.

## 15. Implementation plan for Steps 1.2–1.12

All new filenames in this section are proposals. Keep the agreed ordering. Steps 1.2–1.4 can define validated in-code contracts before storage changes in 1.5. Steps 1.7–1.10 need shared attempt-state and result contracts designed together, even though implementation remains sequential.

### Step 1.2 — Domain and role catalogue

- **Objective and existing files.** Extend CAT with canonical domain/role entries. Retain stable ID lookup in CAT and catalogue routing in `students.py`. Review REC role defaults and UI role constants.
- **New files, database, API and frontend.** No new file required. Defer persistence to 1.5. Extend catalogue response with role IDs and display labels; wire dependent selects in 1.11. Keep retired catalogue IDs resolvable for historical display.
- **Dependencies and risks.** Agree canonical IDs and avoid conflating business industry domain with technical domain. Retired role labels can affect consumers described in §12.
- **Acceptance and tests.** Exactly three active domains and five valid role mappings. Test stable IDs, role membership, legacy readability and rejection of retired IDs for new selections.

### Step 1.3 — Technical skill catalogue

- **Objective and existing files.** Model approved role-specific skills with descriptions, stable IDs, tier and weight. Reuse CAT catalogue conventions and AS catalogue read path. Retain existing historical skill records.
- **New files, database, API and frontend.** Optional proposed `backend/app/services/technical_skill_catalog.py` for the approved list if needed. Defer constraints to 1.5. Design role-filtered skill response with tier/weight/description; frontend renders mandatory and applicable optional skills and warning in 1.11.
- **Dependencies and risks.** Requires approved 71-item list, tier counts and low Critical warning cutoff. Shared names need role-qualified identity. Quantify allocation pressure before release.
- **Acceptance and tests.** Exactly 71 approved entries, stable role-scoped IDs and correct weights. Test tier invariants, repeated display names and warning behavior without blocking.

### Step 1.4 — Technology stack and compatibility

- **Objective and existing files.** Extend CAT, TP validators, `students.py` and REC. Preserve rejection and transaction patterns. Authoritatively validate Frontend HTML/CSS/JavaScript/React, Backend Python/FastAPI/PostgreSQL, Full Stack React/FastAPI/PostgreSQL, Data Analyst Python/SQL/Pandas/NumPy/Matplotlib and Mobile JavaScript/React Native.
- **New files, database, API and frontend.** No new module required initially. Persistence fields in 1.5. Add compatible-stack metadata and a scoped additional-skill validation operation using deterministic aliases first and AI for unresolved semantic relevance. Show validation decisions before persisting.
- **Dependencies and risks.** Requires canonical IDs and skills. AI output must be schema-validated and unable to change an approved stack or create global catalogue rows.
- **Acceptance and tests.** All five canonical stacks round-trip, incompatible/duplicate/alias inputs return explicit decisions, and outages preserve selection. Test all roles and AI ambiguity/failure.

### Step 1.5 — Database models and migrations

- **Objective and existing files.** Extend `models/{assessment,intelligence,technical_domain_rating}.py` and preserve existing UUIDs, student ownership, FK semantics and nullable legacy snapshots.
- **New files, database, API and frontend.** Propose `backend/alembic/versions/phase1_baseline_v2.py`. Add selection identity/version, role-scoped skills and 0–5 checks, question metadata, attempt policy/deadline/status, unique active attempt and answer identity, and versioned result/snapshot fields. Keep additive reads for deployed clients and legacy UI.
- **Dependencies and risks.** Design the state/score schema with 1.7–1.10. Inventory duplicates before enforcing uniqueness and resolve explicitly. Legacy/dev identities can complicate user FKs; verify existing data before adding them.
- **Acceptance and tests.** Upgrade populated disposable PostgreSQL database with legacy, NULL-snapshot and newer records unchanged. Verify constraints, rollback strategy and migration graph independently from ORM create-all tests.

### Step 1.6 — Authentication and student profile

- **Objective and existing files.** Retain `auth.py`, auth service, password helpers and bearer dependency. Extend `students.py`, TP and INT profile creation. Review `intelligence.py` for competing writes to the same profile.
- **New files, database, API and frontend.** No new file required. Use 1.5 fields for canonical, owner-scoped selections and relevant academic data. Provide a versioned profile view. Align auth/profile UI calls in 1.11.
- **Dependencies and risks.** Depends on 1.2–1.5. Legacy clients or a profile edit during an attempt could invalidate context. Preserve historical selections; define when changes require a fresh baseline and gate alternate writers.
- **Acceptance and tests.** Current auth and rehash behavior retained, valid selection saved atomically, 0 persists, profile defaults contain no fabricated evidence and cross-user requests fail.

### Step 1.7 — Baseline question allocation

- **Objective and existing files.** Reuse applicable catalogue and technical-profile reads in AS. Compute all slots before AI.
- **New files, database, API and frontend.** Proposed `backend/app/services/baseline_allocation.py` if allocator warrants isolation. Store versioned slot plan with the attempt snapshot. Internal allocation contract requires no public endpoint; frontend can surface agreed uncovered-skill warnings.
- **Dependencies and risks.** Requires approved per-role tier counts and additional-skill tier policy. Resolve empty tiers and oversubscription without changing fixed matrices.
- **Acceptance and tests.** Both matrices exact, 24 unique slots each with one skill, deterministic coverage and explicit uncovered IDs. Parameterize roles, single Optional and overflow cases.

### Step 1.8 — AI question generation and verification

- **Objective and existing files.** Extend AS generation and reuse `services/ai/ai_service.py` transport, transient classification and JSON handling. Implement strict generator and independent verifier contracts.
- **New files, database, API and frontend.** Proposed `backend/app/schemas/baseline.py` for slot, MCQ and verdict schemas. Record provenance/outcome and frozen verified questions. Expose recoverable generation status, with UI retry and no questions before readiness.
- **Dependencies and risks.** Requires 1.7 slots and 1.5 storage. Bound regeneration, validate whole-batch duplicates, use fresh independent verification, reject malformed results and keep expensive AI work outside long row locks.
- **Acceptance and tests.** Happy path has two distinct provider operations. Only individually verified slots publish after complete validation. Test incorrect keys, ambiguity, duplicate/weak options, incorrect explanations, timeouts, partial regeneration and refusal to publish mocks in normal use.

### Step 1.9 — Baseline assessment lifecycle

- **Objective and existing files.** Extend `assessments.py`, AS, model states and `services/scheduler_jobs.py` as appropriate. Reuse owner checks and row-lock finalization.
- **New files, database, API and frontend.** No separate service required initially. Store server deadline, draft answers and lifecycle/failure markers. Extend start/submit and add owned active/resume and save endpoints. Activate verified assessment explicitly with 30 minutes. UI uses deadline synchronized from server, retries drafts and exposes no pause or assistance.
- **Dependencies and risks.** Integrates readiness from 1.8, schema from 1.5, scoring from 1.10. An expiry job must catch up after downtime, finalize once and process only saved answers accepted before the deadline.
- **Acceptance and tests.** Resume restores attempt/deadline/answers, early submit and expiry share finalizer, close/refresh does not extend time, concurrent operations converge and recovery is auditable. Use a fake clock and transactional concurrency tests.

### Step 1.10 — Scoring and initial difficulty

- **Objective and existing files.** Replace new-policy scoring and classification in AS, keep REC handoff stable and reconcile INT alternate writer. Retain legacy score projections.
- **New files, database, API and frontend.** No new file inherently required. Persist raw, weighted numerator/denominator/percentage, complexity counts, skill observations and immutable classification in 1.5 fields. Expose finalized result with keys and explanations. Prepare explicit display labels for 1.11.
- **Dependencies and risks.** Use frozen verified slots and durable finalizer. Compare exact points to threshold before display rounding. Keep theoretical evidence out of practical competency initialization and mutable adaptation difficulty.
- **Acceptance and tests.** No provider call on grading. Full weight for correct and zero otherwise. Test raw/weighted extremes, equality at all complexity gates and 80%, tier denominator changes, Expert exclusion and downstream enum compatibility.

### Step 1.11 — Frontend integration

- **Objective and existing files.** Extend UI, HIST and `lib/{technicalProfile,assessmentHistory}.js`. Retain authenticated Axios, route guards and SimulationContext handoff.
- **New files, database, API and frontend.** Optional proposed `frontend/src/components/BaselineAssessment.jsx` if splitting the UI improves readability. No independent schema change. Consume role/stack/skill, readiness/resume/save/finalize and history contracts. Render editable MCQ navigation, countdown, draft acknowledgement, warning and finalized results.
- **Dependencies and risks.** Requires 1.2–1.10 stable contracts. Navigation, network retries and stale requests can overwrite newer state. Keep inactive/historical selections distinguishable.
- **Acceptance and tests.** Each role completes onboarding, refresh restores saved answers, countdown reflects backend state, answers stay hidden until finalization and history displays captured context. Test empty, error, legacy and concurrent browser states.

### Step 1.12 — Testing and phase acceptance

- **Objective and existing files.** Extend existing tests in §14 and Playwright journey. Retain safe PostgreSQL guard and mock provider patterns.
- **New files, database, API and frontend.** Proposed dedicated allocator/verification and lifecycle tests if no existing test module fits. Validate migrations on disposable PostgreSQL with realistic legacy fixtures. Exercise public contracts and downstream handoff.
- **Dependencies and risks.** Requires all prior steps, isolated database/API and provider doubles, with approved optional live-provider check. Prevent normal acceptance from relying on live AI or mutating shared data.
- **Acceptance and tests.** Pass role/stack/skill, allocation, verification, scoring, timer, ownership, idempotency, failure and history scenarios. Include full upgrade and closed-browser expiry, exact boundary cases, two-call success and no-fabrication failure.

## 16. Unresolved questions and blockers

- Step 1.3 needs the approved 71 skills, their role and tier distribution, the warning cutoff and the rule for assigning verified additional skills to allocation tiers.
- Define handling for missing mandatory tier candidates and for repeated skills required by the fixed matrix. Quantify role-level coverage only once the approved catalogue is available.
- Agree canonical IDs and a read-only legacy mapping. Avoid an automatic mapping from a broad legacy domain into a narrower role.
- Define whether profile changes require a new assessment, whether students may request another assessment instance, how verified outages are established, and how active-attempt assistance restrictions apply to existing simulation/chat APIs.
- Resolve policy for legacy assessment/profile writers and direct internship generation before the new handoff uses them. Decide how existing active attempts survive deployment.
- Runtime security settings, migration state, existing row counts, Gemini semantic reliability and concurrency behavior remain unverified. These are acceptance dependencies and do not block catalogue planning.

## 17. Step 1.1 completion checklist

- [x] Verified repository root, branch, commit and initial status.
- [x] Inspected relevant frontend/backend files, ORM models and migration ancestry.
- [x] Traced student-facing and alternate APIs, AI operations, scoring, persistence and handoff.
- [x] Mapped all Phase 1 requirement groups to static evidence or an explicit gap.
- [x] Documented dependencies, security and reliability findings, and tests.
- [x] Prepared implementation steps 1.2–1.12 with acceptance criteria.
- [x] Created the requested Markdown report with three existing-state diagrams.
- [x] Step 1.1 ends with this report. Step 1.2 requires explicit approval.


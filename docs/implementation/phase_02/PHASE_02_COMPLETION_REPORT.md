# Phase 2 · Internship Generation and Workflow

## Acceptance verdict

**Controlled workflow verified. Full Phase 2 acceptance remains open.** All five canonical roles reached a verified blueprint and the first available practical task in PostgreSQL with controlled provider responses. The Frontend Developer scenario also progressed through Sprint 1, carried a deferred improvement, pinned an accepted artifact version, and unlocked Sprint 2 only after a trusted review fixture.

Live Gemini requests still return HTTP 401. Controlled replacement, Beginner and Advanced scope, and an end-to-end browser journey passed. Live quality and broader concurrency scenarios remain open. Phase 3 submission and evaluation, later workplace actions, sprint review production, final report production, and complete pause/discontinuation are deliberately outside this implementation.

## Repository and Phase 1

- Root `C:\Sakthi Mageswari V\Major_Project\AI_Internship_Simulation_Final`, branch `multi-agent-system`, HEAD `05f29dc63aec6d8bb8c5f169cc1ccaabb7c2cd59`.
- Initial status was already dirty with Phase 1 changes. Final tracked and untracked working-tree changes include that work, the Gemini bugfix and the Phase 2 implementation. No commit, push or deployed database migration was made.
- The checked-in legacy `Simulation` owns company/project, eagerly creates practical tasks and stores a personalized path through them. Phase 2 uses the same account, transactional infrastructure and provider and a separate workspace family so abstract slots never participate in legacy task, submission or sprint mutation routes. The unused legacy `Internship` ORM definition is not registered by the application or migrated.
- `GET /api/baseline-v2/handoff` and the Phase 2 service share the finalized baseline reader. Authentication, profile ownership, compatible catalogue and assessment versions, exact snapshot and stack, baseline result and valid initial difficulty are checked. The Phase 1 response shape is retained.
- Live provider rejection and Phase 1 recovery are documented in [Gemini authentication bugfix](../phase_01/BUGFIX_01_GEMINI_AUTHENTICATION.md).

## Step status

- **2.1–2.4** inspected the existing architecture, bound baseline eligibility and verified five fixed frameworks, four seven-day sprints per role, twenty slots per role, all 100 stable IDs and all fourteen stack templates.
- **2.5–2.6** implemented structured generation, deterministic validation, separate verification, correction limits, retry, and an optional alternative. Controlled tests passed, and private candidate metadata records per-cycle status and rejected criterion IDs. Live quality remains open.
- **2.7** implemented explicit, idempotent confirmation with transactional creation and frozen inputs. Controlled concurrency and terminal-then-new selection passed.
- **2.8** implemented accepted artifact registry, immutable versions, latest accepted pointer, internship scope and dependency pinning. Trusted test fixtures exercised the authority boundary.
- **2.9–2.10** implemented first-task assignment and later on-demand generation for authoritative eligible slots, with separate verification and recoverable leases. An internal authorized replacement path verified a new version while preserving the original specification and provenance.
- **2.11** established internal task evaluation, deferred improvement, adaptation input and finalized sprint review contracts. Trusted examples exercised the first sprint gate.
- **2.12** integrated the React flow and ran Phase 1 and Phase 2 Edge tests. One Edge test used the real API and PostgreSQL from registration through first-task start. A separate Edge test intercepted the Phase 2 API to exercise alternative selection and provider recovery.

## Framework and compatibility

`framework_version=1.0.0` binds fixed objectives, outcomes, IDs, role skills, competencies, artifact categories, formats and backward dependencies. Each sprint lasts seven planned days. The plan establishes opportunities and makes no practical score claim.

- Frontend Developer passed React frontend, Angular frontend and Vue frontend coverage.
- Backend Developer passed Python backend, Java backend and JavaScript backend coverage.
- Full Stack Developer passed React and Python, MERN and Angular and Java coverage.
- Data Analyst passed Python analytics and R analytics coverage.
- Mobile Application Developer passed React Native, Flutter and Native Android coverage.
- Stack skill mappings depend on the confirmed technology purposes. Known role and stack skills must have a fixed opportunity. Proposed additional skills must fit an existing objective and pass independent semantic review.
- TC01 Code Quality, TC02 Problem Solving, TC03 Testing and Validation, TC04 Debugging, TC05 Security and Data Protection, TC06 Performance and Efficiency, TC07 Error Handling and Robustness, and TC08 Technical Documentation remain stable across roles.
- The slot inventory at the end lists every fixed slot and its evidence category and competencies. The corresponding role skill IDs and purpose-based coverage are defined in `internship_framework_data.py` and `internship_framework.py`.

## Blueprint and confirmation

The generator receives the exact confirmed stack, fixed framework, supplied skill definitions and initial classification, with no account credentials, student identity or baseline question content. It proposes a local project scenario, scope, functional and nonfunctional requirements, stakeholders, four milestones and 20 abstract slot contexts. Deterministic validation enforces structure, stack and reference compatibility, complete coverage and permitted resource modes. An independent request checks twelve semantic criteria. Only an all-positive feasible result publishes. Provider output and verifier metadata stay private until the student-facing blueprint is approved, and the API returns only blueprint content from that approval.

The service makes one initial attempt and at most two corrective cycles. Status and retries use one persisted leased operation per candidate. A successful alternative occupies the reserved second candidate for the same selection round. Failed technical attempts can retry the same candidate. Finishing an internship permits a new round on compatible finalized baseline data.

Confirmation checks current Phase 1 bindings under the student lock, requires a verified candidate and rejects stale selection or another active internship. One transaction persists the chosen blueprint association, stack snapshot, baseline and framework binding, start timestamp, first active sprint and first eligible slot. The first task operation starts after that commit. Repeated confirmations return the same workspace. A database partial index enforces one new-format row in `active`, `paused` or `sprint_review`. The legacy service recognizes its existing `not_started` and `in_progress` records as conflicts. Existing duplicate legacy records are preserved for explicit resolution, and existing owned resume routes remain accessible.

## Database and continuity

- Migration chain after `phase1_persistence_001` runs through `phase2_blueprints_001`, `phase2_workspaces_001`, `phase2_artifacts_001`, `phase2_tasks_001`, `phase2_progression_001`, `phase2_blueprint_rounds_001`, and final head `phase2_task_corrections_001`.
- `internship_blueprints` binds student, revision, stack, snapshot, baseline and versions. Composite foreign keys constrain owner and scope. The student-lock transaction checks the complete baseline binding and candidate round. Candidate status and lease checks prevent inconsistent publication fields.
- `internship_workspaces`, `internship_sprints`, `internship_slots` store the canonical workspace and ordered structure. Unique constraints cover candidate confirmation, workspace sprint number, workspace slot sequence, sprint slot number, and workspace slot identity.
- `internship_artifacts` and `internship_artifact_versions` store accepted artifact identity, exact originating slot/task, provenance IDs, hash where available, capabilities, requirements, version and acceptance time. Version numbers preserve lineage and the latest pointer references an existing immutable version. Submission and evaluation IDs remain future service references.
- `internship_task_operations` and `internship_task_specs` persist task leases, attempt history, one published version per slot/version and frozen dependency snapshots. The service publishes version 1 initially and independently verifies any internally authorized successor version. The correction event identifies the prior specification and preserves the affected evidence for future review.
- `internship_progression_events` stores internal evaluation and finalized review receipts with unique authority ID and kind. The current product has no student write route for those records.

Dependency resolution takes the latest accepted artifact version rooted in the required slot and artifact category inside the same workspace. Task input includes relevant blueprint requirements, current objective and outcome, assigned skills and compatible dependency evidence. A missing artifact blocks generation. A subsequent version does not rewrite an assigned task's pinned snapshot. The platform does not run submitted code.

## Task contracts and lifecycle

Generation reserves briefly in PostgreSQL, calls Gemini outside a transaction and rechecks the same workspace, active sprint, current slot and lease before publishing. Recoverable failures keep the slot and student progress. Status reads reconcile expired leases. Authentication rejection ends the operation before any content is published. Repeated read, prepare and retry operations preserve assigned content.

The task output requires workplace context, objective, requirements with unique IDs, outcomes, dependencies, deliverable, constraints, evidence criteria, coverage, duration and clarification boundaries. The separate verifier checks fifteen named criteria. The normal path calls the provider twice per generated blueprint and twice per task. For 20 tasks this budgets 42 generation/verification requests before retries and any alternative. Four calls for a blueprint and the first task were exercised with fixtures.

Initial classifications come from the baseline as BEGINNER, INTERMEDIATE or ADVANCED. EXPERT is reserved for authoritative later decisions. Later decisions require a maximum one-level change between consecutive tasks. Document ranges by level are 1–3, 2–5, 3–7 and 4–10 hours. ZIP ranges are 2–4, 3–8, 5–12 and 6–16 hours. The ranges are planning guidance.

```mermaid
stateDiagram-v2
    [*] --> Active
    Active --> SprintReview: Five fully approved slots
    SprintReview --> Active: Finalized review and another sprint
    Active --> Paused: Future lifecycle authority
    Paused --> Active: Future lifecycle authority
    Active --> Discontinued: Future lifecycle authority
    SprintReview --> Completed: Final report and all future gates
```

```mermaid
stateDiagram-v2
    [*] --> Locked
    Locked --> Active: Confirmation or prior finalized review
    Active --> Review: Five fully approved slots
    Review --> Completed: Finalized review
```

```mermaid
stateDiagram-v2
    [*] --> Locked
    Locked --> Eligible: Authorized progression
    Eligible --> Generating
    Generating --> GenerationFailed
    GenerationFailed --> Generating: Retry
    Generating --> Available: Verified publication
    Available --> Started: Explicit task start
    Started --> RevisionRequired: Mandatory criterion unmet
    Started --> ConditionalPass: Improvement pending
    Started --> Accepted: All criteria passed
    RevisionRequired --> Accepted: Authorized accepted revision
    ConditionalPass --> Accepted: Improvements cleared
```

An unmet mandatory criterion leaves the next slot locked. A conditional pass preserves the deferred improvement and may open the next slot. Approval can open the next slot within the active sprint. Five fully approved slots can enter review. A separate finalized review must authorize the next sprint. Completion of Sprint 4 review leaves the workspace awaiting the final report. A paused or terminal workspace rejects new progression and generation. Phase 2 supplies structures and guards for later lifecycle authorities.

AI operation observability includes candidate and workspace identifiers, timestamps, lease, sanitized failure status, model identifier for published results, and per-cycle task generation/verification outcomes. Transport logs record measured request latency. Blueprint operations also persist sanitized per-cycle outcomes and known rejected criterion identifiers. Provider token counts are unavailable through the active interface.

## API and interface

All endpoints below use `/api/internships-v2` and require an authenticated student. Calls use same-student identity from the account. Candidate, task and workspace IDs absent from the caller's scope return 404. Invalid authentication returns 401 and a non-student account returns 403. Lifecycle and eligibility conflicts use 409 with a stable code where the caller can act on it.

- `GET /eligibility` returns exact handoff IDs, domain, role and initial difficulty or `CURRENT_BASELINE_REQUIRED` / `ACTIVE_INTERNSHIP`.
- `GET /frameworks/{role_id}` returns the fixed framework. Unknown roles return 404.
- `GET /blueprints` returns current unconsumed candidate options. `GET /blueprints/{id}` retrieves one owned candidate and reconciles expired preparation.
- `POST /blueprints/prepare`, `POST /blueprints/{id}/retry`, and `POST /blueprints/{id}/alternative` use the current database handoff and return candidate status, or a sanitized failure and recovery state.
- `POST /blueprints/{id}/confirm` requires a verified, current selection and returns its `WorkspaceView`.
- `GET /current` returns the owned active, paused or review workspace or null. `GET /history?limit=50&offset=0` returns the Phase 2 workspace history. `GET /workspaces/{id}` includes locked stack, blueprint, sprint and slot status, and pending improvements. Legacy history remains at `GET /api/simulations/mine`.
- `GET /workspaces/{id}/artifacts` returns accepted metadata only. `GET /workspaces/{id}/task` returns the current scoped task, its approved student-facing specification and pinned dependency versions, or null.
- `POST /workspaces/{id}/task/prepare`, `POST /workspaces/{id}/task/retry`, and `POST /workspaces/{id}/task/{task_id}/start` use the current authoritative slot state. Student requests do not carry approval, difficulty, evidence or competency values.

Example generation result for a persisted recoverable failure, with identity abbreviated.

```json
{
  "id": "<candidate UUID>",
  "status": "failed",
  "original_id": null,
  "profile_revision_id": "<profile revision UUID>",
  "framework_version": "1.0.0",
  "blueprint_version": "1.0.0",
  "verified_at": null,
  "failure_code": "provider_authentication_failed",
  "blueprint": null
}
```

The `/internships` route opens from the finalized baseline result. It uses authenticated blueprint review, alternative selection, explicit confirmation, a sprint roadmap, task start and recovery, accepted artifact summaries and new-format history. The existing onboarding flow remains the entry point for legacy resume. The screenshots use controlled AI content. [Local API and PostgreSQL mobile journey](full-workflow-mobile.png), [Mobile recovery and alternative fixture](internship-workspace-mobile.png)

## Verification

- Final focused PostgreSQL backend regression passed **120 tests**, including fresh-install model and constraint checks, historical Phase 1 upgrade/downgrade tests, five baseline paths, five internship fixtures, and stack compatibility.
- A subsequent focused rerun after adding the protected artifact summary, task correction and final schema returned **111 passed**, including ownership, dependency pinning and native Gemini 401 characterization. A further six-case run covered stale baseline rejection, exhausted task verification and scoped current workspace lookup. Four legacy Gemini transport retries also passed.
- The final full backend run completed **674 passed, 3 failed**. The failures occur in the unchanged legacy `test_competency_dynamic_task_focus.py` fake database, which does not implement `scalar_one()` used by the unchanged legacy generator at HEAD. The phase did not modify that generator or fixture.
- Frontend unit suite passed **38 tests**. Both Edge tests passed. The real frontend/API/PostgreSQL journey continued from Phase 1 registration to first-task start. The separate mobile browser fixture exercised alternative selection, explicit confirmation and generation error recovery. Production build passed with a chunk-size warning.
- Five role outcomes include eligibility, personalized-generation shape, verified candidate, explicit confirmation, four sprints with twenty fixed slots, independently verified first task and explicit start. The Frontend Developer fixture verified alternative selection, retries, same-candidate concurrency, evidence and sprint progression. Mobile verified paused/terminal guards and a new blueprint round after discontinuation. Backend verified a corrected task version, and Full Stack verified an Advanced blueprint and task with deeper integration scope. All five role tests retrieved the typed evaluation handoff after starting the first task.
- Controlled provider output was checked for shape and correct gating. The fixture is structural evidence, not a human review of live project or task quality. Controlled Advanced fixtures verify the classification and scoped task data. Live advanced task quality and conflicting authoritative feedback under concurrent requests remain unverified.
- Google accepted the official API endpoint connection and rejected the configured credential with HTTP 401. The earlier metadata probe identified `ACCESS_TOKEN_TYPE_UNSUPPORTED`. Key and model were unchanged. Live baseline and live Phase 2 generation and independent verification remain blocked.

Representative commands from the workspace root. Use the named empty fixture databases in a disposable local PostgreSQL instance.

```powershell
$env:PHASE16_TEST_DATABASE_URL = 'postgresql+psycopg://phase16@127.0.0.1:56418/aiwse_phase16_test'
$env:PHASE15_TEST_DATABASE_URL = 'postgresql+psycopg://phase15@127.0.0.1:56418/aiwse_phase15_upgrade_test'
$env:GEMINI_API_KEY = ''
Push-Location backend
..\.venv\Scripts\python.exe -m pytest tests/test_internship_blueprints.py tests/test_internship_framework.py tests/test_phase1_baseline_e2e.py tests/test_phase1_persistence.py tests/test_gemini_configuration.py tests/test_baseline_generation.py tests/test_technology_stacks.py -q --tb=short
..\.venv\Scripts\python.exe -m pytest tests -q --tb=short
Pop-Location
Push-Location frontend
npm run build
$nodeTests = @(rg --files src -g '*.test.js')
node --test @nodeTests
$env:M1_BASE_URL = 'http://127.0.0.1:56429'
npx playwright test -c playwright.module1.config.js
Pop-Location
```

For browser verification, run `backend/tests/phase1_browser_server.py` with the disposable `DATABASE_URL` and `PYTHONPATH` set to the backend, then start Vite with `VITE_API_BASE_URL=http://127.0.0.1:58016` on port 56429. The Phase 2 Edge test intercepts only its own test requests. For local application use, apply `alembic upgrade head` in the backend with the intended database explicitly configured, then run the existing backend and frontend launch commands. A working Gemini credential is required for live publication.

## Phase 3 handoff and continuation

`evaluation_context` returns the owned workspace, canonical role, locked stack, applicable skill snapshot, reviewed blueprint, active slot and sprint, canonical assigned task/version, criteria, expected format and hours, pinned artifacts, assignment/start timestamps and lifecycle state. The associated blueprint plan and slot carry skill and common competency opportunities. The future trusted evaluation service persists canonical submission and evaluation versions, then calls `apply_evaluation` with per-criterion evidence and the authoritative outcome. It supplies accepted artifact evidence and the next difficulty decision where applicable. Phase 5 calls `apply_sprint_review` only after a finalized authoritative review. These trusted interfaces are internal.

Continue with broader concurrent invalidation and evaluation scenarios and assign the future evaluation service to consume authoritative correction events when excluding affected evidence. An end-to-end acceptance run for each role using the browser remains open. Verify live Gemini with a credential Google accepts and run one actual blueprint generation/verification and first task generation/verification journey. Phase 3 production implementation remains separate.

## Files and acceptance

The changes are concentrated in `backend/app/api/routes/internships.py`, baseline handoff and legacy creation guards, internship service/schema/model modules, the seven Phase 2 Alembic revisions, focused backend tests, `frontend/src/pages/Internships.jsx`, its baseline and app entry points, the Playwright test, and the twelve reports in this directory.

- [x] Canonical baseline eligibility, five role frameworks, 100 slots and fourteen modelled stack variants.
- [x] Separate generation and verification, bounded corrections, retry, one alternative, explicit confirmation and stack locking.
- [x] Database-enforced active workspace uniqueness, immutable task assignment and dependency pinning.
- [x] Controlled task start, evaluation-dependent progression and sprint review gate.
- [x] Frontend and history entry points, scoped artifact summary, PostgreSQL acceptance and Edge smoke tests.
- [ ] Full regression suite green. Three existing legacy fixture failures remain.
- [x] Controlled invalid-assignment replacement publishes a new version and preserves provenance.
- [ ] Remaining concurrent authority and live-quality scenarios verified.
- [ ] Live Gemini quality and end-to-end provider acceptance confirmed.

## Complete abstract slot inventory

Each line gives the stable slot ID, fixed objective, expected outcome, artifact category and common competency IDs.

### Frontend Developer

- `frontend_s1_t1` · Set up the frontend project. A runnable application shell. Evidence project readme and source code. TC08.
- `frontend_s1_t2` · Build semantic page structure. A page with meaningful landmarks and controls. Evidence ui component. TC01.
- `frontend_s1_t3` · Implement reusable UI components. Components with clear responsibilities and interfaces. Evidence ui component. TC01.
- `frontend_s1_t4` · Implement responsive layouts. A layout that works across supported viewport sizes. Evidence ui component. TC03.
- `frontend_s1_t5` · Integrate navigation and initial views. Connected views with working client routes. Evidence source code. TC02.
- `frontend_s2_t1` · Implement application state management. Consistent shared state and appropriate browser persistence. Evidence source code. TC02.
- `frontend_s2_t2` · Handle forms and user input. A form with validation and actionable feedback. Evidence ui component. TC03.
- `frontend_s2_t3` · Integrate an API. A client feature wired to the documented service contract. Evidence source code. TC02.
- `frontend_s2_t4` · Render dynamic data. Views that render data and empty states correctly. Evidence ui component. TC07.
- `frontend_s2_t5` · Build an integrated frontend feature. A complete user workflow spanning components and state. Evidence source code. TC01.
- `frontend_s3_t1` · Handle failures and loading. Clear loading, failure and recovery behavior. Evidence ui component. TC07.
- `frontend_s3_t2` · Improve accessibility. Keyboard-accessible controls and accessible labels. Evidence ui component. TC03.
- `frontend_s3_t3` · Resolve a frontend defect. A documented diagnosis, fix and reproduction check. Evidence test artifact. TC04.
- `frontend_s3_t4` · Test frontend behavior. Tests covering representative user interactions. Evidence test artifact. TC03.
- `frontend_s3_t5` · Refine maintainability and performance. Simpler components and evidence of reduced avoidable work. Evidence source code. TC06.
- `frontend_s4_t1` · Integrate frontend features. Coherent user flows across integrated views. Evidence source code. TC02.
- `frontend_s4_t2` · Verify state and navigation consistency. Predictable route and state behavior across transitions. Evidence test artifact. TC03.
- `frontend_s4_t3` · Handle interface edge cases. Safe rendering and state recovery for atypical input. Evidence source code. TC05, TC07.
- `frontend_s4_t4` · Refine the final interface. A consistent, responsive and accessible interface. Evidence ui component. TC01.
- `frontend_s4_t5` · Document the frontend handoff. Instructions for setup, operation and known limitations. Evidence project readme. TC08.

### Backend Developer

- `backend_s1_t1` · Set up backend architecture. A runnable service with clear module boundaries. Evidence project readme and source code. TC08.
- `backend_s1_t2` · Design the data model. A schema with explicit entities and constraints. Evidence database schema. TC02.
- `backend_s1_t3` · Set up persistence. A reproducible database setup and working data access. Evidence configuration. TC01.
- `backend_s1_t4` · Implement an initial API. A working endpoint with predictable responses. Evidence source code. TC01.
- `backend_s1_t5` · Validate input and implement persistent operations. Validated writes that preserve data integrity. Evidence source code. TC03.
- `backend_s2_t1` · Implement core CRUD. Endpoints supporting the resource lifecycle. Evidence source code. TC02.
- `backend_s2_t2` · Implement business rules. Consistent service logic for domain constraints. Evidence source code. TC02.
- `backend_s2_t3` · Implement authentication. Identity checks and secure credential handling. Evidence source code. TC05.
- `backend_s2_t4` · Enforce authorization. Ownership and permissions enforced at service boundaries. Evidence source code. TC05.
- `backend_s2_t5` · Integrate the backend feature. A service workflow that combines routes, rules and persistence. Evidence source code. TC01.
- `backend_s3_t1` · Implement error handling and logging. Consistent failure responses and sanitized diagnostics. Evidence source code. TC07.
- `backend_s3_t2` · Improve security and data protection. Evidence of protected data and access boundaries. Evidence test artifact. TC05.
- `backend_s3_t3` · Resolve a backend defect. A documented diagnosis, fix and reproduction check. Evidence test artifact. TC04.
- `backend_s3_t4` · Test API behavior. Tests covering success paths, validation and service errors. Evidence test artifact. TC03.
- `backend_s3_t5` · Improve efficiency and reliability. Evidence of less avoidable work and predictable failure behavior. Evidence source code. TC06.
- `backend_s4_t1` · Integrate backend modules. A coherent service spanning the required modules. Evidence source code. TC02.
- `backend_s4_t2` · Enforce data integrity and business constraints. Reliable constraints for coordinated changes. Evidence database schema. TC03.
- `backend_s4_t3` · Handle backend edge cases. Stable behavior for atypical requests or data. Evidence source code. TC07.
- `backend_s4_t4` · Refine the backend. Reviewable service code and reproducible configuration. Evidence source code. TC01.
- `backend_s4_t5` · Document the backend API. Documented endpoints, authentication and operational setup. Evidence api contract. TC08.

### Full Stack Developer

- `full_stack_s1_t1` · Set up full stack architecture. Runnable client, service and documented project boundaries. Evidence architecture description and source code. TC08.
- `full_stack_s1_t2` · Build the database foundation. A schema that supports required application workflows. Evidence database schema. TC02.
- `full_stack_s1_t3` · Implement an initial backend API. A working service contract for the client. Evidence source code. TC01.
- `full_stack_s1_t4` · Implement the initial frontend. A usable interface structured into reusable components. Evidence ui component. TC01.
- `full_stack_s1_t5` · Connect frontend and backend. A client view that exchanges data with the service. Evidence source code. TC02.
- `full_stack_s2_t1` · Implement backend features. Server-side rules supporting the project feature. Evidence source code. TC02.
- `full_stack_s2_t2` · Build an interactive frontend feature. A responsive interface that captures and validates user input. Evidence ui component. TC03.
- `full_stack_s2_t3` · Implement end-to-end data operations. Updates that persist and appear consistently in the client. Evidence source code. TC03.
- `full_stack_s2_t4` · Integrate authentication and sessions. Sign-in, sign-out, access enforcement and session expiry behavior. Evidence source code. TC05.
- `full_stack_s2_t5` · Integrate full stack features. A workflow spanning navigation, service and persistence. Evidence source code. TC02.
- `full_stack_s3_t1` · Handle cross-layer validation and errors. Shared input contracts and actionable failure feedback. Evidence source code. TC07.
- `full_stack_s3_t2` · Improve security and access control. Evidence of enforcement across client and server boundaries. Evidence test artifact. TC05.
- `full_stack_s3_t3` · Resolve a cross-layer defect. A documented diagnosis and fix traced across the application. Evidence test artifact. TC04.
- `full_stack_s3_t4` · Test integrated workflows. Tests covering representative client and service behavior. Evidence test artifact. TC03.
- `full_stack_s3_t5` · Refine reliability and efficiency. Evidence of reduced unnecessary operations and stable behavior. Evidence source code. TC06.
- `full_stack_s4_t1` · Integrate the complete application. A cohesive application spanning the required workflows. Evidence source code. TC01.
- `full_stack_s4_t2` · Verify cross-layer data consistency. Consistent handling of state and persistence across updates. Evidence test artifact. TC03.
- `full_stack_s4_t3` · Handle end-to-end edge cases. Predictable behavior when representative workflows fail. Evidence source code. TC07.
- `full_stack_s4_t4` · Refine the final application. A coherent and maintainable final interface and service. Evidence source code. TC01.
- `full_stack_s4_t5` · Document the full stack handoff. Instructions for setup, application use, and known limits. Evidence project readme. TC08.

### Data Analyst

- `data_s1_t1` · Understand the problem and dataset. A data inventory and clear analytical questions. Evidence dataset metadata. TC02.
- `data_s1_t2` · Load and inspect the data. A repeatable import with an initial data profile. Evidence data preparation script. TC01.
- `data_s1_t3` · Assess data quality. An inventory of quality issues and validation criteria. Evidence technical document. TC03.
- `data_s1_t4` · Clean the dataset. A repeatable cleaning process with recorded decisions. Evidence data preparation script. TC01.
- `data_s1_t5` · Prepare structured data. A documented analysis-ready dataset structure. Evidence data preparation script. TC08.
- `data_s2_t1` · Explore data with SQL. Queries that retrieve and characterize relevant records. Evidence source code. TC02.
- `data_s2_t2` · Transform the data. Reproducible derived fields and standardized values. Evidence data preparation script. TC01.
- `data_s2_t3` · Merge and aggregate datasets. Validated joins and summaries at the intended granularity. Evidence analytical notebook. TC03.
- `data_s2_t4` · Perform statistical analysis. Results from appropriate methods with stated assumptions. Evidence analytical notebook. TC02.
- `data_s2_t5` · Develop analytical metrics. Defined measures with checked calculation rules. Evidence analytical notebook. TC03.
- `data_s3_t1` · Treat missing values and outliers. Documented treatment and evidence of its effects. Evidence data preparation script. TC07.
- `data_s3_t2` · Correct data validation errors. Reproducible checks and a verified correction. Evidence test artifact. TC04.
- `data_s3_t3` · Explore and visualize patterns. Charts backed by exploratory findings. Evidence visualization. TC02.
- `data_s3_t4` · Protect data and improve reproducibility. Documented data safeguards and repeatable analysis. Evidence technical document. TC05, TC08.
- `data_s3_t5` · Refine analysis efficiency. Evidence of less avoidable processing while preserving results. Evidence analytical notebook. TC06.
- `data_s4_t1` · Integrate the analytical workflow. A reproducible pipeline from source to findings. Evidence analytical notebook. TC01.
- `data_s4_t2` · Visualize the findings. Accurate charts matched to the analytical questions. Evidence visualization. TC01.
- `data_s4_t3` · Interpret findings and limitations. Evidence-based conclusions with explicit uncertainty. Evidence technical document. TC02.
- `data_s4_t4` · Make evidence-based recommendations. Recommendations traceable to the analyses. Evidence technical document. TC02.
- `data_s4_t5` · Document the reproducible analysis. A report with methods, findings and reproduction instructions. Evidence technical document. TC08.

### Mobile Application Developer

- `mobile_s1_t1` · Set up mobile application architecture. A runnable app with documented local setup. Evidence project readme and source code. TC08.
- `mobile_s1_t2` · Implement the initial screen. A touch-friendly screen that presents required content. Evidence ui component. TC01.
- `mobile_s1_t3` · Build reusable mobile UI components. Components with reusable layouts and inputs. Evidence ui component. TC01.
- `mobile_s1_t4` · Implement screen navigation. Predictable routes, parameters and back behavior. Evidence source code. TC02.
- `mobile_s1_t5` · Implement initial application state. Consistent state across screen interactions. Evidence source code. TC02.
- `mobile_s2_t1` · Build an interactive mobile feature. A complete touch-driven feature flow. Evidence source code. TC01.
- `mobile_s2_t2` · Handle forms and input. Mobile controls with validation and actionable feedback. Evidence ui component. TC03.
- `mobile_s2_t3` · Implement local persistence. App-local data that survives appropriate lifecycle transitions. Evidence source code. TC03.
- `mobile_s2_t4` · Integrate an API. A mobile feature with documented service integration. Evidence source code. TC02.
- `mobile_s2_t5` · Integrate mobile features. A workflow across screens and local or remote data. Evidence source code. TC01.
- `mobile_s3_t1` · Handle asynchronous work and errors. Responsive UI with predictable network failure behavior. Evidence source code. TC07.
- `mobile_s3_t2` · Improve mobile authentication and security. Protected session data and safe permission behavior where relevant. Evidence source code. TC05.
- `mobile_s3_t3` · Resolve a mobile defect. A documented diagnosis, fix and reproduction check. Evidence test artifact. TC04.
- `mobile_s3_t4` · Test mobile behavior. Evidence for representative UI and lifecycle behavior. Evidence test artifact. TC03.
- `mobile_s3_t5` · Refine responsive layouts and resource use. Usable layouts across sizes with evidence of efficient resource use. Evidence ui component. TC06.
- `mobile_s4_t1` · Integrate cross-screen features. Coherent flows that span screens and navigation. Evidence source code. TC02.
- `mobile_s4_t2` · Verify state consistency. Stable state across navigation, backgrounding and resume. Evidence test artifact. TC03.
- `mobile_s4_t3` · Handle mobile edge cases. Predictable behavior under representative device or network failures. Evidence source code. TC07.
- `mobile_s4_t4` · Refine the mobile application. Consistent layouts, feedback and feature behavior. Evidence ui component. TC01.
- `mobile_s4_t5` · Document the mobile handoff. Instructions for local setup, feature use and known limitations. Evidence project readme. TC08.

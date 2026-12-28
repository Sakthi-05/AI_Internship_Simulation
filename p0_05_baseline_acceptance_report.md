# P0-05 baseline assessment acceptance

## A. Executive verdict

**OFFLINE ACCEPTANCE PASSED — LIVE SINGLE-SCENARIO ACCEPTANCE PASSED.**

| Scope | Status |
| --- | --- |
| Implementation | PASS — baseline schema, lifecycle, timer, scoring, classification, confidentiality and progression contracts are present. Two verified defects were corrected and malformed-output regressions were added. No scoring, threshold, timer or allocation methodology was changed. |
| Offline integration | PASS — all five tracks in predefined and custom stack modes passed against disposable PostgreSQL with provider-boundary fixtures. |
| Browser verification | PASS — 11 backend-connected browser flows and 9 mocked frontend baseline tests passed offline; one live results/progression browser check also passed. |
| Live AI verification | PASS for the single authorized execution — one Frontend Developer predefined baseline attempt using `gemini-3.5-flash-lite`; exactly 2 provider HTTP requests (generation and independent verification), both HTTP 200. See `p0_05_live_baseline_report.md`. |
| Overall P0-05 acceptance | PASS for the executed live scope. Other tracks/custom stacks and project blueprint generation (P0-06) were not run live under the single-model-execution limit. |

The offline section below made **zero external AI requests**. The later live
verification made exactly two Gemini requests for one baseline generation
operation. P0-03A provider routing is still not implemented.

## B. Audit and corrections

| Layer | Contract |
| --- | --- |
| HTTP | `backend/app/api/routes/baseline.py` exposes authenticated status, preparation, retry, start, autosave, submission, canonical result, continuation, history and handoff. Student ownership is checked before reading or writing an attempt. |
| Lifecycle | `baseline_lifecycle.py` checks the approved career goal and current compatible finalized profile, binds a confirmed stack and immutable skill snapshot, leases preparation, reconciles expiration, and freezes submission before scoring. |
| Generation | `baseline_allocation.py` assigns deterministic skill and difficulty slots. `baseline_generation.py` builds the prompts, validates both provider response contracts and checks the independent reviewer’s solved keys. Only verified snapshots become ready. |
| Persistence | `AssessmentAttempt` owns the private question snapshot, deadline, operation metadata and final result. `AssessmentAnswer` owns per-question selections and optimistic write timestamps. Private and public question schemas are separate. |
| Frontend | `BaselineAssessment.jsx` coordinates preparation, server-offset countdown, serialized saves and recovery. `BaselineIntroduction.jsx`, `BaselineExam.jsx` and `BaselineResults.jsx` render the authoritative stages. |
| Handoff | `baseline_handoff.py` checks the current revision, confirmed stack, reviewed skills and canonical result. Project progression consumes the persisted difficulty. |

### Verified defects and corrections

| Defect | Root cause | Affected files | Correction | Regression coverage | Verified outcome |
| --- | --- | --- | --- | --- | --- |
| JSON boolean `true` was accepted as weighted `target_level` 1 | Python treats `bool` as an `int` subclass, so literal comparison accepted it | `backend/app/services/baseline_generation.py` | Added a before-validator that requires the original JSON type to be `int` | `boolean_level` in `test_weighted_response_rejects_invalid_questions_before_independent_review` | Rejected and never published; 3 bounded correction cycles then fail closed |
| Baseline generation collapsed distinguishable transport failures to `provider_unavailable` | Special-case exception handling bypassed the shared sanitized classifier | `backend/app/services/baseline_generation.py` | Uses `generation_provider_failure` to preserve authentication, timeout, model, configuration, rate-limit, quota, network and invalid-response categories | `test_baseline_preserves_sanitized_provider_category`, `test_native_401_is_safe_and_not_retried`, `test_failed_generation_retry_and_frozen_submission_recovery` | Correct sanitized failure code persists; failure state is recoverable by retry on the same attempt |
| Empty, invalid-JSON, truncated and candidate-less provider outputs lacked explicit baseline-boundary regressions | Test matrix omitted these response faults | `backend/tests/test_baseline_generation.py` | Added `test_malformed_provider_output_never_publishes` (3 cases) and `test_missing_provider_candidate_is_a_sanitized_failure` | New tests plus existing generation fault matrix | Malformed output fails closed after 3 cycles as `invalid_generation`; missing candidate fails once as `invalid_provider_response`; no invalid snapshot is published |

Existing lifecycle, scoring, allocation, timer, authorization and publication
logic was preserved without change. No schema migration or frontend production
change was made for P0-05.

## C. Five-track matrix

The ten integration scenarios exercise both predefined and custom contexts.
Custom stacks are submitted, reviewed, confirmed, rated and finalized through
the application. Only the proposal, reviewer output and assessment content
are controlled fixtures.

| Role | Predefined | Custom | Expected lifecycle evidence |
| --- | --- | --- | --- |
| Frontend Developer | React frontend | HTML, CSS, TypeScript, Angular | Expiry after one saved answer, Beginner result and stable handoff |
| Backend Developer | Python backend | JavaScript, Node.js, Express.js, MongoDB | Parallel start with same deadline, partial submission, Intermediate result |
| Full Stack Developer | React and Python | HTML, CSS, TypeScript, Angular, Java, Spring Boot, MySQL | Complete submission, Advanced result and stable handoff |
| Data Analyst | Python analytics | R, SQL, tidyverse, ggplot2, SQLite | Complete submission, Advanced result and stable handoff |
| Mobile Application Developer | React Native | JavaScript, React Native entered as a custom description | Complete submission, Advanced result and stable handoff |

For all ten scenarios the tests verify: approved career goal, selected role,
selected technology labels and IDs, rated skill IDs and ratings in the
generation context, 24 distinct MCQs, four options per question, absence of
answer keys and explanations before submission, cross-student rejection,
autosave conflicts, duplicate preparation and submission, expiry scoring,
difficulty classification, canonical result retrieval, handoff and project
progression blocking. These fixture results do not establish live semantic
question quality.

## D. Edge-case matrix

| Area | Expected behavior | Actual verified behavior | Method | Status |
| --- | --- | --- | --- | --- |
| Provider response structure | Reject fewer or more than 24, duplicate slots, malformed structures, missing fields, wrong types, duplicate/missing/extra options, missing or invalid key, unknown skills, wrong level, boolean level, model-supplied weights | All rejected before independent review; fail closed after 3 cycles | `test_baseline_generation.py` focused suite | PASS |
| Provider malformed output | Empty, invalid JSON, truncated and candidate-less responses never publish | Malformed output retries 3 cycles and fails as `invalid_generation`; missing candidate fails as `invalid_provider_response` | New tests in `test_baseline_generation.py` | PASS |
| Provider independent review | Reject wrong solved key, rejection, inconclusive review and reviewer schema failure | Rejection retries; inconclusive verification fails as `verification_inconclusive`; only APPROVED snapshots become ready | `test_complete_verified_attempt`, `test_generation_fails_closed` | PASS |
| Provider failures | 503, 429, 500, 404, 400, timeout, connection failure, 401, exhausted correction retries | Distinct sanitized codes preserved; start blocked; retry uses same attempt; no invalid publication | `test_baseline_preserves_sanitized_provider_category`, `test_native_401_is_safe_and_not_retried`, `test_failed_generation_retry_and_frozen_submission_recovery` | PASS |
| Key confidentiality | No answer key before submission; authoritative server key; refusal of manipulated client score | Active view excludes `correct_option_id` and `explanation`; result refused 409 pre-submission; client cannot submit score or key; post-submission review shows answers | E2E, browser flows, `test_ready_projection_never_reads_or_exposes_private_questions` | PASS |
| Answer writes | Valid select/change/clear, multi-answer, refresh restore, invalid question/option, cross-student, stale save, concurrent save, save after expiry/submission | All checked; optimistic timestamp rejects stale or concurrent overwrite; latest accepted selection restored | E2E five-track scenarios, `test_concurrent_autosave_preserves_one_selection`, browser flows | PASS |
| Autosave frontend | Saving state, failure recovery, retry without exposing raw errors | Serialized writes, pending state, retry/discard recovery, generic accessible errors | 9 mocked Playwright tests and 10 backend-connected flows | PASS |
| Timer and expiry | Server deadline 30 min once; refresh does not reset; saves/submit at or after expiry rejected; expired attempt scored only from saved answers | Deadline preserved across refresh/relogin; exact boundary tested with controlled clock; expired result restored from server; `submission_reason` is `expired` | `test_natural_expiry_scores_only_saved_answers` [0,1,24], countdown browser flow | PASS |
| Client clock manipulation | Timer uses server offset, not browser clock | Frontend derives offset from `server_time`; mocked clock-shift tests confirm server reconciliation | `baseline-examination.spec.js` pending save/submit tests | PASS |
| Submission | Partial/all unanswered/normal submit; duplicate and concurrent submit return one canonical result; client score fields ignored | Repeated submit returns identical result; exact schema forbids extra fields; frozen submission recovered after interrupted scoring | E2E five-track scenarios, `test_failed_generation_retry_and_frozen_submission_recovery`, browser flows | PASS |
| Scoring | Deterministic weighted score; correct all, incorrect all, mixed, unanswered, exact decimal precision and boundaries | Independent weighted calculations and boundary tests passed; no provider involved in scoring | `test_weighted_baseline.py`, `test_baseline_scoring.py`, browser flow independent check | PASS |
| Classification | Advanced / Intermediate / Beginner per documented thresholds | Exact and adjacent boundaries passed; frontend displays persisted value | `test_unrounded_difficulty_boundaries_and_unanswered_denominators`, `baseline-results.spec.js` | PASS |
| Results and progression | Canonical results after refresh/relogin; incomplete/failed/invalid attempts cannot unlock; repeated continue is idempotent | Eligibility blocked before completion; continue is idempotent; repeated requests do not duplicate projects; cross-student and anonymous calls rejected | Five-track E2E, browser flows, existing internship regression suite | PASS |
| Authorization | Own attempt only; other student 404; tampered identifiers rejected; admin unaffected | Verified for read, answer write, submit, result and continuation | E2E, browser flow with second student, existing auth regressions | PASS |

### Verification bounds

- Browser countdown verification used a controlled server clock near the
  persisted deadline rather than waiting the full 30 minutes.
- Backend persistence of deadline and recovery after restart is covered by
  API/lifecycle tests, not by a browser process restart of the backend.
- Multi-tab autosave conflict is covered at the API concurrency level; the
  frontend serializes saves within one tab.
- Sufficient technical correctness, plausibility and substantial semantic
  duplication of live questions require the deferred live review.

## E. Browser verification

**Eleven backend-connected browser flows passed** against the actual React
frontend, FastAPI backend and disposable PostgreSQL, with fixtures only at the
AI provider boundary.

- Ten lifecycle flows: all five roles in predefined and custom modes. Each flow
  signed in, acknowledged and started the assessment, verified 24 questions,
  checked no exposed keys, saved one correct and one incorrect answer, navigated
  questions, refreshed and restored both answers, checked the persisted deadline,
  submitted a partial attempt, independently checked weighted marks and Beginner
  classification, repeated submit for an identical result, reloaded results,
  signed out and back in with results preserved, and continued to Internships.
  The first flow also exercised a provider timeout, retrieved the failed state
  and retried the same preparation before the timer started. A second student
  was denied read and submit access to the first student's attempt.
- One natural countdown flow moved the test server clock near the persisted
  deadline. The timer elapsed in the browser, the expired result was displayed,
  reloaded, restored in a new browser process after sign-out/sign-in, and
  continued to Internships.

Bridge fixture startup: the browser fixture server created ten finalized
synthetic profiles and used a timeout fixture once for the recovery case.
All account emails were synthetic and disposable.

Separately, **nine mocked frontend acceptance tests passed** covering
preparation/start recovery, pending save/submit at expiry, failed save
recovery, timer warnings, answer review protection and all three displayed
difficulty levels. These are mocked frontend-only tests and are not counted
as backend-connected flows.

## F. Canonical weighted scoring

Current attempts use `baseline-v2.3`, scoring `3.0.0`. Correct Beginner,
Intermediate and Advanced questions earn 1, 2 and 3 marks respectively.
Incorrect and unanswered questions earn zero. Earned marks divided by all
available marks, multiplied by 100, gives proficiency:

`percentage = (100 * earned / maximum)` rounded to four decimal places with
half-up rounding. The UI shows two decimals.

Skill importance and self-ratings affect deterministic allocation only; they
add no direct marks. The 24-question snapshot enforces positive
version-specific weights and at least three questions per difficulty. The
maximum for weighted attempts is the sum of question weights (for example 65
for the standard 24-question distribution without optional skills, 62 with an
optional skill).

Documented authoritative thresholds:

- **Advanced**: weighted proficiency at least 80% (exact integer comparison
  `5 * earned >= 4 * maximum`), at least three Advanced questions, and at
  least 60% accuracy across Advanced questions (`5 * correct >= 3 * total`).
- **Intermediate**: at least 50% weighted proficiency, at least three
  Intermediate plus Advanced questions combined, and at least 50% accuracy
  across that combined set, checked only after Advanced fails.
- **Beginner**: neither rule is met. Unanswered questions remain in every
  denominator.

Independently verified boundary cases include `40/50` at the Advanced boundary,
`39/50` below it, `40/50` with only 2/5 Advanced accuracy (Intermediate),
`25/50` at the Intermediate boundary, `24/50` below it, correct at `100/100`
with insufficient difficulty coverage (Beginner), all correct, all incorrect,
and all unanswered. Frontend display matches persisted classification and
labels the result using the canonical value. Historical methodologies remain
versioned and unchanged.

## G. Regression

All commands ran with `GEMINI_API_KEY=''` and disposable PostgreSQL 18
databases on loopback port 55472.

| Check | Result |
| --- | --- |
| Focused baseline suite (allocation, generation, lifecycle unit, scoring, weighted, domain-aware, five-track E2E, custom onboarding, custom coherence) | **253 passed, 1 skipped** (skip is the opt-in browser countdown requiring `M1_BASE_URL`; countdown passed separately below) |
| `test_baseline_generation.py` after adding malformed-output regressions | **34 passed** |
| Full backend regression | **1,502 passed, 0 failed, 6 skipped, 0 setup errors** in 281.19 s |
| Backend-connected browser flows | **11 passed** (10 lifecycle + 1 natural countdown) |
| Mocked frontend baseline Playwright tests | **9 passed, 0 failed** |
| Frontend lint (`npm run lint`) | PASS — **4 warnings, 0 errors** |
| Frontend production build (`npm run build`) | PASS — existing large-chunk warning only |
| Alembic heads | Single head `merge_workplace_comms_001` |
| Real DB / historical records | Untouched; see Integrity |

The full suite baseline was 1,475 passed before P0-05. The current total is
1,502 passed with zero failures or setup errors. The 6 skips are the two
opt-in Gemini checks, three workbook checks requiring the bundled runtime, and
the browser countdown test when `M1_BASE_URL` is unset.

Environment note: the first full-suite attempt failed in two setup areas
because `aiwse_phase15_clean_test` had not been created and the disposable
root test database needed pre-migration for three backend tests. Neither was
a product defect. With the disposable databases reset and prepared, the full
suite above passed completely.

## H. Deferred live verification

**Zero external AI requests were made during the offline task.** All offline
provider responses were controlled fixtures. A later single live execution
passed the baseline generation and verification gates; see
`p0_05_live_baseline_report.md` for the two HTTP 200 requests, token usage and
live results. Live gates still not executed:

| Operation | Actual prompt builder / schema | Required semantic quality | Role and stack coverage | Independent validators | Evidence needed for final acceptance |
| --- | --- | --- | --- | --- | --- |
| Generate weighted baseline | `baseline_generation._GENERATOR` with `WeightedGenerationResponse` and authoritative allocation context | 24 complete, unique, meaningful questions; plausible distractors; one defensible key; correct skill/role/technology relevance; assigned Beginner/Intermediate/Advanced demand; no clues, ambiguity or external-resource dependency | All 5 roles, predefined and custom stacks (10 scenarios; custom scopes distinctly different technologies) | Pydantic strict schema, slot/coverage/shape checks in `structure()`, canonical duplicate-prompt check, `verification_metadata` required | Per-role live snapshots showing model, cycle count, accepted 24 questions, request/corrective attempt counts, token usage, latency and saved independent review |
| Independently review questions | Same service, `_VERIFIER` prompt with `VerificationResponse` | Independent solved key and reason per slot; one defensible answer; difficulty fit; relevance; no substantive repeats or contradictions; genuine rejection or correction of defective proposals | Same 10 scenarios | Finding count and slot-set equality, APPROVED verdict, matching solved key, bounded 3-cycle correction | Independent review output, disagreement/rejection cases, confirmation only verified snapshots become start-eligible |
| Benchmark provider resilience (deferred P0-03A) | Same canonical baseline context and prompts against Gemini primary, Gemini secondary and Ollama | N/A for scoring; performance and reliability comparison | Representative frontend, backend, full-stack, analytics, mobile and unfamiliar legitimate custom cases | Existing validators unchanged | Latency, HTTP status, retries/corrections, token usage, acceptance rate and quality review per provider |

The P0-03 Frontend sample reported 11,042 provider tokens for generation and
14,319 for verification. These are single-sample measurements, not limits or
forecasts. Scoring, expiry, result retrieval and handoff do not require a
live provider.

Shared infrastructure requirements recorded for later P0-03A resilience work:

- Preserve the sanitized provider failure taxonomy already used by baseline
  generation and the existing bounded retry/correction limits.
- Add provider selection/routing and health state outside `generate_verified`;
  keep canonical validation, ownership, attempt identity, lease and deadline
  semantics unchanged.
- Keep the persisted preparation operation identity for safe retry and avoid
  duplicate generation across provider fallback.
- Track live provider outages as seen in P0-04 (6 HTTP 503 responses across 17
  attempts); ensure a recoverable user-visible state and a safe retry path.
- Measure latency and token usage per provider on the canonical scenarios
  listed above.

## I. Integrity

- **Zero external AI requests** were made. `GEMINI_API_KEY` was set empty for
  all backend and browser runs. No Gemini, OpenAI or other external provider
  was contacted. The remaining P0-04 allowance was not consumed.
- Previous P0 fixes were preserved: P0-01 dependencies, P0-02 single migration
  head, P0-03 configuration/transport classification, P0-04 authentication,
  onboarding and custom stack parser corrections.
- No schema migration, provider routing, scoring methodology, difficulty
  threshold, timer policy, four-sprint/five-task structure or adaptive rule
  was changed.
- The real application database and historical records were not intentionally
  modified. During isolated verification, one mis-scoped test invocation
  (without test conftest environment isolation) inserted 9 synthetic
  `Test Corp`/`student_*` fixture groups into the local `ai_internship`
  database. All 9 groups and their dependent synthetic rows were immediately
  deleted, and a check across every table with a `student_id` column confirmed
  zero leftovers. No pre-existing row was changed or removed. All subsequent
  runs used disposable databases only.
- No commit or push was made. No real student data was used.
- Modified files for this task:
  - `backend/app/services/baseline_generation.py` — weighted integer type
    validation and sanitized provider failure classification.
  - `backend/tests/test_baseline_generation.py` — invalid weighted response,
    provider failure category and malformed-output regressions.
  - `backend/tests/test_phase1_baseline_e2e.py` — five-role predefined and
    custom lifecycle scenarios with generation-context assertions.
  - `backend/tests/test_p004_custom_onboarding.py` — reusable custom-stack
    fixture created during P0-04 and reused here.
  - `frontend/tests/p005-browser-server.py` and
    `frontend/tests/p005-browser.mjs` — backend-connected browser acceptance
    harness and matrix.
  - `p0_05_baseline_acceptance_report.md` — this report.

Remaining risks:

- Live semantic question quality, difficulty fit and distractor plausibility
  are not verified without live provider output.
- Provider availability remains a demonstration risk; P0-03A resilience and
  provider routing are not implemented.
- Browser flows verify refresh, re-login and browser restart; backend restart
  during an active attempt is verified at the API/persistence level only.
- Multi-tab browser autosave conflicts are verified at the API level, not with
  two simultaneous browser tabs.

**OFFLINE ACCEPTANCE PASSED — LIVE AI ACCEPTANCE PENDING.**

## J. P0-04/P0-05 manual acceptance preflight

The follow-up audit found a medium-severity profile-edit defect. A direct
request could replace a saved name with an empty string after normalization
and leave the student unable to validate their career goal.
`backend/app/api/routes/students.py` now rejects an explicitly blank name
before any profile write. Omitting the field still supports partial edits.
The two added cases in `backend/tests/test_p004_authentication.py` check
empty and whitespace-only names and verify the entire rejected edit remains
unapplied.
The stack-first integration test now expects the rejection at profile save,
where invalid input is stopped before a later career-goal request.

`backend/tests/test_baseline_generation.py` adds a transport-fixture check
that rejects and logs `MAX_TOKENS` even if the visible text parses. Existing
wire tests assert 16,384 output tokens for baseline and 8,192 for other native
structured requests. This follow-up left model selection, budgets, truncation
monitoring, retry limits, scoring, and answer-key policy unchanged.

Manual testing needs a migrated local PostgreSQL database for synthetic
accounts, an enabled Gemini key in ignored `backend/.env`, the configured
`gemini-3.5-flash-lite` model and
`GEMINI_BASELINE_MAX_OUTPUT_TOKENS=16384`. Set
`VITE_API_BASE_URL=http://127.0.0.1:8000` in `frontend/.env` and restart
the backend after editing its environment. This preflight made zero live
provider calls and preserved the prior live evidence.

Follow-up targeted results were 78 passed and one browser-gated skip on
disposable PostgreSQL, and 127 passed in the generation/scoring/provider
subset. Browser reruns passed 11 backend-connected baseline flows, nine
mocked baseline cases, and 11 onboarding UI cases. Lint passed with four
existing warnings, and the production build passed with its size warning.
The final root suite finished with **1,506 passed, 0 failed, 6 skipped and
0 setup errors** in 293.13 seconds. The test process set the Gemini key to an
empty value before importing application settings and checked that the
effective key was empty. Two live checks and three optional workbook checks
were skipped. The browser countdown skipped in the root suite and passed in
the separate browser run.

The current checkout is ready for manual acceptance of both P0-04 and P0-05,
subject to the regression results below. For P0-04, the outstanding live
cases are Full Stack revalidation, Data Analyst custom approval and Mobile
career-goal and custom approval. For P0-05, assess live question relevance,
single-answer correctness and difficulty fit on representative scopes. End
the manual smoke flow at the Internships eligibility screen for this scope.

From the repository root, start the backend using the existing root virtual
environment after setting `DATABASE_URL` in `backend/.env` to the synthetic
database.

```powershell
Set-Location backend
& ..\.venv\Scripts\python.exe -m alembic upgrade head
& ..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

From the repository root in a second PowerShell terminal, start Vite.

```powershell
Set-Location frontend
npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

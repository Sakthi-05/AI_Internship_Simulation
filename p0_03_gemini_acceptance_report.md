# P0-03 Gemini configuration and reliability

## A. Verdict

**PASS.** All mandatory P0-03 live gates succeeded using
`gemini-3.5-flash-lite`, a synthetic Frontend Developer student and a fresh
disposable PostgreSQL database.

## B. Audit findings

- Local runtime, environment example and Compose used three different Gemini
  model defaults. Compose also set an empty key that could override configuration.
- Three retry regressions failed while reading `Retry-After` because the test
  response double lacked the standard HTTPX `headers` attribute. The real HTTPX
  response API provides it.
- The provider retried all server and HTTPX request errors broadly. Invalid keys
  returned as HTTP 400 and model lookup failures lacked distinct categories.
- Legacy schema-free generation used a process-wide JSON cache keyed by prompt and
  model. It could reuse a response between independent operations or retain output
  that had yet to pass a workflow validator.

## C. Implementation

- Aligned application and example defaults and removed hardcoded Compose overrides.
- Classified authentication, model, quota, rate limit, network, timeout, server
  and request-configuration failures. Preserved the existing retry count and
  backoff window.
- Validated the HTTP 200 envelope before extracting text. Preserved strict
  schema and semantic validation and workflow-specific correction limits.
- Removed the shared Gemini output cache. Existing workflow persistence and
  idempotency still govern duplicate operations and result retrieval.
- Career goal and custom stack review now provide actionable service messages.
  Configuration failures require operator action. Transient failures offer retry.
- Corrected the HTTPX test double and added transport/envelope regressions using
  genuine HTTPX responses with a mocked transport.

## D. Effective configuration

The local settings audit found the configured model `gemini-3.5-flash-lite`
and a populated credential. Credential contents were omitted. Local settings
load `backend/.env`, Git ignores that file, and Compose reads it as an optional
environment file. The successful live responses confirm model access and
structured-output compatibility for this key. Billing status and remaining
account quota were not measured.

## E. Recovery contract

| Failure | Behaviour |
| --- | --- |
| Invalid or restricted key, HTTP 401/403 | Stop transport retries and classify as authentication failure |
| Unavailable configured model, HTTP 404 | Stop and classify as model unavailable |
| Invalid schema or other request configuration, HTTP 400 | Stop and keep sanitized provider diagnostics |
| Explicit exhausted or zero quota | Stop and wait for quota restoration |
| Temporary 429 and HTTP 408/500/502/503/504 | Retry within the existing operation limit |
| Timeout, network failure or interrupted protocol | Retry when eligible within the existing operation limit |
| Retry-After exceeds the two-second window | Stop rather than retrying before the provider allows |
| Invalid JSON envelope, empty or blocked response, output truncation | Reject and leave correction to the bounded workflow |
| Invalid academic output or evidence | Existing validators and targeted workflow correction remain authoritative |

Transport allows two requests for ordinary calls and three for the existing
legacy review path. Default HTTPX request timeouts are 20 seconds for ordinary
and 45 seconds for native structured calls. Existing workflow deadlines may end
an operation sooner. The timeout settings can be lowered for local environments.

| Workflow | Request and persistence boundaries |
| --- | --- |
| Career goal and custom stack | Structured review with a 35-second deadline per schema attempt. Accepted goal reviews are tied to the input fingerprint. Stack publication follows deterministic validation. |
| Baseline | Question generation and independent verification share a 150-second operation deadline. A prepared attempt is reused. The assessment starts through its separate start operation. |
| Blueprint and task generation | Generation and independent verification use the shared Gemini transport. Confirmations and retries are tied to persisted candidates and assignment state. |
| Practical submissions | The saved submission and evidence inventory precede evaluation. The evaluator validates the assessment before publishing evaluation and artifact changes. |
| Workplace, Defence and final synthesis | Shared structured processing uses a 55-second deadline per provider stage. Distinct operation leases and canonical validation protect publication. The PDF reads persisted final assessment data. |

## F. Automated verification

- Full backend suite on disposable PostgreSQL: **1,458 passed, 0 failed,
  6 skipped, 0 errors** in 284.38 seconds. Skips were two opt-in Gemini checks,
  three workbook checks requiring the bundled runtime, and one browser countdown
  check requiring a running frontend.
- Gemini configuration, transport and review regression suite: 72 passed.
- Targeted Playwright recovery suite: 12 passed across onboarding, baseline,
  blueprint, Defence and final assessment. The sandboxed browser could not
  launch Edge. The local checks passed with mocked endpoints.
- Production frontend build and lint passed. Lint reported four warnings.
- Compose configuration validation passed with the existing obsolete-version
  warning.
- Dependency check passed. Alembic reported one head,
  `merge_workplace_comms_001`. `backend/.env` is ignored and has no tracked Git
  history.

## G. Live verification

After the explicit authorization, the structured probe and the authenticated
synthetic application run completed. The disposable database was migrated to the
existing head and the local scheduler was not started.

| Stage | HTTP attempts | Observed result |
| --- | ---: | --- |
| Connectivity and structured-output probe | 2 | HTTP 503 `UNAVAILABLE` in 1.281 s, then HTTP 200 in 2.594 s. Required fields, enum and boolean matched the expected JSON. |
| Career goal | 1 | Approved. Repeating the same authenticated request reused the persisted approval without a provider call. |
| Baseline | 2 | Generation and independent review succeeded. Prepare reused its persisted attempt. Start returned 24 distinct MCQs with four options each and no correct option IDs. The deliberately unanswered synthetic attempt went through normal submission and scoring. |
| Blueprint | 2 | Generation and independent review produced a verified blueprint. Normal confirmation created the workspace. |
| First task | 2 | Generation and independent review produced the available Beginner task “Establish Frontend Project Foundation.” |
| Practical submission evaluation | 1 | The actual ZIP upload completed assessment with `APPROVED`. Repeating evaluation returned the same persisted evaluation without an additional provider call. |

The submitted synthetic ZIP contained eight files: a package manifest, Vite
configuration, HTML entry page, React entry point and shell, reusable craft
card, responsive stylesheet and README. It was authored against the generated
criteria. Additional revision, next-task adaptation, chat, workplace, Defence
and sprint-review operations were not exercised live. The run did not create
artificial prerequisites or request regeneration of valid results.

## H. API usage

**10 of 60 HTTP attempts consumed.** One probe retry recovered from HTTP 503,
and there were zero application transport retries or corrective calls. The
run used 10 of 40 planned requests and none of the 20-request reserve. Provider
responses reported **66,126 tokens** across nine successful requests
(49,759 prompt and 16,367 candidate tokens). No usage was reported for the 503.
No cost estimate was made.

## I. Live reliability metrics

| Metric | Sample result |
| --- | ---: |
| HTTP success | 9/10 (90%) |
| First-attempt HTTP success across provider calls | 8/9 (88.9%) |
| Completed live verification operations | 6/6 |
| Recovery after HTTP 503 | 1/1 probe |
| Successful structured responses accepted by the applicable validation | 9/9 |
| Provider HTTP latency | 1.281–12.735 s, median 4.398 s across 10 attempts |

The authenticated run passed in 117.91 seconds, including setup and the wait
for ZIP preparation. This small sample does not establish a future reliability
rate.

## J. Integrity

Only synthetic workflow data was transmitted. The live run used a new loopback
PostgreSQL cluster and the isolated test database. The real application
database was untouched. Repeated career review, baseline preparation and
practical evaluation made zero additional provider requests and reused the
persisted results. The synthetic blueprint and task progressed through normal
confirmation and start operations. Existing automated tests cover rollback,
saved answers, allowance consumption, and later progression gates.

## K. Acceptance checklist

| Criterion | Status |
| --- | --- |
| Configurable model and consistent defaults | PASS |
| Demo account can access the configured model and use structured output | PASS |
| Credential supplied from ignored environment configuration | PASS |
| Existing three retry regressions | PASS |
| Actionable authentication, model, quota and transport failure handling | PASS in offline tests |
| Live connectivity and valid structured response | PASS |
| Mandatory live career goal review | PASS |
| Mandatory live baseline generation | PASS |
| Mandatory live practical submission evaluation | PASS |
| Live blueprint and first task generation | PASS |
| Later optional live checks | NOT TESTED |

## L. Demonstration readiness

The required live demonstration path passed. A real provider 503 occurred and
the limited retry recovered. External quota, service availability and future
model availability remain demonstration risks.

## M. Git and database status

Branch `latest_version`. P0-03 changes are in `README.md`,
`backend/.env.example`, `docker/docker-compose.yml`,
`backend/app/core/config.py`, `backend/app/services/ai/ai_service.py`,
`backend/app/services/stack_first_review.py`,
`backend/app/services/stack_first_onboarding.py`,
`backend/tests/test_review_provider_validation.py` and
`backend/tests/test_gemini_reliability.py`, plus this report.
Existing P0-01 and P0-02 changes were preserved. No commit, push or development
database migration was performed.

The live pass added only the opt-in `backend/tests/p003_live_check.py` harness
and synthetic verification artifacts under `.p003-live-20261227`. No shared
provider behaviour or production code changed during live verification. The
prior full backend result therefore remains the final offline regression
result. The live harness passed one test against the fresh database.

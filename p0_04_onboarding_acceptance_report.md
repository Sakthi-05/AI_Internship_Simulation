# P0-04 authentication and onboarding verification

## Verdict

**PARTIAL PASS.** Authentication, ten browser traversals, and all five
downstream context traces passed. The follow-up live run exercised part of the
matrix across two sessions. The continuation finalized Frontend, found and
corrected a technology extraction defect, and stopped on sustained HTTP 503
while reviewing the Data Analyst custom stack. The cumulative count is 17 attempts.

## Audit and corrections

- Registration only checked for an at-sign before account creation and saved names
  after trimming, so a malformed address or a name consisting entirely of
  whitespace could reach persistence. The service now validates the normalized
  address and trimmed name before writing either record.
- The new-account password path previously allowed strings that bcrypt truncates.
  Registration now enforces the 72 UTF-8 byte limit and retains the existing
  eight-character minimum. Login continues to accept existing bcrypt and PBKDF2
  credentials. PBKDF2 passwords beyond the bcrypt limit are left in their
  compatible format rather than silently changing their hash semantics.
- Registration rejects unexpected fields, including attempts to supply a role.
  Auth request errors omit input values and associate feedback with a field where
  applicable. The frontend exposes that association to assistive technology.
- Open tabs now synchronize sign-in and sign-out through the existing storage
  session. Logout removes browser credentials. The server does not revoke
  previously issued stateless tokens on logout.
- An ordered test run exposed that running Alembic in process disabled existing
  application loggers, obscuring actionable schema failure diagnostics.
  Alembic now preserves existing loggers. No migration was added.

## Authentication and ownership

| Check | Result and method |
| --- | --- |
| Registration and duplicate normalized emails | Passed against PostgreSQL. Concurrent case-equivalent submissions produced one account and one conflict. |
| Malformed email, whitespace-only name, invalid types, role and password length | Passed. Rejected calls created no account. Browser tests confirmed field-level feedback. |
| Name and password compatibility | Passed with a Unicode name containing spaces, a hyphen and apostrophe, and a password exactly 72 UTF-8 bytes long. Removing password whitespace did not authenticate. |
| Login, logout and persisted identity | Passed through real browser requests. The browser suite also covers request locking and reload. |
| Expired, missing and invalid authentication | Covered by backend token tests. A separate browser restart with an expired token was not exercised. |
| Wrong student or administrator scope | Existing backend regression tests cover persisted role enforcement, cross-student workspace and draft access, and stale confirmation tokens. |

Registration retains the existing trimmed, case-insensitive account identity.
Email checks are syntax-only. Existing accounts retain their stored identity
and may still sign in under the previous login contract. Password confirmation
is not part of the existing registration form.

## Track matrix and custom examples

The canonical role catalogue resides in
`backend/app/services/technical_domain_catalog.py`. Three roles share Web
Development, while Data Analytics and Mobile App Development each expose one
role. Predefined stack handling is deterministic. Custom handling uses a
free-text description (1–1,000 characters), known-name and purpose
normalization, an AI proposal, deterministic checks, and independent AI review.
Role minimums determine which technology purposes must be covered. Known
out-of-domain technologies can be rejected before any provider request.
Unfamiliar names can enter review with technology-specific purposes and static
evidence requirements. Ambiguity produces clarification instead of silently
replacing the technology.

| Role | Predefined browser | Custom browser and confirmed technologies | Incompatible browser input | Skill ratings carried through baseline and blueprint | Live career goal | Live valid custom stack |
| --- | --- | --- | --- | --- | --- | --- |
| Frontend Developer | React frontend | HTML, CSS, TypeScript, Angular | Flutter, Dart rejected | 4 at 3/5 | Approved | Clarified HTML, CSS, TypeScript, Vue.js approved and finalized, 5 skills |
| Backend Developer | Python backend | JavaScript, Node.js, Express.js, MongoDB | Flutter, Dart rejected | 4 at 3/5 | Approved | Python, Django, PostgreSQL approved and finalized |
| Full Stack Developer | React and Python | HTML, CSS, TypeScript, Angular, Java, Spring Boot, MySQL | Flutter, Dart rejected | 7 at 3/5 | Approved | React/Express/PostgreSQL proposal required revision due to a parsing defect. Corrected parser verified offline. |
| Data Analyst | Python analytics | R, SQL, tidyverse, ggplot2, SQLite | Flutter, Dart rejected | 5 at 3/5 | Approved in the continuation | Python, pandas, Matplotlib, SQLite and SQL blocked by two HTTP 503 responses |
| Mobile Application Developer | Flutter | JavaScript, React Native | HTML, CSS, Vue.js rejected | 2 at 3/5 | Unrun | Unrun |

The custom examples were submitted as descriptions through the existing
authenticated API. Their AI proposal and independent approval were controlled
fixtures. These deliberately use known assessable technologies. All five
custom inputs differ from the corresponding predefined paths. Existing coherence
tests also cover unfamiliar legitimate technologies, spelling, preserved
explicit selections, multi-purpose prerequisites and provider-response repair.
The incompatible stacks were rejected deterministically at the domain gate.
The three Web Development roles share that gate.

Each accepted custom scope was explicitly confirmed, received ratings for the
actual approved skill IDs, was finalized and read back from PostgreSQL, then
reached baseline eligibility. Refresh and re-login returned the identical
finalized profile for all ten accounts. For each browser-created custom
profile, a separate offline trace used production baseline preparation, start,
submission and handoff with fixture questions. The baseline provider payload
and the actual blueprint context builder agreed on the canonical role, domain,
full normalized technology assignments, skill IDs and self-ratings. Each
blueprint context carried the 20 role slots. No live baseline or blueprint
generation was needed for this trace.

Career-goal approval is persisted against the input digest and gates
eligibility. The approved direction reaches generation through the student's
confirmed role, domain, stack and approved skills, plus measured performance at
blueprint handoff. Baseline deliberately strips account and preference data.
Blueprint consumes the structured Phase 1 handoff, consistent with the
documented Phase 1 completion contract. This supports technical
personalization. Nuances within a goal that are absent from the chosen
technical scope do not affect generation. The raw goal remains outside
downstream prompts.

## Browser and automated verification

The final browser run passed **13 tests** (0 failed). It uses the actual authentication API and disposable PostgreSQL
for registration, error feedback, sign-in, sign-out and profile access. Isolated
onboarding UI cases use mocked endpoints for profile editing, valid and rejected
review flows, stack confirmation, retry, ratings recovery, and finalization
conflicts. App-wide debugging messages and real provider latency were outside
that mocked UI sample. The browser verified logout in a second tab and restored
an authenticated profile in a fresh browser context using saved credentials.
Lint and production build passed with existing lint and chunk-size warnings.
The frontend has no separate unit-test script.

The follow-up matrix passed **5/5 predefined flows, 5/5 custom flows, and 5/5
incompatible custom inputs** using actual browser controls, FastAPI endpoints
and PostgreSQL persistence. Only the provider responses were fixture-backed.
Every flow refreshed and re-logged in on the baseline introduction with no
attempt created. The five custom cases also verified that empty input disabled
validation. One generic browser resource 404 was logged during the first flow
without any failed API response or interruption. Additional invalid-input and
provider-failure UI cases rely on the earlier isolated browser tests.

The earlier focused order-sensitive run reported 126 passed and one logging
capture failure, which led to the Alembic logging correction. The final focused
run of authentication, password, onboarding, stack, and provider tests passed
**127 tests** with no failures, skips or setup errors. The first full
run reported 1,468 passed, 0 failed, 6 skipped and 0 setup errors. That run
preceded addition of the five custom-stack integration cases.
The final full backend suite passed **1,473 tests, with 0 failures, 6 skips
and 0 setup errors**. This is 15 more passes than the P0-03 baseline. The skips
were two opt-in Gemini checks, three workbook checks that require the bundled
runtime, and one browser countdown test that requires a running frontend.

## Live verification and continuation

The initial follow-up authorization cleared automatic review. The opt-in runner used
the configured `gemini-3.5-flash-lite` and fresh isolated PostgreSQL.
**10 of 40 attempts** were sent, with six HTTP 200 responses and four HTTP 503
responses. There were two actual transport retries and no corrective calls.
The Full Stack career goal recovered on its retry. Full Stack custom stack
review exhausted its retry and returned HTTP 503 `PROVIDER_UNAVAILABLE`.
Data Analyst career-goal validation was the third consecutive HTTP 503; the
guard stopped before dispatching its retry in that session.
One Frontend valid-stack candidate returned `requires_revision`; the journal
retained its outcome but did not retain the exact revision feedback.

The continuation reopened the same isolated PostgreSQL cluster. It verified the
three existing career approvals and reused the Frontend and Full Stack
approvals without provider calls. It did not redo the finalized Backend
workflow. The Data Analyst goal was newly approved and replayed with no
additional call. Mobile Application Developer was not reached live.

The Frontend, Backend, Full Stack and Data Analyst incompatible checks in
the live environment all rejected deterministically before Gemini. The
Mobile Application Developer incompatible check passed in the earlier
backend-connected browser run. No provider call was required for these
known out-of-domain technologies.

The provider reported **7,243 tokens** across successful responses (5,838
prompt and 1,405 candidate). Latency ranged from 0.953 to 3.734 seconds,
median 1.781 seconds. The live harness took 31.22 seconds and intentionally
ended on the outage guard.

The continuation used **7 additional attempts** with five HTTP 200 and two HTTP
503 responses, one transport retry, and no provider corrective calls.
The second HTTP 503 was the Data Analyst stack review retry and triggered the
continuation stop condition. No further calls were attempted. Live totals
are **17/40 attempts, 11 HTTP 200 responses, 6 HTTP 503 responses, 3 actual
transport retries and 0 provider corrections**. The clarified Frontend input
was a separately submitted stack, not provider regeneration. Reported token
usage was 9,598 in the continuation and **16,841 cumulatively**. Cumulative
request latency was 0.953–4.406 seconds, median 1.797 seconds across 17 attempts.
**23 attempts remain unused.**

A read-only check of the original disposable cluster found four approved
career goals. Only Frontend and Backend had finalized technical profile
revisions, one each. Full Stack and Data Analyst had zero finalized revisions.
None of the four live accounts had a baseline attempt. The Mobile live
account was not created because the runner stopped first.

### Frontend revision investigation

The original submitted text was `HTML, CSS, TypeScript, Vue.js. Vue components
for a client-side app; no backend.` It is a coherent browser-only stack and
contains the expected markup, styling, browser-language and UI purposes. The
request supplied Web Development and the allowed roles in that domain.
The response from the first session preserved only the outcome. Replaying the
same input returned schema-valid HTTP 200 revision feedback:

> Clarify “no backend”. Enter its exact technology name or describe what it does in your stack.

The backend had interpreted the short architecture constraint as an unfamiliar
technology. The live Full Stack replay exposed the same extraction problem
at a sentence boundary: it asked to clarify “PostgreSQL. React UI”.
These were deterministic interpretation errors following schema-valid
provider responses, not evidence of incompatible technologies.

The Frontend student was blocked from finalization until revalidation. The
student kept the original four technologies and rewrote the explanation as
`HTML, CSS, TypeScript, Vue.js; use Vue components with TypeScript for accessible
browser interfaces, HTML for page structure and CSS for responsive styling.`
Gemini proposed and independently approved that stack. The profile finalized
with five rated skills, was read back unchanged, and became eligible to
prepare baseline. The two-response corrected workflow was verified before the
parser patch. The targeted browser fixture test passed for revision feedback,
input preservation and explicit confirmation. No live browser replay of the
original rejection was performed.

The focused stack suite passed 29 tests, with three PostgreSQL-dependent
cases skipped in the database-independent invocation. The targeted Playwright
revision flow passed one test. The ten completed browser traversals were not
rerun. The final full backend suite on fresh disposable PostgreSQL finished
with **1,475 passed, 0 failed, 6 skipped, and 0 setup errors** in 288.92 seconds.
This adds two passes to the previous baseline. The six skip reasons remained
the same.

The parser now recognizes sentence boundaries without splitting dotted names
such as Node.js and Vue.js. It separates a standalone architecture omission
from an explicit technology and recognizes known technologies in short UI/API
purpose labels. Purpose compatibility and independent semantic review still
apply. Regression tests cover both original inputs and preserve unfamiliar
explicit names. The corrected parser was not sent back to Gemini after the
provider-outage stop.

## Acceptance checklist

| Criterion | Status |
| --- | --- |
| Register, log in, log out, reopen and read persisted profile | Verified through browser and database tests |
| Reject malformed email and whitespace-only names with field feedback | Verified |
| Validate goal, domain/role, stack and ratings | Verified offline in all five roles. Four live goals and two live custom finalizations succeeded. |
| Accept and reject custom stack inputs | Verified offline in all five roles |
| Enforce student, administrator and workspace scope | Verified through existing backend tests |
| Restore the authoritative stage after refresh or sign-in | Verified in all ten backend-connected browser flows |
| Verify downstream personalization | Canonical context verified for all five custom stacks, offline |
| Complete one uninterrupted live all-track onboarding run | Incomplete after provider outage |

## Files and integrity

- `backend/app/api/routes/auth.py`, `backend/app/services/auth_service.py`
  and `backend/app/core/passwords.py` implement the registration boundary.
- `frontend/src/components/Authentication.jsx` and
  `frontend/src/context/AuthContext.jsx` expose field errors and restore
  the existing session consistently across tabs.
- `backend/alembic/env.py` preserves active loggers when migrations run in process.
- `backend/tests/test_p004_authentication.py`,
  `backend/tests/test_p004_custom_onboarding.py` and
  `frontend/tests/e2e/authentication.spec.js` provide automated coverage.
  `backend/tests/p004_live_check.py` is the opt-in live harness.
- The first follow-up added `frontend/tests/p004-browser.mjs`,
  `frontend/tests/p004-context.py` and the sanitized
  `p004_live_requests.jsonl` journal. No production source or backend-suite test
  changed in that follow-up.
- The continuation added `frontend/tests/p004-live-resume.py` and a separate
  `p004_live_resume_requests.jsonl` journal. It corrected
  `backend/app/services/stack_first_review.py` and added two regressions in
  `backend/tests/test_custom_stack_coherence.py`.

Branch `latest_version`. Existing P0 changes were preserved. No commits,
pushes, schema changes or development database writes were performed. Local
verification exclusively used disposable databases and synthetic profiles.
`pip check` reported no conflicts, and Alembic reports one head
(`merge_workplace_comms_001`).

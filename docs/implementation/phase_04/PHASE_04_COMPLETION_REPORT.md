# Phase 4 · Virtual workplace simulation

## Verdict

**Controlled workplace acceptance passed. Live acceptance remains partial.** The real React, API and disposable PostgreSQL browser journey covered team chat, event delivery, acknowledgement, a submitted technical change, resolution and publication of an accepted artifact version. Five-role PostgreSQL integration and the full backend suite passed. In live testing, Gemini accepted all 20 requests, but several structured responses did not meet the application contract. The harness stopped at the request limit.

## Implementation

- `internship_workplace_chat.py` provides the Manager, Technical Lead, Quality Reviewer and Peer Teammate. Chat uses role and workspace context, relevant artifacts and cross-agent history. The backend reserves one request per student, enforces a shared ten-message allowance per core slot, and records completed refusals and recoverable provider failures separately. An event response does not draw from chat allowance.
- `internship_workplace_events.py` plans three light and three substantial opportunities over four sprints. It verifies eligibility, reference scope and workload and can skip unsuitable opportunities. Adaptive task generation can return a separate event proposal. Substantial events require a separate manager verdict before delivery. Task publication commits independently. Read and explicit prepare paths support recovery without background AI chatter.
- `internship_workplace_responses.py` stores immutable written, document and ZIP evidence, acknowledgement and qualitative evaluations. It reuses the Phase 3 document and secure ZIP evidence validators. Technical changes target a current accepted artifact, preserve core-task specifications and scores, and publish an artifact version with event and response provenance. Existing task dependency snapshots remain pinned.
- The sprint gate in `internship_progression.py` waits for fully approved core tasks and resolved or validly cancelled workplace responsibilities. Ordinary core-task progression continues while required events are pending. The existing authoritative sprint review boundary remains in place.
- `internship_workplace_handoff.py` exposes Phase 5 observations, event and response history, conversation context, coverage and exclusion reasons. The five workplace dimensions are available for evidence. There are no workplace scores or satisfaction values. Trusted timing inputs accept cumulative actionable time from Phase 7. Lateness remains unknown without that data. Reactive manager enquiries require authoritative missed responsibilities or an overrun input.
- `internship_workplace.py` adds authenticated workplace endpoints for chat, inbox, event preparation and retry, acknowledgement, response history, text/ZIP submission and evaluation. `InternshipWorkplace.jsx` adds the accessible team and inbox views under `/internships`.

Final migration head is **`phase4_workplace_001`**, following `phase3_submissions_001`. The migration adds the agent catalogue, chat operations, event schedules, response versions and workplace evidence plus event and response links on accepted artifact versions. Clean and historical migration tests passed. No application database migration was run.

## Controlled verification

- **696 backend tests passed** in the full suite. The focused workplace and Phase 3 run passed **18 tests** before the final concurrency and distribution assertions, which were included in the full suite.
- **38 frontend unit tests** and **2 Edge tests** passed. The affected end-to-end Edge journey passed again after the final lifecycle controls changed. The production build passed with the existing bundle-size warning.
- Frontend Developer covered cross-agent allowance, simultaneous chat reservations, counted refusal, 401 recovery, late acknowledgement, a separately verified technical change, concurrent response evaluation, immutability of core evaluation and dependency pins, and the blocked-then-released sprint review gate.
- Backend Developer exercised informational event delivery. Full Stack Developer and Mobile Application Developer exercised agent guidance and acknowledgement. Data Analyst exercised a written response that required revision and then resolved. Every role loaded the persisted four-agent catalogue and a new core slot received its own allowance.
- The real browser used controlled AI responses and a shortened fixture schedule that placed both event categories in one sprint. PostgreSQL integration verified the production schedule separately. The browser covered only one role. A complete multi-sprint browser journey, every event-type combination, and timing during real pauses remain unverified.

Commands used with the existing virtual environment and disposable PostgreSQL.

```powershell
$env:PHASE16_TEST_DATABASE_URL='postgresql+psycopg://phase16@127.0.0.1:56434/aiwse_phase16_test'
$env:PHASE15_TEST_DATABASE_URL='postgresql+psycopg://phase15@127.0.0.1:56434/aiwse_phase15_upgrade_test'
$env:GEMINI_API_KEY=''
Push-Location backend
..\.venv\Scripts\python.exe -m pytest tests/test_internship_workplace.py tests/test_internship_submissions.py -q --tb=short
..\.venv\Scripts\python.exe -m pytest tests -q --tb=short
Pop-Location
Push-Location frontend
npm run build
$tests=@(rg --files src -g '*.test.js')
node --test @tests
$env:M1_BASE_URL='http://127.0.0.1:56435'
npx playwright test -c playwright.module1.config.js
Pop-Location
```

The browser used the fixture API at `58016` and Vite at `56435`. The API and request sessions used disposable PostgreSQL. The initial in-process live harness also started the existing application scheduler under normal settings. Later browser and live runs configured the entire application to use the disposable endpoint. No claim is made about scheduler isolation in the initial run.

## Live Gemini results

The unchanged `gemini-3.5-flash-lite` key authenticated. Across **20 actual calls**, including corrections, all provider responses were HTTP 200. Reported total token usage was **94,931**. Measured request latency ranged from **0.81 to 13.04 seconds**. No quota, authentication or overload stop was observed. The hard cap ended testing.

- Baseline was generated and independently verified in four calls. The blueprint and first task each passed generation and independent verification in two calls.
- The initial multi-file ZIP assessment and a standalone document assessment exhausted their validation attempts without canonical results. A standalone check at the end correctly identified the known off-by-one defect and marked the criterion unmet. A separate meaningful-revision response passed the production evaluator contract.
- Workplace chat returned validated guidance. The standalone event proposal and workplace response assessment failed structured validation. The prompt now asks for an explicit null event in its JSON envelope and verbatim single-line evidence excerpts. There was no remaining budget to confirm those prompt changes live.
- The combined adaptive task request produced a task that passed independent verification and retained Beginner difficulty. The preceding accepted evaluation used controlled evidence seeded on the live-generated workspace. The combined output supplied no publishable event candidate. A separate manager request approved a grounded synthetic substantial event. Live combined event delivery and live workplace response publication remain open.

## Working tree and handoff

The working tree started with existing Phase 1–3 changes. Phase 4 adds one migration, workplace model and schema, API and services, the React panel, targeted fixtures and this report. Branch `multi-agent-system` remains at `05f29dc63aec6d8bb8c5f169cc1ccaabb7c2cd59`. No commit, push, credential, model or billing change was made.

Phase 5 can consume `workplace_handoff` only after checking the existing sprint and task gates. It should use observed, non-excluded evidence and treat missing coverage as insufficient evidence. Phase 7 must supply the production clock, provider-delay exclusions and overrun decisions before authoritative lateness or proactive accountability can be fully exercised.

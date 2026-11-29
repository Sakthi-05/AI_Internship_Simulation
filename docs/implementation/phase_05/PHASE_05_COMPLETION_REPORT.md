# Phase 5 · Sprint review and technical defence

## Verdict

The controlled Phase 5 workflow passed for all five roles. A full Frontend Developer journey processed twenty core tasks, twenty defence questions and four canonical reviews in disposable PostgreSQL. The browser completed Sprint 1 review and confirmed Sprint 2 activation. **Live acceptance remains partial.** Live question generation published a valid question set. The live combined assessment failed validation and Sprint 2 stayed locked.

## Prerequisites

- The compact Gemini schema produced a validated `APPROVED` multi-file ZIP result. This live probe used synthetic evidence and stopped at validation. Controlled PostgreSQL tests verified canonical submission, evaluation, artifact and workplace event publication.
- Live adaptive task generation and its independent task verifier passed twice. A proposed substantial event failed the deterministic action-policy check in the first probe. With a more explicit action-policy prompt, the second probe produced a candidate, but the stage cap was reached before independent manager verification. Live event publication remains unverified.
- The existing structured-output regression and Phase 3/4 controlled integration tests passed. No unsuccessful live evaluation or event was promoted to canonical state.

## Defence and assessment

- `internship_defence_evidence.py` freezes five accepted task specifications, submissions, revisions, correctness results, dependency pins and artifacts, together with the workplace handoff, exclusions and timing availability. Missing accepted submissions or pending required evaluations block preparation.
- `internship_defence.py` persists one leased defence per sprint, starts a 30-minute server deadline on explicit request, serializes optimistic answer saves, freezes early or expired answers, and retries the same snapshot after provider failure. The existing deadline scheduler also finalizes expired attempts. Private question rubrics are excluded from the student response. Existing sprint-review state blocks workplace AI chat.
- `internship_defence_ai.py` validates question count, unique text, task references, findings, reference scope, score ranges, null unassessed scores, manager timing and macro adaptation bounds. The combined request keeps defence performance, technical and workplace competencies, cumulative assessment and categorical satisfaction separate. Coverage and Sprint 3 recommendations are persisted, with corroboration gaps kept for Phase 6. Learning observations are retained by dimension across reviews.
- The approved assessment and next-sprint unlock commit together through the existing progression service. Sprint 4 finishes in the existing final-report boundary without completing the internship. Macro plans feed JIT context and affect first-task difficulty through the existing one-level progression guard.
- The new route family is `/api/internships-v2/workspaces/{workspace_id}/sprints/{sprint}/defence`. `InternshipDefence.jsx` provides instructions, start, countdown, navigation, autosave, submission, retry, read-only accepted work and assessment results. The migration head is **`phase5_defence_001`**, after `phase4_workplace_001`.

## Verification

- Full backend regression **704 passed**. After the final targeted changes, **8 focused tests and one additional validator test** passed.
- The initial focused run covered defence, submissions, workplace events and structured outputs and passed **27 tests**.
- **38 frontend unit tests**, **2 Edge tests** and the production build passed. The final frontend build also passed after adding in-flight defence polling.
- Each role completed an authenticated canonical first review. The four-sprint scenario covered approval progression, repeat start and evaluation, stale writes, expiry, provider authentication failure recovery, null competencies and the Sprint 4 boundary. The browser used controlled provider responses with real React, HTTP and disposable PostgreSQL. The controlled competency fixture exercises insufficient scores across scopes. A broad quality assessment of model scoring and a browser journey for every role remain open.

Representative commands, run using disposable loopback PostgreSQL and the repository virtual environment.

```powershell
$env:PHASE16_TEST_DATABASE_URL='postgresql+psycopg://phase16@127.0.0.1:56436/aiwse_phase16_test'
$env:PHASE15_TEST_DATABASE_URL='postgresql+psycopg://phase15@127.0.0.1:56436/aiwse_phase15_upgrade_test'
$env:GEMINI_API_KEY=''
Push-Location backend
..\.venv\Scripts\python.exe -m pytest tests -q --tb=line
..\.venv\Scripts\python.exe -m pytest tests/test_internship_defence.py tests/test_workplace_structured_output.py -q --tb=line
Pop-Location
Push-Location frontend
npm run build
$tests=@(rg --files src -g '*.test.js')
node --test @tests
$env:M1_BASE_URL='http://127.0.0.1:56437'
npx playwright test -c playwright.module1.config.js
Pop-Location
```

## Live Gemini

The unchanged `gemini-3.5-flash-lite` credential returned HTTP 200 for **14 actual requests**, below the cap of 16. Gemini reported **27,449 output tokens** across responses. The two initial question requests logged 3.21 and 3.14 seconds at the transport. A complete per-call latency series was not retained. Live prerequisite probes used no database sessions. Live defence API checks used disposable PostgreSQL, no application lifespan startup and no scheduled jobs.

- **7 prerequisite calls** validated ZIP evaluation and exercised adaptive generation and independent task verification. No live independent substantial-event verification completed.
- **3 defence-generation calls** included two rejected grounding outputs. A task-position schema binding the exact references then published the question set in the same persisted defence.
- **4 combined-assessment calls** used one strong synthetic answer based on the fixture rubric, one weak answer and three unanswered questions. The first run exhausted validation on unsupported satisfaction evidence. The retry against unchanged frozen answers exhausted schema validation. No live competency, satisfaction, adaptation or canonical review result was published. The next sprint remained locked in the live workspace.

## Handoff and working tree

Phase 6 can consume the reviewed sprint rows, separate performance and competency records, accepted artifacts and unresolved coverage gaps. Live structured assessment and live event verification remain the critical open acceptance checks. The implementation supplies evidence references and coverage recommendations. It does not establish external authorship or the validity of scoring beyond the observed scenarios.

Branch `multi-agent-system` remains at `05f29dc63aec6d8bb8c5f169cc1ccaabb7c2cd59`. Existing uncommitted Phase 1–4.1 changes were preserved. No commit, push, credential change or application database migration was made. The disposable PostgreSQL instance was removed after verification.

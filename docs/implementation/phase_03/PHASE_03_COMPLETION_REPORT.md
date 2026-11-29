# Phase 3 · Task evaluation and adaptive intelligence

## Verdict

Phase 3 passed controlled workflow acceptance for all five roles. The full backend suite passed **690 tests**. Both Edge tests passed, including a real React, API and PostgreSQL journey through first submission, changes requested, meaningful revision, approval, accepted artifact publication and a separately verified adaptive task. All **38** frontend unit tests and the production build passed. Live provider acceptance remains open because Gemini rejected the existing credential with HTTP 401. No credential was changed.

## Implementation

- `internship_submission_evidence.py` validates text and ZIP content in memory. It enforces compressed, decompressed, per-file, file-count and character limits, rejects unsafe archive entries and common credential patterns, and stores normalized paths, sizes and hashes. The system inspects static evidence and never extracts files onto disk or runs submitted code. The ZIP path retains the submitted UTF-8 file snapshots and manifest. It does not retain a duplicate archive blob.
- `internship_submissions.py` saves document drafts using optimistic revisions. Confirmed evidence is immutable and bound to the assigned specification. PostgreSQL and the student write lock serialize submission, evaluation and artifact publication. The backend rejects duplicates and enforces the 1, 3, 5 and 10 minute cooldown bands. Failed provider operations retry the same version without counting as additional revision attempts.
- `internship_evaluator.py` evaluates relevance, revision substance and technical correctness together. It validates complete original criteria, exact evidence excerpts and eligible artifact references. Approval follows mandatory and improvement criterion status, independently of the score. Relevant incorrect evidence receives a score. Unrelated or superficial evidence receives feedback without a score.
- An operation reserves a bounded lease, commits, calls Gemini outside the transaction and revalidates authority before publication. Successful evaluation, progression and accepted artifact publication commit together. Repeated successful evaluations return the canonical result. Paused work and superseded specifications cannot publish stale results. Correction evidence remains accessible as history and is excluded from later authority.
- Phase 2's accepted artifact registry, versioning, dependencies and sprint gates remain authoritative. Conditional approval allows progression while the original task retains its deferred improvement. A failed revision preserves previously accepted artifacts and assigned dependency pins. Initial, latest, first accepted and final accepted correctness remain separate.
- `internship_task_generation.py` proposes adaptation and the next task together where Phase 3 practical evidence is available. The backend validates the at-most-one-level transition and task duration. A separate Gemini operation independently verifies the task and adaptation. The published decision names its evidence and stays with the immutable task specification. An unsuccessful next-task operation does not reevaluate accepted work.
- The workflow records evidence for criterion, skill and competency opportunities via the bound task specification, submission and evaluation. It does not calculate cumulative competencies. Phase 4 can consume the existing workspace, accepted artifact registry, evaluation history and progression states. Workplace events, production sprint reviews and final reports remain outside Phase 3.

## Schema and API

Final Alembic head is `phase3_submissions_001`, following `phase2_task_corrections_001`. It adds `internship_submission_drafts`, `internship_submissions`, `internship_evaluations` and an adaptation field on `internship_task_specs`. PostgreSQL tests exercised a clean upgrade and a historical upgrade and downgrade while retaining legacy records. The production database was not migrated.

The additions to `/api/internships-v2` are authenticated and workspace scoped. `GET /workspaces/{id}/submitted-tasks` lists accessible historical and deferred task entries. Below `/workspaces/{id}/task/{task_id}`, `GET /submissions` returns the draft and version history. `PUT /draft` saves document edits. `POST /submissions/document` and `POST /submissions/zip` confirm a version. `POST /submissions/{submission_id}/evaluate` evaluates it or retries explicitly with `retry=true`.

`Internships.jsx` and `InternshipSubmission.jsx` provide the document editor, autosave, ZIP upload, confirmation, cooldown, retry, criteria feedback, history, deferred improvement access and adaptation explanation. The browser fixture shortens cooldown for the browser journey. The real schedule and enforcement were verified separately against PostgreSQL.

## Verification

- Frontend Developer exercised simultaneous same-request ZIP confirmation, provider 401 recovery, high-score changes requested, unrelated and superficial revisions, accepted artifact publication, rejected difficulty jumps and failed independent next-task verification followed by retry.
- Backend Developer exercised fabricated evidence rejection, concurrent evaluation retry, canonical publication and a one-level difficulty decrease.
- Full Stack Developer exercised specification correction, historical evidence exclusion and unchanged next-task difficulty.
- Data Analyst exercised draft recovery, stale write rejection, conditional approval, a failed revision retaining accepted artifacts, deferred improvement resolution and immutable dependency pins.
- Mobile Application Developer exercised an evaluation racing a pause, recoverable publication and the Advanced-to-Expert transition.
- All three previously failing legacy focus tests passed after correcting the test double to model the existing locking queries. The legacy production generator remained unchanged.
- The archive tests covered path traversal, secret files and content, build folders, nested archives, excessive per-file size and excessive extracted text. Secret recognition uses deterministic patterns and has not been externally validated. Live technical correctness and adaptation quality remain unverified.

Commands were run with the existing virtual environment and disposable loopback PostgreSQL. The primary backend command ran from `backend`, and frontend commands ran from `frontend`.

```powershell
$env:PHASE16_TEST_DATABASE_URL='postgresql+psycopg://phase16@127.0.0.1:56431/aiwse_phase16_test'
$env:PHASE15_TEST_DATABASE_URL='postgresql+psycopg://phase15@127.0.0.1:56431/aiwse_phase15_upgrade_test'
$env:GEMINI_API_KEY=''
..\.venv\Scripts\python.exe -m pytest tests/test_internship_submissions.py -q --tb=short
..\.venv\Scripts\python.exe -m pytest tests -q --tb=short

npm run build
$tests=@(rg --files src -g '*.test.js')
node --test @tests
$env:M1_BASE_URL='http://127.0.0.1:56432'
npx playwright test -c playwright.module1.config.js
```

The focused Phase 3 suite passed 13 tests. Edge used `backend/tests/phase1_browser_server.py` on port 58016 with disposable PostgreSQL. The Vite server on port 56432 used `VITE_API_BASE_URL=http://127.0.0.1:58016`. The build emitted the existing large-chunk warning.

One bounded live Gemini request used synthetic input and the existing configured credential. Authentication returned HTTP 401. No further live evaluation or adaptive generation requests were attempted.

## Working tree

The starting tree contained uncommitted Phase 1 and Phase 2 work. The short Git status showed 98 entries at the start and 107 at the finish. Branch `multi-agent-system` remained at `05f29dc63aec6d8bb8c5f169cc1ccaabb7c2cd59`. Phase 3 adds submission/evaluation services and endpoints, a migration and model, adaptive task integration, the frontend submission component, fixture repairs and verification tests. No commit, push, credential modification or application-database migration was made.

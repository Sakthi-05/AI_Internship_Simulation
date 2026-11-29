# Phase 8 completion report

## Verdict

**Conditionally accepted.** The five controlled role journeys, migration tests, browser checks and deadline restart smoke passed. The live assessment pilot missed its provisional accuracy targets, and native synthesis failed the stricter cross-sprint evidence contract on both runs. The controlled workflow still published a complete canonical report and downloadable PDF.

## Targeted changes

- Migration head `phase8_telemetry_001` adds pre-workspace reference IDs and canonical publication timestamps. Baseline and blueprint generation now correlate provider and verifier attempts to the existing leases and assessment or candidate. Publication is stamped in the canonical transaction. Prior telemetry rows remain valid and previously published assessments and reports keep their stored contents.
- The evaluator now explicitly distinguishes missing improvement evidence from a pass, and unrelated material from a scored incorrect attempt. The final synthesis contract checks named sprint references and requires a distinct observable success check for each recommendation. Existing final reports remain readable. The report and defence views use human-readable competency names for new and current explanations.
- The synthetic demo uses a controlled reservations project with role-specific deliverables, varied scores, a retained initial failure and meaningful revision, virtual workplace interactions, timing records and one canonical PDF.

## Deterministic integration and reliability

- `python -m pytest tests -q --tb=short --disable-warnings` in `backend` passed **720 tests** against separate disposable assessment and migration databases. It included clean and historical migration tests and complete controlled Frontend Developer, Backend Developer, Full Stack Developer, Data Analyst and Mobile App Developer journeys. Each role completed 20 approved core tasks, four reviews, 20 defence questions and one owner-only final report. Independent verification, ZIP and document submissions, meaningful revision, workplace technical changes, artefact ownership and lifecycle transitions were exercised across the relevant controlled suites.
- The latest focused workplace and Phase 8 security/telemetry run passed **8 tests**. Focused runs covered early request correlation, verified publication, synthesis/PDF recovery and protected routes. The regression suite covered stale writes, duplicate and concurrent publication, cross-student access, archive and secret containment, failed evaluation recovery and pause/resume with an in-flight result. Phase 8 added invalid, expired, altered and persisted-role-mismatch token checks. Dedicated penetration testing and exhaustive prompt-injection or SQL-injection experiments were outside the measured coverage.
- After a real isolated Uvicorn process restart, APScheduler ran the production deadline function. The synthetic defence transitioned from `started` with an expired deadline to `submitted`, and its stored finalization time equaled its deadline. No student request caused the transition.
- `node --test` over source test files passed **38 tests**. `npm run build` passed and reported the existing bundle-size advisory. Playwright Edge used real React, HTTP and PostgreSQL to open completed history, show named competencies and the success check, verify the PDF byte-for-byte, check read-only timing controls and deny student admin access.

## Live and human-review status

Exactly **20 actual Gemini requests** ran, all HTTP 200. Two live task candidates passed independent verification. The initial six-case evaluation pilot achieved **4/6** exact outcome agreement and **13-point MAE**. Both targeted disagreements matched their provisional outcome labels after prompt clarification. Two synthesis runs, four requests total, failed closed on cross-sprint grounding. Those failures were retained with sanitized observations. No scores were regenerated in actual application records. [Experimental results](EXPERIMENTAL_RESULTS.md)

The live quality work is a pilot. There was no independent human reference panel, 50-case task sample, or fresh all-role live defence, workplace or adaptation quality matrix. The constraint, consistency and timing observations describe the tested synthetic cases. Direct remediation is to reproduce the failed synthesis against the same controlled fixture using the synthesis-only command, review the retained claims against the supplied excerpts and obtain independent human judgments before treating the accuracy targets as acceptance evidence.

## Demonstration and deployment

The demonstration setup, commands and presentation order are consolidated in the [demonstration guide](DEMONSTRATION_GUIDE.md). All 14 PDF pages were rendered and visually inspected. Its bytes, 20 tasks, four separate defence scores, final competency scores, three resolved events, one pause and one extension were checked against canonical records. Production remains subject to trusted HTTPS termination, restricted database access, runtime secrets, gateway rate limits and tested backups. Legacy simulation telemetry and password-reset expansion were outside Phase 8 scope. A process kill before the provider observation scope exits can still prevent telemetry from being written.

## Git and isolation

Branch `multi-agent-system` remains at `05f29dc`. Final status showed 36 modified tracked files and 126 untracked entries across the working tree, including earlier phases. `git diff --check` passed. Nothing was staged, committed or pushed. Tests and demo writes used disposable loopback PostgreSQL with the ordinary scheduler jobs disabled. The separate restart smoke enabled only deadline reconciliation. The cluster and temporary browser credentials were removed. Application data, credentials, model and billing were preserved.

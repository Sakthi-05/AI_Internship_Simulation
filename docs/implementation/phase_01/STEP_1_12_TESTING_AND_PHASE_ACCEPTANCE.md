# Step 1.12 · Testing and phase acceptance

## Objective and environment

Verify the Phase 1 journey against the existing Step 1.1–1.6 contracts and new allocation, generation, lifecycle, scoring and React interfaces. Reviewed pytest fixtures, PostgreSQL-specific migrations, the Node test runner and Playwright configuration. The source and disposable database migration head is `phase1_persistence_001`. No new migration was necessary. No application database was changed.

## Files and actual results

- `backend/tests/test_phase1_baseline_e2e.py` verifies five authenticated roles against PostgreSQL and controlled AI, plus generation retry, interruption recovery, a competing prepare/cancel and concurrent autosaves.
- `backend/tests/phase1_browser_server.py` is a disposable-DB-only test runner. It provides a deterministic failure on the first mocked generation operation and a verified fixture thereafter.
- `frontend/tests/e2e/module1-registration.spec.js` exercises the browser journey. The Playwright config now writes transient results outside the repository.
- Backend Phase 1 suite **393 passed**. Separate registration and legacy assessment snapshot suites **6 passed**. Frontend Node suite **38 passed**. Vite production build passed. Edge browser acceptance **1 passed**.
- PostgreSQL clean migration, populated upgrade with legacy duplicates, guarded downgrade, and reapply were exercised by the existing migration regression tests. Those databases and all browser/onboarding test records were disposable.

## Scenario evidence

| Scenario | Verified observation |
|---|---|
| All five roles | Finalized technical profiles, generated and independently verified fixture sets of 24, explicit start, saved answers, initial difficulty and Phase 2 read-only handoff. |
| Beginner | Frontend fixture accepted rating 1 for required technologies. Saved one correct answer, then expiry preserved it and scored 23 unanswered as zero. |
| Intermediate | Backend fixture met 7/4/1 complexity thresholds. |
| Advanced | Full Stack, Data Analyst and Mobile fixtures met all complexity and weighted requirements. |
| Familiarity and willingness | Deterministic template regression distinguishes rated, missing, willing-to-learn and unwanted dependencies. A rating of 1 remains eligible. |
| Custom and incompatible stacks | Mocked contextual Django flow, deterministic rejection before provider call, stale confirmation and recoverable provider responses. |
| Additional skill | Alias and duplicate resolution, explicit optional scope, capacity failure and exclusion run in the existing Step 1.6 suite. |
| Historical compatibility | Legacy completion/snapshot regression passes. All unfinished legacy records in the transition test are explicitly acknowledged and retained. |
| Browser | Desktop registration and onboarding, failure/retry, explicit start and autosave, refresh with saved state, early submission and mobile review. |

## Security, reliability and limitations

Missing and expired authentication, cross-student access, removed dev tokens, protected fields, stale and conflicting edits, answer cutoff and hidden keys were tested. A competing generation request reused the active attempt, cancellation prevented stale publication, and competing first saves produced one successful write and one stale write. Interrupted scoring resumed from a frozen submission. There is no exactly-once provider claim.

The available application settings contained no Gemini key, so no live smoke test or live question quality measurement occurred. Fixture questions establish structure, binding and withholding, not domain accuracy. Real-process restart recovery and browser-specific network-failure branches were not separately automated. The Playwright fixture intentionally used the curated frontend template rather than exercising every role in the browser.

The warnings are from pytest-asyncio's unset future fixture scope, Starlette's multipart import, AnyIO's deprecated BlockingPortal alias, python-jose's use of UTC datetime internals, Node color settings and the Vite chunk-size advisory. Existing package versions were retained. No acceptance test failed in the final runs.

**Verdict:** implementation and controlled acceptance passed. Deployment and live Gemini question quality remain conditional on a configured provider and a successful controlled live smoke test.

The [consolidated report](PHASE_01_COMPLETION_REPORT.md) provides exact commands, endpoint and security inventories, screenshots and the Phase 2 handoff.

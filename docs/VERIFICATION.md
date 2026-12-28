# Verification

## Reproduce offline

Use the root [pytest configuration](../pytest.ini) and a dedicated PostgreSQL cluster. The root fixture creates and removes test tables. Set `TEST_DATABASE_URL` and `DATABASE_URL` to the same guarded test target, such as aiwse_chunk10_test on loopback. Configure separate disposable Phase 1.5 migration and Phase 1.6 integration targets to run their PostgreSQL tests. Their required database names, roles and non-default-port guards are defined in the [migration tests](../backend/tests/test_phase1_persistence.py) and [onboarding tests](../backend/tests/test_technical_onboarding.py). Keep `GEMINI_API_KEY` empty, `LIVE_INTERNSHIP_GEMINI=0`, and block external HTTP for the run. Never point tests at `ai_internship` or `ai_internship_demo`.

```powershell
python -m pytest -q tests backend/tests
npm --prefix frontend run build
```

The explicit pytest ordering initializes the root legacy schema before backend tests that use it. Run browser checks using [the Playwright configuration](../frontend/playwright.module1.config.js), a separate frontend and mocked API routes or an isolated application test database.

## Observed results

| Scope | Result and boundary |
|---|---|
| Full offline reliability regression | 1,512 passed, 0 failed, 6 skipped on isolated PostgreSQL. The skips were two live-provider checks, three bundled-runtime workbook checks and one opt-in browser countdown. This run predates the later focused workplace and Mission Control changes. |
| Later workplace verification | 18 PostgreSQL tests and two mocked browser checks passed. Informational delivery, acknowledgement, response revision and sprint gate behaviour were exercised. |
| Later Mission Control verification | Seven PostgreSQL tests and two mocked browser checks passed. The production build passed with a large-bundle warning. Read-only checks covered the current Full Stack example and representative checkpoints. |
| Demo and recovery | Five checkpoints per role passed the guarded fixture verification and idempotent consolidation. The final consolidated backup at that time restored 33 accounts and six PDF hashes. The later read-only audit found 34 accounts and seven stored PDFs in the active database. Those counts describe different snapshots. |
| Live evidence | Prior scoped tests verified selected baselines and internship operations, including a reviewed requirement-change proposal and selected Defence publications. The recorded integrated A2 attempt was blocked during evaluation. The Phase 5B corpus review was independent AI-assisted verification. |

## Remaining checks

Repeat the full offline suite and focused browser checks for the final release tree. Demonstrate a live run on disposable records only when authorized and quota permits. Verify legacy suspension enforcement and WebSocket handling before public deployment, and verify scheduler isolation if multiple workers are used. The current reports demonstrate persisted outcomes and synthetic workflow coverage. They do not establish a complete fresh live run across every career track.

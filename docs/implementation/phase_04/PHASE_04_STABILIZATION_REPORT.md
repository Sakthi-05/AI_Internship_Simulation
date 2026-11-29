# Phase 4.1 · Live AI stabilization

**Verdict.** The final live document defect evaluation passed the production validator with `CHANGES_REQUESTED`. The final workplace response passed with `ACCEPTED` and one exact evidence observation. Multi-file ZIP and combined adaptive task/event acceptance remain open.

## Failure diagnostics and changes

- Both initial technical evaluation probes failed the revision-context check. The model returned a non-null `meaningful_revision` for first submissions. The first workplace response failed the same way. All three candidates stopped normally. Their response lengths were below the output limit.
- The affected requests previously used JSON MIME mode with schema text in the prompt. They now opt into native `responseJsonSchema`. The request requires JSON null for first submissions and a Boolean for revisions. The full native schemas for the two technical evaluations and the combined task/event request returned HTTP 400. This run established rejection of the full schemas and acceptance of the compact document grammar. It did not isolate the exact Gemini schema keyword or complexity threshold responsible. The compact wire grammar preserves types, required fields and enums. Pydantic and domain validators still enforce the full contract locally. [Gemini generateContent reference](https://aistudio.google.com/api-reference/generate-content)
- The explicit-null standalone event prompt produced a valid object with `event: null`. The combined contract now requires an explicitly nullable, typed `EventProposal` field on the wire. Task publication retains its separate verification and recovery path. No live event candidate was published.
- The verbatim-excerpt instruction was already present. The intermediate workplace response still failed the exact evidence-reference check. The final request constrained evidence paths to the submitted file names and passed exact matching. Path and excerpt failures now have distinct diagnostic codes. Technical evaluation retries receive the sanitized validation issue. Native responses reaching `MAX_TOKENS` now fail closed.
- The changes are limited to the Gemini transport, structured-response helpers, technical evaluator, workplace AI and response services, and the combined task generator. Evidence checks, backend approval rules, independent verification and canonical publication logic are unchanged.

## Verification

Exactly **10 actual Gemini requests** were made using the configured `gemini-3.5-flash-lite`: three diagnostic requests, five with the initial native schemas, and two with the final compact schema. Seven returned HTTP 200 and three returned HTTP 400. The final document fixture correctly identified the nonzero accumulator for empty input. The workplace response passed all production checks. These were validator-accepted synthetic outputs. The harness did not publish records.

The multi-file ZIP and combined task/event request were not rerun live with the compact grammar. Independent live task and event verification did not run in this cycle. No further calls were made once the cap was reached.

The focused backend suite passed **16 tests**, covering the native envelope, truncation rejection, explicit null and revision types, exact evidence checks, existing baseline generation and workplace distribution.

```powershell
$env:DATABASE_URL='sqlite:///:memory:'
$env:GEMINI_API_KEY=''
..\.venv\Scripts\python.exe -m pytest tests/test_workplace_structured_output.py tests/test_baseline_generation.py tests/test_internship_workplace.py::test_production_distribution_targets_three_light_and_three_substantial -q --tb=short
```

Live checks ran from `backend` with an in-memory database override, no database sessions, no application-server import and no scheduler. No credentials, model, billing or application data changed. No commits or pushes were made.

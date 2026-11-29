# Step 2.10 · Independent task verification

## Objective

Require a separate structured verdict before detailed task assignment.

## Existing source inspected

Existing Gemini JSON transport, task schema and structured blueprint verdict shape.

## Implementation and design decisions

Validate exact references, duration, requirements and mandatory criteria before making a separate request. Require positive results for all fifteen named criteria. One initial cycle and at most two correction cycles. Persist attempt metadata and the approved private review.

## Files

`internship_task_generation.py`, `internship_tasks.py`, `ai_service.py`, task schema and controlled integration tests.

## Tests and observed results

Five two-request successful task assignments and one authentication-failure recovery ran under PostgreSQL. The orchestrator uses native system instructions and bypasses provider response caching for versioned workflows.

## Limitations and deferred behavior

Live verification and live generated task quality remain blocked by authentication. Token and per-call latency data are available only at the transport observation level where emitted.

## Acceptance checklist

- [x] Require a separate structured verdict before detailed task assignment.
- [x] Record the implementation boundary and observed evidence.
- See the consolidated report for remaining phase-level acceptance gates.

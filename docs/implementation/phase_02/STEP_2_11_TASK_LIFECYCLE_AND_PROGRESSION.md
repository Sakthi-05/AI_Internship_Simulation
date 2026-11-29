# Step 2.11 · Task lifecycle and progression

## Objective

Protect explicit task start, accepted state and authoritative sprint gates.

## Existing source inspected

Existing task/sprint enums, simulation task state machine and Phase 2 task/frozen-context services.

## Implementation and design decisions

The internal evaluation contract checks every criterion and outcome, uses no score thresholds and preserves an already-accepted version. Deferred improvements remain visible. A finalized review is required to open the next sprint. All four sprint reviews still leave final completion pending a Phase 6 report.

## Files

`internship_progression.py`, `internship_tasks.py`, workspace models, progression migration and trusted fixture tests.

## Tests and observed results

PostgreSQL covered repeat task start, conditional pass, deferred indication, accepted revision, dependency pinning, five approved tasks, and review-gated Sprint 2.

## Limitations and deferred behavior

Future phases own official evaluation/review creation, submissions, workplace gates, final reporting and full pause/discontinue actions. No production path fabricates those results.

## Acceptance checklist

- [x] Protect explicit task start, accepted state and authoritative sprint gates.
- [x] Record the implementation boundary and observed evidence.
- See the consolidated report for remaining phase-level acceptance gates.

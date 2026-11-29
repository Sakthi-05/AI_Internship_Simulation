# Step 2.9 · Just-in-time task generation

## Objective

Publish a single current detailed task with frozen context and bounded failure behavior.

## Existing source inspected

Legacy dynamic generation, Phase 1 AI structure, fixed slots, workspace state and artifact registry.

## Implementation and design decisions

Reserve and commit before calling the provider. Only an active sprint's current eligible slot can generate. The first task uses the initial baseline classification. Later slots require a trusted one-level-bounded difficulty and accepted dependency evidence. Publication stores criteria, ZIP/document format, expected hours and pinned artifacts.

## Files

`internship_tasks.py`, `internship_task_generation.py`, `schemas/internship_task.py`, task operation/specification ORM, migration and task routes.

## Tests and observed results

Five roles reached the first task. Frontend Developer advanced with an accepted dependency and a BEGINNER to INTERMEDIATE transition. Provider failure left the future slots locked.

## Limitations and deferred behavior

An internal authorized replacement flow preserves the original specification, pinned dependencies and issue provenance, and separately verifies the successor. Student actions cannot authorize a replacement.

## Acceptance checklist

- [x] Publish a single current detailed task with frozen context and bounded failure behavior.
- [x] Record the implementation boundary and observed evidence.
- See the consolidated report for remaining phase-level acceptance gates.

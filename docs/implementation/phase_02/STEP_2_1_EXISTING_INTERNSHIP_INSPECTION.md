# Step 2.1 · Existing internship inspection

## Objective

Trace canonical runtime persistence and find safe reuse points.

## Existing source inspected

`generate.py`, `simulation.py`, `dynamic_task_generator.py`, `Simulation`, `SimulationTaskPath`, `Project`, `Sprint`, `Task`, the workflow engines, Phase 1 handoff and the React onboarding flow.

## Implementation and design decisions

The legacy path provisions company/project/sprints and uses simulation task paths linked to materialized tasks. The `Internship` ORM class has no registered migration or runtime use. Phase 2 reuses account identity, UUID/timestamp mixins, PostgreSQL, Alembic and the AI provider and leaves the legacy records in their original structure.

## Files

`STEP_2_1_EXISTING_INTERNSHIP_INSPECTION.md` records the inspection. `simulation.py` adds a versioned-onboarding guard only for new legacy simulation creation and still returns an already-owned record.

## Tests and observed results

Compared the legacy generator and its fixture against committed HEAD. The full backend run exposed three unchanged legacy fixture failures. Initial Phase 1 auth and retry regressions are recorded in the Phase 1 bug report.

## Limitations and deferred behavior

Legacy duplicate active simulations remain visible. Their presence blocks new-format starts until resolved by the appropriate legacy lifecycle.

## Acceptance checklist

- [x] Trace canonical runtime persistence and find safe reuse points.
- [x] Record the implementation boundary and observed evidence.
- See the consolidated report for remaining phase-level acceptance gates.

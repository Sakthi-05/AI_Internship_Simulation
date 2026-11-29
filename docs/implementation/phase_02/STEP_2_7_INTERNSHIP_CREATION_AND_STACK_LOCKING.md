# Step 2.7 · Internship creation and stack locking

## Objective

Confirm only an owned, verified, current candidate and freeze the internship context.

## Existing source inspected

Legacy schema, `lock_student`, snapshot constraints, blueprint bindings and frontend route guards.

## Implementation and design decisions

Student row lock, explicit confirmation and a PostgreSQL transaction create one workspace, four sprints and twenty slots. The database prevents multiple started Phase 2 workspaces, including paused/review, and multiple active/review sprints. The first slot becomes eligible, and provider calls begin after commit.

## Files

`internship_workspace.py`, workspace ORM and migration, `baseline_handoff.py`, `internships.py` and the confirmation tests.

## Tests and observed results

Five roles, repeat and concurrent confirmation, competing alternative, private workspace, frozen stack, paused blocker and fresh blueprint after terminal state passed controlled PostgreSQL tests.

## Limitations and deferred behavior

Legacy active rows are recognized by service guard. Existing legacy duplicates are preserved. Production migrations were not applied.

## Acceptance checklist

- [x] Confirm only an owned, verified, current candidate and freeze the internship context.
- [x] Record the implementation boundary and observed evidence.
- See the consolidated report for remaining phase-level acceptance gates.

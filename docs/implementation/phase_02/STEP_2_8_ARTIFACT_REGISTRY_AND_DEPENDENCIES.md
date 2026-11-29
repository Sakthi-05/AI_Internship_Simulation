# Step 2.8 · Artifact registry and dependencies

## Objective

Store immutable accepted evidence versions and pin the versions used by a task.

## Existing source inspected

Legacy submissions and file storage metadata; Phase 2 slot and task identity.

## Implementation and design decisions

Artifact logical IDs group immutable accepted versions, scoped to an internship and originating task. A deferred database constraint backs the latest pointer. Only a trusted internal evaluation integration writes acceptance. Dependency lookup resolves latest accepted evidence in the required artifact lineage and the task stores a frozen version snapshot.

## Files

`internship_artifact.py`, `internship_artifacts.py`, Phase 2 artifact/task migrations, and ownership-checked artifact summary API.

## Tests and observed results

PostgreSQL verified missing dependencies, progression through accepted evidence, latest version advance, and an assigned task retaining its old pinned version.

## Limitations and deferred behavior

Submission/evaluation IDs are opaque references until Phase 3 supplies its canonical evidence store. No student-facing acceptance or upload API exists in this phase.

## Acceptance checklist

- [x] Store immutable accepted evidence versions and pin the versions used by a task.
- [x] Record the implementation boundary and observed evidence.
- See the consolidated report for remaining phase-level acceptance gates.

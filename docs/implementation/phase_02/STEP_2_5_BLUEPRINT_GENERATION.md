# Step 2.5 · Blueprint generation

## Objective

Generate a high-level project scenario and four sprint milestones from the trusted handoff.

## Existing source inspected

Phase 1 provider, Gemini transport, technical profile snapshots and the Phase 2 framework.

## Implementation and design decisions

The generator receives canonical role, stack purposes, initial difficulty, fixed objectives and applicable skills. The output schema requires project scope, artifacts and twenty ordered high-level slot plans. Ownership, scope IDs and versions are attached on the server. An operation lease releases the database transaction before provider calls.

## Files

`internship_blueprint.py`, `schemas/internship_blueprint.py`, `internship_blueprint_lifecycle.py`, blueprint ORM and migrations, `ai_service.py`.

## Tests and observed results

Five PostgreSQL API journeys published fixture blueprints. Authentication failure before publication and controlled retry were verified.

## Limitations and deferred behavior

Live Gemini returned 401. Quality of live personalized output remains unverified. Detailed provider token accounting is unavailable through the provider interface.

## Acceptance checklist

- [x] Generate a high-level project scenario and four sprint milestones from the trusted handoff.
- [x] Record the implementation boundary and observed evidence.
- See the consolidated report for remaining phase-level acceptance gates.

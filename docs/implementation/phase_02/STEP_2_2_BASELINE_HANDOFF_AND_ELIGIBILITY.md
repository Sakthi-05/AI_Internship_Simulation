# Step 2.2 · Authoritative handoff and eligibility

## Objective

Read the authenticated student's finalized profile, stack, snapshot and matching assessment.

## Existing source inspected

`baseline.py`, `baseline_lifecycle.py`, `baseline_scoring.py`, `technical_onboarding.py`, `onboarding_access.py` and assessment/snapshot models.

## Implementation and design decisions

`baseline_handoff.py` shares the existing result serializer with the baseline API and checks catalogue, assessment, scoring, stack/snapshot identity and initial classification. `GET /api/internships-v2/eligibility` reports the server-owned IDs or an explicit blocker.

## Files

`baseline_handoff.py`, `baseline.py`, `internships.py`, `simulation.py` and `test_phase1_baseline_e2e.py`.

## Tests and observed results

Disposable PostgreSQL verified all five roles, missing/current baseline, current snapshot and stack references, cross-student denial, unauthenticated denial and active/paused workspace blocking.

## Limitations and deferred behavior

The original Phase 1 boolean stays false for compatibility. The dedicated Phase 2 endpoint is the authority for eligible blueprint operations.

## Acceptance checklist

- [x] Read the authenticated student's finalized profile, stack, snapshot and matching assessment.
- [x] Record the implementation boundary and observed evidence.
- See the consolidated report for remaining phase-level acceptance gates.

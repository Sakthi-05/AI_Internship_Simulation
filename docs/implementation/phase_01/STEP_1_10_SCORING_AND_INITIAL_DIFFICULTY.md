# Step 1.10 · Scoring and initial difficulty

Reviewed the finalized Phase 1 thresholds, verified question metadata, attempt storage and existing legacy projections. Added `baseline_scoring.py`, v2 result/history/handoff routes and revision-specific onboarding completion.

## Implementation

Correct answers contribute one raw point and full question weight. Wrong and unanswered answers contribute zero. The private verified snapshot must match the preserved allocation plan and yields a maximum of 62 or 65. Persisted scores include raw, weighted and complexity results, plus structured importance breakdown, review and descriptive theoretical skill evidence. An answer key is published only in the owned finalized result.

Advanced requires 10/12 Foundational, 6/8 Application, 3/4 Analytical, and an exact weighted comparison `5 × earned ≥ 4 × maximum`. Intermediate requires 7/12, 4/8, 1/4. Otherwise classify Beginner. Rounded display values do not determine classification. Scoring updates the canonical attempt and saved answer finalization timestamps, never practical competency maps.

The Phase 2 read-only handoff includes exact profile, stack, snapshot, attempt, scoring/assessment/catalogue versions, result and initial difficulty. Legacy scores retain their interpretation via separate projections. Versioned students still cannot use legacy direct internship generation.

## Verification and acceptance

Focused scoring suite: **12 passed** for both maxima, score extremes, mixed selections and threshold boundaries. Full API workflows exercised Beginner, Intermediate and Advanced classifications on PostgreSQL. No practical assessment or generation was implemented.

The execution environment and final regression commands are recorded in the [Phase 1 completion report](PHASE_01_COMPLETION_REPORT.md).

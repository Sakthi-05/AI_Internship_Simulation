# Phase 5 — Revised integrated live verification proposal

**Phase 5B scoring pilot complete. Integrated testing is proposed only and requires separate authorization.**

The combined ceiling was 26 logical calls and 52 HTTP attempts. Four pilots consumed 6 logical calls and 6 HTTP attempts, leaving 20 logical calls and 46 HTTP attempts. The original 13-stage plan is retained with a shared maximum of seven corrective logical calls, rather than reserving thirteen independent repairs. With at most two transport attempts per logical call, the revised integrated ceiling is 20 logical calls / 40 HTTP attempts; six HTTP attempts remain unallocated even at maximum consumption.

| Stage | Initial logical calls | Conditional repair |
|---|---:|---|
| A1 reserved complex change generation | 1 | Shared reserve |
| A1 independent change verification | 1 | Shared reserve |
| A2 saved change response evaluation | 1 | Shared reserve |
| A3 replacement collaboration event generation | 1 | Shared reserve |
| A3 independent replacement verification | 1 | Shared reserve |
| A4 saved replacement response evaluation | 1 | Shared reserve |
| B1 light clarification event generation | 1 | Shared reserve |
| B1 independent light-event verification | 1 | Shared reserve |
| B2 saved light response evaluation | 1 | Shared reserve |
| B3 terminal scope-specific competency judgments | 1 | Shared reserve |
| B3 Manager Satisfaction | 1 | Shared reserve |
| B3 terminal Defence synthesis | 1 | Shared reserve |
| B4 final assessment synthesis | 1 | Shared reserve |
| **Total initial** | **13** | **Maximum 7 additional logical calls** |

The reserve permits at most one targeted repair per stage, with at most one corrective proposal plus mandatory independent verification per event. A repaired event candidate must have enough remaining reserve for independent review before dispatch. Reserve one initial call for every still-pending mandatory stage; never spend its budget to repeat semantic judgments. A distinct verification of a corrected proposal consumes one of the seven shared additional calls. If a required review or repair cannot fit, stop and preserve synthetic state. No automatic budget reallocation beyond the approved ceiling.

Retain the original phase5_live_verification_plan.md stage-specific acceptance, synthetic Backend Developer and Data Analyst workspaces, necessary fixture checks, isolated disposable database, provider configuration, exact evidence and record checks, no historical data access, and stop conditions. Require frozen fixture and source checksums, hard counters for logical calls and individual HTTP attempts, no more than one transport retry per logical call, and required independent verification before event delivery. Terminal and final publication require complete mandatory coverage, canonical facts, valid selected bands and positions, immutable reviews, atomic persistence and idempotency. Verify final PDF generation locally with zero provider calls. Stop on provider configuration errors, privacy or integrity failures, repeated validation failures, unexpected persistence changes or exhaustion. A contract-valid semantic difference is documented without regeneration.

No integrated live operation is authorized by this plan. Prepare and inspect disposable fixtures before a separately approved execution.

# Step 1.9 · Baseline assessment lifecycle

Reviewed Step 1.5 attempt/answer constraints, Step 1.6 ownership and legacy gates, and the existing APScheduler lifespan. Added `baseline_lifecycle.py`, `baseline_assessment.py` and the `/api/baseline-v2` router. Reused the existing attempt, answer, skill snapshot and confirmation models without a migration.

## Lifecycle and transition

Preparation requires the current finalized compatible revision, confirmed stack, applicable snapshot, no active internship, and acknowledgement of any unfinished legacy attempts. Acknowledgement marks all such legacy attempts abandoned with audit metadata and preserves their answers, snapshots and original score fields. Completed legacy attempts are untouched.

The student account lock and partial unique index prevent duplicate active attempts. Generation reserves a plan and lease, commits, then calls Gemini. A new short transaction publishes only when the lease, attempt and snapshot still match. Cancellation before start and lease expiry prevent late publication. Failure keeps the plan for explicit retry. Ready state exposes instructions only. Start uses server time plus 30 minutes and cannot extend a previous deadline.

Autosave locks the attempt and compares the caller's last saved timestamp. Invalid questions/options, stale writes and late answers are rejected. Clearing writes a null selection. Explicit submission and expiry commit the answer cutoff first, then deterministic finalization can be replayed from `submitted`. The scheduler reconciles every 30 seconds, and read, write and status paths also reconcile. The cutoff remains the stored deadline.

## Verification and acceptance

Focused projection and generation lease tests: **2 passed**. Integration tests verify cross-owner denial, concurrent start/save, cancellation of in-flight preparation, stale provider publication rejection, expiry with saved answers, and interrupted finalization recovery. A short outage can delay result publication until server recovery. A browser request does not control expiry.

The execution environment and final regression commands are recorded in the [Phase 1 completion report](PHASE_01_COMPLETION_REPORT.md).

# Bug #7 — Workplace requirement-change proposal validation

## Live failure and confirmed causes

The previous run stopped before independent review. Both A1 generation responses returned HTTP 200. The original and single correction failed with event_change_target_invalid. The persisted Sprint 2 event was never delivered and had no canonical specification or workplace artifact revision.

A read-only reconstruction from the stopped disposable database found exactly one citable artifact and one eligible change target. It was README.md, category source_code, version 4, accepted artifact version c13ebac7-939c-474a-a7fe-faaf922c0227. Its matching reference was artifact:c13ebac7-939c-474a-a7fe-faaf922c0227, ZIP was the valid response format, existing requirement r1 was the only original requirement ID, and c1 and c2 were the original criterion IDs. The backend allowed add, modify and remove at this boundary because the artifact had no pinned consumers. The historic raw Gemini replies were not retained. This reconstruction identifies the exact options that were available from persisted records without asserting which one Gemini selected.

The old proposal prompt and context exposed artifact IDs, a broader citation inventory and accepted task data as separate structures. They did not explicitly bind the eligible version, exact citation, path-compatible format, available operations and existing criterion IDs in one entry. The provider also had to invent unique criterion IDs even though the backend assigned persisted criterion IDs. The validator conflated an invalid target, missing matching citation, duplicate criterion ID and incompatible format. The correction provided only the public code and null guidance. A document-format proposal for this particular artifact would fail, even though its path reads like documentation. That is a plausible explanation, not a recovered fact. The exact rejected values and branch are unknown.

FR11 and the final project report's workplace event configuration require six events in the 1–2–2–1 distribution and implementation-based change submissions on completed current-sprint tasks. Independent review and static evidence remain required. The report was read without modification.

## Corrected contract

- Each selectable ID is now an accepted artifact-version UUID with its version number, matching artifact reference, allowed formats, operations, original requirement IDs and original criterion IDs. Citable-only artifacts remain available for ordinary evidence. They are excluded from change selection. Previously changed tasks remain ineligible.
- Production now separates proposal semantics, provider transport and backend identity handling. Gemini selects the version, describes a genuine bounded change, and defines the delta and assessable criteria. Where the provider supplies no competing artifact citation, the backend can derive the exact citation from that selected version, subject to the existing reference count. A conflicting citation is rejected without substituting an artifact. Compact provider schemas omit the criterion ID. The backend assigns temporary and canonical IDs and still rejects duplicate explicit IDs from legacy responses.
- The validator distinguishes unknown or stale versions, known but ineligible artifacts, missing and mismatched target citations, duplicate criterion IDs and incompatible formats. The public failure code is preserved. Correction and event attempt records carry a stable reason, field path, constraint and backend-owned permitted values when applicable. Transport telemetry records the validation outcome. No raw proposal text or rejected IDs are needed in those records.
- The standalone and combined task/event generation paths share the same compact selection instructions. Independent validation and review still run before delivery, with a fresh target check before publication. A failed correction leaves the event undelivered and no artifact or task data is changed. Retry limits remain unchanged.

## Targeted live proposal — separate authorization required

Retry only the existing failed A1 event through the normal authenticated retry endpoint in the isolated disposable Backend Developer checkpoint. Before dispatch, verify the retained event identity, artifact digest and version, current sprint and workload window, immutable task evaluation, all frozen checksums, project and model configuration, and isolated database identity. Preserve the previous journal, open a separate append-only run ledger, and count the earlier two calls and attempts in combined verification accounting.

Allow up to two generation calls and two independent review calls, including one corrective proposal and its required review. The maximum is four logical calls and eight HTTP attempts, with one existing transport retry per logical call. Do not spend a review call until deterministic validation succeeds. If the first proposal is approved, stop at two logical calls or fewer. Stop on the same validation error after correction, incompatible event mode, a provider configuration or availability stop, unexpected writes or integrity failure. Require a verified requirement-change proposal against the pinned version and an independently approved delivered event. No A2 submission, recovery, or Data Analyst stage is in this targeted authorization.

The failed run used two logical calls and two HTTP attempts, leaving 17 logical calls and 36 HTTP attempts against the prior executable integrated ceiling of 19/38. Spending the targeted maximum would leave at most 13/28 within that same aggregate ceiling. Reconcile the actual stage-specific and shared correction reserve before approving any continuation. A1 success would allow a separately authorized continuation at A2 using the delivered event's original identity and pinned artifact, without repeating proposal generation or review. A3 onward and all Data Analyst stages have not previously run live. If the original disposable workload window is no longer valid, stop and report that blocker.

No live Gemini requests were made during this investigation. Phase 5B and the failed run remain closed and immutable.


## Offline verification and changed files

The expanded regression passed 96 tests on disposable PostgreSQL with zero failures or skips. The final focused rerun after scope tightening passed 51 tests with zero failures or skips. Both runs included the complete two-workspace integrated rehearsal. The A1 regressions verified a targeted corrective proposal followed by independent approval and a revised ZIP, and a separate failed correction with no independent review call or published event. Role-specific contract tests cover all five roles. The integrated rehearsal verified source-backed Adaptability, the original specification and evaluation, the Sprint 4 recovery path, and the canonical final PDF.

Production changes are in backend/app/services/internship_workplace_changes.py, backend/app/services/internship_workplace_events.py and backend/app/services/internship_task_generation.py. Test changes are in backend/tests/test_workplace_change_contract.py, backend/tests/test_internship_workplace.py and backend/tests/test_phase5_integrated_checkpoints.py.

All ten frozen Phase 5B checksums matched. Both the failed run journal and run result matched their original checksums. No historical records were accessed for writing. The preserved disposable live-run copy was inspected with read-only transactions and stopped.

**Readiness: READY for separately authorized targeted A1 verification.** Integrated live publication and progression remain unverified.

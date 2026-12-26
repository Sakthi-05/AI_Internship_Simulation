# A2 live verification — submission saved, evaluation blocked

The scoped run acknowledged the delivered A1 event and uploaded a single revised ZIP through the production workplace submission endpoint. It saved response ac6e309e-b231-4073-9784-4c46e61da368, response revision 1, on event e51589e7-7798-4a38-a9c3-5d70900fec6a. A repeat upload with the same request identity returned the same response. A1 generation and independent review were not repeated.

The ZIP preserves the original README content and adds the room-specific capacity rule, reproducible local setup instructions, synthetic boundary checks for below, at and above capacity, and troubleshooting for incorrect room IDs, missing capacity and inclusive-limit comparison. The pinned ZIP and all accepted artifacts inspected for this workspace contained README files only. The example is an offline reference check and makes no claim that a FastAPI service implements the rule. README SHA-256 is 5c90a4eb4be070121c1855546539497185961f8d80b69e9bf1e82df69dd26954.

| Check | Result |
|---|---|
| Approved criteria change_criterion_1 and change_criterion_2 | No verdict or academic rationale returned. Both HTTP attempts failed before Gemini returned a usable evaluation. |
| Evidence references | The saved upload manifest matches the submitted README. No provider findings or evidence citations were returned. |
| Artifact publication | The accepted README remains version 4. No workplace artifact revision was published. |
| Adaptability | No response observation was recorded or inserted manually. |
| Event lifecycle | Delivered and acknowledged. No resolution timestamp. The one saved response was pending with its evaluation lease when inspected. |
| Assessment preservation | The original 87/100 evaluation and version 4 artifact hash matched. The A1 approval and canonical specification matched the saved A1 record. Accepted core-task counts remained 5, 2, 0, 0 for sprints 1 through 4. |
| Duplicate protection | Repeat submission returned the original response ID. Publication idempotency could not be exercised on an accepted response. |

Provider usage was one logical evaluation, two HTTP attempts, one transport retry and zero corrective regenerations. Both requests returned HTTP 503. Gemini returned no token usage. The durable journal records both attempts. The guarded stop interrupted the second attempt before the application could persist its second telemetry row and settle the response lease. The application telemetry therefore contains only the first HTTP 503. No further live call was made.

The run used only the isolated disposable database. All ten Phase 5B checksums and the four archived prior-run files matched. The general row-diff assertion stopped at an unexpected insertion into the clock audit table. A scoped read-only follow-up identified the new entry as a normal delay_start for the pending evaluation in this workspace. The full-table assertion did not finish. The read-only follow-up verified the pinned artifact and original score, the unchanged A1 specification and approval, and the absence of a new artifact revision or response observation. The disposable database was stopped.

**Sprint 4 Collaboration recovery is not ready.** A2 must complete first. The saved response provides a continuation point after normal lease reconciliation and separate authorization, with no ZIP resubmission or A1 repetition required. No Sprint 4 or Checkpoint B operations were started.

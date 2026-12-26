# Bug #7 — Targeted A1 live verification

**PASS. Bug #7 is closed.** The existing disposable Sprint 2 event e51589e7-7798-4a38-a9c3-5d70900fec6a passed production validation, received independent approval, and was delivered once. No A2 response was submitted and Checkpoint B was outside this run.

## Verified proposal

The generated change asks the student to update reproducible setup and troubleshooting instructions for community event room-capacity limits. It modifies r1 to include room-capacity validation and asks for an updated foundation ZIP. The sole eligible target remained README.md version 4, category source_code, version ID c13ebac7-939c-474a-a7fe-faaf922c0227. The event selected ZIP and cited artifact:c13ebac7-939c-474a-a7fe-faaf922c0227 exactly once. The backend generated proposal_criterion_1 and proposal_criterion_2 and published unique canonical IDs change_criterion_1 and change_criterion_2.

The independent reviewer returned APPROVED and FEASIBLE. It approved grounding, feasibility, stack, consistency, workload and student action, citing the pinned artifact, accepted task requirement and blueprint requirement as applicable. It reported no issues or corrections and provided no separate free-text rationale. The generated activity fits a bounded documentation change. Its criteria still use general setup and troubleshooting language, while the modified requirement mentions service logic. A2 should verify that the actual README revision documents the new capacity constraint and troubleshooting steps. This run establishes proposal approval and delivery, with runtime capacity enforcement and revised ZIP acceptance outside its scope.

## Budget and integrity

| Stage | Logical calls | HTTP attempts | Input tokens | Candidate tokens | Total tokens |
|---|---:|---:|---:|---:|---:|
| A1 generation | 1 | 1 | 3,623 | 327 | 3,950 |
| A1 independent review | 1 | 1 | 4,200 | 531 | 4,731 |
| Total | 2 | 2 | 7,823 | 858 | 8,681 |

Both calls returned HTTP 200 using gemini-3.5-flash-lite. No corrections, transport retries or rejected responses occurred. Field-specific rejection diagnostics therefore remained covered by the preceding offline regressions. Dispatch stopped after delivery. Across the original failed run and targeted retry, four logical calls and four HTTP attempts have been consumed. The executable integrated ceiling retains 15 logical calls and 34 HTTP attempts, subject to separate stage and correction-budget reconciliation.

The live verification test passed. Fingerprints confirmed that only the pinned event and new scoped telemetry changed. Original artifact, submission, specification and evaluation rows matched. No new event or workspace was created. All ten frozen Phase 5B checksums matched, and the prior failed journal and result checksums matched before and after. The disposable PostgreSQL process was stopped. The separate authorization, journal and validated result remain in phase5-bug7-a1-live-run.

**Ready for separately authorized A2 continuation** using the delivered event and pinned README.md version 4. Reuse the approved proposal and independent review, check the workload window, and ground the ZIP revision in the actual delivered requirement.

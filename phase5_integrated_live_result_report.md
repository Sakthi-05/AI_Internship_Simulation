# Phase 5 integrated live verification result

**Decision: FAIL.** The single authorized run stopped at A1 after both live requirement-change proposals were rejected by the backend with event_change_target_invalid. No required live workflow stage completed. The raw launcher labelled the run PARTIAL PASS because its generic status counted the recorded validation outcome as partial progress. The acceptance decision here uses the required workflow outcomes.

## Stage outcomes

| Stage | Result |
|---|---|
| A1 generation | Initial proposal and sole corrective proposal returned HTTP 200. Both failed production proposal validation. |
| A1 independent review | Never called. Local proposal validation precedes this provider call. |
| A2 revised ZIP, original-record preservation and attributable Adaptability | No revised ZIP was submitted. The failed event has no delivery timestamp or accepted specification. The disposable workspace contains zero workplace artifact revisions. |
| A3 Collaboration recovery generation and review | Not reached. |
| A4 recovery response and progression | Not reached. |
| B1 and B2 light event generation, local verification and response evaluation | Not reached. No Data Analyst workspace was created. |
| B3 Defence, workplace competency evidence and Manager Satisfaction | Not reached. No live competency observations, Defence judgments or Satisfaction rationale were produced. |
| B4 final assessment and PDF | Not reached. No canonical report was published or rendered in this live run. |

## Exact failure and stop

The persisted Sprint 2 substantial event records two cycles, each with event_change_target_invalid, status failed, no delivered_at and no specification. The deterministic validator uses this code for four conditions: a target absent from the artifact inventory, absence of the matching artifact citation, duplicate criterion IDs, or a non-ZIP response format for a source-category artifact. Rejected provider candidates were not retained, so the exact field and value cannot be disambiguated from the stored evidence. The correction payload supplied the exact error code and null guidance. The approved single correction was consumed and dispatch stopped. No repeat invocation, model change or production validation change occurred.

## Provider accounting

| Request | HTTP | Input tokens | Candidate tokens | Total tokens | Duration |
|---|---:|---:|---:|---:|---:|
| A1 initial | 200 | 3,378 | 333 | 3,711 | 1.840 s |
| A1 correction | 200 | 3,394 | 539 | 3,933 | 2.021 s |
| Total | 2 attempts | 6,772 | 872 | 7,644 | 3.861 s |

Model gemini-3.5-flash-lite. Two logical calls, two HTTP attempts, one correction, zero transport retries. Worker elapsed 7.358 seconds. The limit was reached for A1 even though the overall run still had unused budget. The one-run authorization was consumed. The durable journal and raw run result remain in phase5-integrated-live-run.

## Isolation and frozen evidence

A fresh Backend Developer workspace was created in an isolated copy of disposable PostgreSQL. All pre-existing row fingerprints matched after execution. Historical development data and reports remained outside that copy. A subsequent SQL-only inspection used read-only transactions and confirmed the persisted A1 failure and zero workplace artifact revisions. The copied database was stopped and retained.

| Frozen artifact | Before and after |
|---|---|
| behavioural_corpus_blind_review.md | SHA-256 matched |
| behavioural_corpus_expected_results.md | SHA-256 matched |
| phase5b_pilot_fixture.json | SHA-256 matched |
| phase5b_scoring_pilot_plan.md | SHA-256 matched |
| phase5_live_verification_plan.md | SHA-256 matched |
| soft_skills_assessment_design.md | SHA-256 matched |
| phase5b_live_pilot_result.json | SHA-256 matched |
| phase5b_live_reverification_result.json | SHA-256 matched |
| phase5b_live_fact_contract_result.json | SHA-256 matched |
| phase5b_live_band_placement_result.json | SHA-256 matched |

Phase 5B remains closed. The associated automated workflow checks retain their offline status. Integrated live verification remains open, and this run does not support a consolidated successful verification summary.

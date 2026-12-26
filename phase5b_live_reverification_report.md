# Phase 5B — Targeted live re-verification report

**Outcome: incomplete.** Both authorized logical calls returned HTTP 200. Three of four judgments passed production validation and were retained within the attempt. Communication repeatedly asserted an intention as a completed action. The worker returned `incomplete_competency_judgments`, no complete assessment was returned or published, and processing stopped after the single allowed repair. This is a scoring-only synthetic component run; no event generation, Satisfaction call, terminal Defence synthesis or final assessment was initiated.

## Preflight and fixture integrity

All six frozen revision 2 hashes were verified before and after execution. The original pilot result and report hashes were unchanged. The original synthetic passages, canonical source IDs, assessment binding, four scope-specific jobs and configured `gemini-3.5-flash-lite` were verified. The outgoing job definitions used the refined production rubric, and each source included derived `factual_context` without changing the frozen fixture. The database connection guard prohibited persistence. X2 retained its single authoritative opportunity identity across two response versions. T3 and X1 remained without eligible provider jobs. The unchanged fixture contains no actual student data.

## Results by judgment

| Job / competency / scope | Original | Reference | Initial proposal | Targeted repair | Retained accepted result | Validation |
|---|---|---|---|---|---|---|
| j1 Professional Judgment / sprint 4 | 45 Limited | 20–39 Weak | 45 Limited | Not requested | 45 Limited | Passed first batch; retained |
| j2 Adaptability / cumulative | 75 Proficient | 70–79 Proficient | 95 Exceptional | 75 Proficient | 75 Proficient | Initial rejected: strong_band_requires_independent_opportunities; repair passed |
| j3 Communication / cumulative | 78 Proficient | 70–79 Proficient candidate | 90 Exceptional | 75 Proficient | None | Initial rejected: strong_band_requires_independent_opportunities and intention_presented_as_completed_action; repair repeated intention_presented_as_completed_action |
| j4 Professional Judgment / cumulative | 45 Limited | 20–39 Weak | 45 Limited | Not requested | 45 Limited | Passed first batch; retained |

The retained results above are observations of the production worker's within-attempt retention, not persisted assessment scores. Its final `records` field was null because j3 remained invalid. The previous original pilot is unchanged.

| Job | Permitted and cited references | Canonical passage ID(s) | Independent meaningful opportunities | Coverage |
|---|---|---|---:|---|
| j1/j4 | workplace:1 | we:cd6bc81b2e23a7309da2 | 1 (same observation across scopes) | 1/2 cumulative, incomplete |
| j2 | s2:workplace:1 | we:399e0e9f81b020506dff | 1 | 1/2 cumulative, incomplete |
| j3 | s3:workplace:1, s3:workplace:2 | we:c7461d73fb985c87c17b, we:656c2c95ab2932a01277 | 1 (two revisions of one event) | 1/2 cumulative, incomplete; no accepted proficiency judgment in this attempt |

Time Management T3 and Collaboration X1 had no eligible source or provider job, and their expected state remains unassessed/null. No completed batch was returned, so the worker did not emit the backend-owned unassessed records in this run. The earlier pilot had verified those null records. T3's timely saved response and provider interruption remain separate facts; neither system-interrupted processing nor X1's undelivered opportunity became negative evidence. No independent opportunity was inflated. No Exceptional score was accepted.

## Factual accuracy and calibration

**Professional Judgment:** both 45 proposals correctly describe a proposed, rejected decision, without asserting it was implemented or caused an actual incident. The j1 rationale explicitly identifies a mandatory requirement conflict, material foreseeable professional risk and absence of a defensible trade-off. Those are the refined rubric's stated Weak indicators. Limited 45 therefore remains inconsistent with the reconciled Weak reference and the model's own explanation; the available rationale provides no countervailing defensible reasoning or subsequent correction that would explain Limited. The exact internal numeric selection rationale is unavailable. This is a semantic rubric-calibration mismatch, not a production eligibility violation: the approved deterministic contract still permits Limited with material adverse evidence, and the user prohibited forcing a band. The valid 45 results were retained and not sent for repair.

**Adaptability:** The initial 95 proposal exceeded the single-opportunity gate. Its repair returned 75, identical to the original accepted score and within the reference band. The repaired narrative explicitly recognized “Test execution was unknown,” correcting the prior unsupported “not fully executed” statement. Its strengths describe adding ownership validation, retaining response schemas and including a test case, supported by the stipulated accepted static change. There is no assertion that tests passed, failed, were run or were not run. This criterion passed.

**Communication:** the initial response proposed 90 and attributed a completed detailed handoff note; the backend rejected the high band and unsupported action. The repair reduced the proposed score to 75 (within the 70–79 reference), and acknowledged that stated intentions do not establish counterpart implementation. However, its strengths still said “Addressed missing status and retained schema in revision 2” and “Provided actionable handoff notes.” The exact second passage says “I will retain the current error schema” and “I will include it in the handoff notes before proceeding,” so schema retention and produced notes were not established. It asks for confirmation of the expected status rather than supplying a resolved status. The backend rejected the narrative again. The one opportunity was not inflated; the proposed 75 alone was insufficient to accept the judgment. No further generation was permitted.

## Provider and validation accounting

| Call | HTTP status | Prompt tokens | Candidate tokens | Total tokens | HTTP elapsed |
|---|---:|---:|---:|---:|---:|
| Initial batch | 200 | 3,795 | 707 | 4,502 | 3.740 s |
| Targeted repair (j2/j3 only) | 200 | 3,010 | 425 | 3,435 | 5.052 s |
| **Total** | **2 attempts** | **6,805** | **1,132** | **7,937** | **8.792 s** |

Overall worker elapsed 9.199 seconds. Logical calls 2/2; HTTP attempts 2/4; transport retries 0; corrective repair 1/1. Three rejected job responses across two validation rounds (two jobs initially, one repeatedly), containing four distinct diagnostic occurrences (three initial codes, one repeated code). The two previously valid Judgment results were not requested again. Budget exhaustion for logical calls and repeated j3 validation failure both require stopping; unused potential HTTP attempts do not authorize additional logical calls.

Combined budget accounting: original pilot used 1 logical / 1 HTTP; this run used 2 logical / 2 HTTP. Total consumed 3 logical / 3 HTTP. Remaining previously proposed combined ceiling **23 logical calls / 49 HTTP attempts**. Not authorization to use the remainder.

## Acceptance-criteria status

1. All four judgments accepted — **failed**, three retained, fourth rejected after repair.
2. Unknown test execution accurately represented — **passed** on accepted Adaptability repair.
3. Proposed future actions not represented as completed — **failed semantically**, validator blocked both invalid Communication narratives.
4. Refined Judgment rubric supplied — **passed contract, calibration disagreement remains** (45 Limited vs Weak; rationale fits Weak).
5. Revision independence — **passed**; both high initial scores rejected and X2 remained one opportunity.
6. T3/X1 unassessed — **passed job/evidence eligibility**, no final null-record output due to incomplete batch.
7. Previously valid judgments retained — **passed**, j1/j4 retained and not repaired.
8. Historical/development records preserved — **passed**, database connections prohibited, frozen checksums and original live artifact unchanged.

The production guard prevented publication of unsupported claims and inflated high bands, but the semantic correction has not yet yielded a fully valid live batch. Do not claim academic calibration is complete or proceed with wider integration on this result. Final raw synthetic result and sanitized telemetry: `phase5b_live_reverification_result.json` (SHA-256 1401ca2611119997915701dbc7a291a7f85d3cd517877796d0ec03f448fe21fe). Stopped after the authorized repair; separate approval required for any further live work.

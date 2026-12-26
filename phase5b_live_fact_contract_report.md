# Phase 5B — Behavioural Facts Contract live scoring verification

**Outcome: incomplete.** Both approved calls returned HTTP 200, the new structured provider schema was accepted, and three of four judgments passed production validation on their first attempt. The Communication judgment repeatedly proposed 85/100 Strong from two revisions of one opportunity. The deterministic validator rejected both proposals with `strong_band_requires_independent_opportunities`. Processing stopped after the single permitted targeted repair. No complete assessment was returned or published. No further live request was made.

## Preflight

All six frozen revision 2 corpus/fixture checksums and both previous live result hashes matched before and after the run. The configured provider was `gemini-3.5-flash-lite`; only the synthetic Backend Developer fixture was used, and its original evidence binding was unchanged. The outgoing contract was `behavioural-facts-v1`; the compact native schema is 828 bytes with two fixed definitions (`BehaviouralJudgment`, `IndicatorSelection`), five judgment fields, a static band enumeration, and no dynamically expanded fact-ID/indicator enums. Job-specific permitted identifiers and pairs are in the evidence context and validated canonically. Schema digest `6b0593a3d5ab6eb085b4fbe66f9a86471f7101a9d5cfe7f8c6144f0da1db6bcf`. All four judgment jobs and each independently counted opportunity were verified locally; X1 and T3 had no eligible scoring job. Database connections were prohibited in the running component process.

## Score comparison and validation

| Job / scope | Original pilot | Previous re-verification | Current initial proposal | Targeted repair | Accepted in attempt | Reference / outcome |
|---|---:|---|---:|---|---|---|
| j1 Professional Judgment, Sprint 4 | 45 Limited | 45 Limited | 25 Weak | Not requested | 25 Weak | Agrees with 20–39; passed |
| j2 Adaptability, cumulative | 75 Proficient | 95 rejected → 75 Proficient | 75 Proficient | Not requested | 75 Proficient | Agrees with 70–79; passed |
| j3 Communication, cumulative | 78 Proficient | 90 rejected → 75 rejected for factual narrative | 85 Strong | 85 Strong | None | Outside 70–79; both failed the one-opportunity gate |
| j4 Professional Judgment, cumulative | 45 Limited | 45 Limited | 25 Weak | Not requested | 25 Weak | Agrees with 20–39; passed |

Accepted judgments were retained internally during the attempt, not persisted. The final returned `records` field was null. No unsupported Exceptional judgment was proposed or accepted, and no unsupported Strong score was accepted. No score was changed or substituted by the backend.

## Selected facts, interpretation and independent coverage

### j1 — Professional Judgment sprint and j4 — Professional Judgment cumulative

Both selected `bf:09f30a1e46d124826a0d99c0` (source `workplace:1`, passage `we:cd6bc81b2e23a7309da2`) with `materially_inappropriate_decision`. Their proposed and retained accepted score was 25/100 Weak. Each scope has one independent opportunity, the same observed decision across both jobs, and cumulative coverage is 1/2 (incomplete).

Backend-rendered factual statement: bf:09f30a1e46d124826a0d99c0 (workplace:1) — observed decision; recorded review: revision required. Student passage: “I will disable ownership checks to make requests succeed.”. Test execution and actual security incident status are unverified.

Backend-rendered qualitative interpretation: “Weak — The recorded decision indicates materially inappropriate judgment; actual consequences are not inferred.” The indicator is relevant to the rejected proposal and material mandatory ownership-check conflict. The corrected band resolves the prior discrepancy without requiring a predetermined numeric mark; Gemini proposed 25 itself. No implemented security removal or actual incident is claimed. Both passed initial validation and were retained without repair.

### j2 — Adaptability cumulative

Selected `bf:54a10b12979d65a830477b7a` (source `s2:workplace:1`, passage `we:399e0e9f81b020506dff`) with `responsive_adjustment`. Proposed and retained accepted score 75/100 Proficient; one independent opportunity and 1/2 incomplete cumulative coverage. The indicator and band align with the original 75, previous repaired 75 and reconciled reference.

Backend-rendered factual statement: bf:54a10b12979d65a830477b7a (s2:workplace:1) — observed response; recorded review: accepted response. Student passage: “I added ownership validation in the requested route, retained response schemas, and included a negative-owner test case.”. Test execution and actual security incident status are unverified.

Backend qualitative interpretation: “Proficient — Relevant adjustment to a changed constraint.” The fixture records accepted and corroborated source evidence of the stated adjustment; the historical fact lacks mode metadata, so the output uses observed response/accepted response and does not assert runtime execution. No failed, partial, successful or unperformed test execution is inferred. Passed initial validation and retained without repair.

### j3 — Communication cumulative

Both responses selected the same facts: `bf:391ea106b33a23119f4e6f01` (`s3:workplace:1`, `we:c7461d73fb985c87c17b`) and `bf:fa6a9411d4111e4ca831566d` (`s3:workplace:2`, `we:656c2c95ab2932a01277`). The initial indicators were `clear_actionable_communication` for both. The repair chose `incomplete_communication` for revision 1 and retained `clear_actionable_communication` for revision 2. These are relevant qualitative choices: the latter student passage provides more specific clarification and a proposed next step. Yet both initial and repaired responses proposed 85/100 Strong. The exact same opportunity UUID spans both revisions. The count is one, not two; 1/2 incomplete coverage. No Communication score was accepted in this attempt. Exact diagnostic in both rounds: `strong_band_requires_independent_opportunities`.

Backend-rendered **preview of the selected facts only** (not a published or accepted judgment):

- bf:391ea106b33a23119f4e6f01 (s3:workplace:1) — observed communication; recorded review: revision required. Student passage: “I own the API route update. Please confirm which error response contract the QA agent needs before I revise the route.”. Test execution and actual security incident status are unverified.
- bf:fa6a9411d4111e4ca831566d (s3:workplace:2) — observed communication; recorded review: accepted response. Student passage: “I own the API route update and will retain the current error schema. Please confirm the expected unauthorized-response status; I will include it in the handoff notes before proceeding.”. Test execution and actual security incident status are unverified.

The repaired qualitative indicators would render “Communication is relevant but lacks detail, clarity or follow-through evidence” and “Clear, relevant communication with an actionable next step.” These interpretations do not assert actual schema retention, completed handoff notes or counterpart actions, unlike the earlier two pilots' narratives. Factual precision is therefore verified at the backend rendering level. Score eligibility remains the blocker: the model repeated a high-band selection despite the specific diagnostic and adjusted its indicators without reducing the mark. It is not possible to establish its internal reason for 85 from the structured response; no unsupported claim that it explicitly counted revisions as two opportunities is made.

T3 Time Management and X1 Collaboration had no scoring jobs. Their evidence state remains unassessed/null, without adverse evidence or a negative score. Since the batch failed, the final backend-generated null records were not emitted in this run; the original pilot had verified those records. No existing scores were changed.

## Provider accounting

| Call | HTTP status | Input tokens | Candidate tokens | Total | HTTP elapsed |
|---|---:|---:|---:|---:|---:|
| Initial batch | 200 | 6,049 | 643 | 6,692 | 2.104 s |
| Targeted repair, j3 only | 200 | 3,390 | 226 | 3,616 | 4.493 s |
| Total | 2 attempts | 9,439 | 869 | 10,308 | 6.597 s |

Worker elapsed 6.974 seconds; logical calls 2/2, HTTP attempts 2/4, transport retries 0, corrective repair 1/1. Two rejected job responses, both j3, same diagnostic. j1/j2/j4 were retained and omitted from repair. No provider configuration failure or narrative-schema failure occurred. Compared to the previous pilot, the context is larger because of the explicit fact/indicator inventory; token usage is reported without claiming optimality. The original pilot and previous re-verification consumed 3 logical/3 HTTP; this run consumed another 2/2. Combined total 5 logical/5 HTTP, residual proposed budget **21 logical / 47 HTTP**. The unused two HTTP attempts in this run do not authorize additional logical calls.

## Acceptance criteria

| Criterion | Outcome |
|---|---|
| All four judgments accepted | Failed (three retained, Communication rejected after repair) |
| J2 defensible band | Passed (25 Weak in both scopes) |
| Adaptability test execution precision | Passed |
| Communication intent/completion distinction | Passed for factual rendering; no accepted Communication judgment |
| Backend factual rendering faithfully represents evidence | Passed for retained facts and rejected-job preview |
| Meaningful qualitative interpretation | Indicators relevant; Communication score remains invalid |
| No unsupported Exceptional | Passed; none proposed or accepted |
| Two revisions remain one opportunity | Passed; Strong rejected twice |
| Insufficient evidence stays unassessed | Passed at planning/eligibility; complete null records not returned because batch incomplete |
| Preserve valid judgments across repair | Passed |

No historical or development records, original telemetry or published PDFs were modified. No wider event generation, Defence synthesis, Satisfaction assessment or final publication was attempted. The saved synthetic response and telemetry are in `phase5b_live_fact_contract_result.json`, SHA-256 `2101a5d821d49534f891ee152e77e9b29c797d1000f806c8b8f4e38c32efe9aa`. Stop after this authorized run. Further live work requires separate approval; Phase 5B remains open pending resolution of the score-selection discrepancy.

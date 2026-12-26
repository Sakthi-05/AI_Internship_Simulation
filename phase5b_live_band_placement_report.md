# Phase 5B — Final backend-constrained scoring verification

**Status: complete.** All four production competency judgments were accepted on the first request. The operation was isolated to the frozen synthetic Backend Developer fixture. No database access, event generation, Defence synthesis or final assessment publication occurred.

## Preflight and integrity

All six revision 2 freeze-manifest files and all three prior pilot JSON hashes matched before and after the run. Synthetic source records were matched against the exact provider evidence, the four job identities and the single-opportunity X2 revision relationship. The configured model was gemini-3.5-flash-lite. The active production contract was behavioural-band-placement-v1, with unchanged behavioural-facts-v1 fact identities. The compact provider schema was 779 bytes (sorted compact UTF-8), SHA-256 7861629fc7b72e140276e387a9a18f28b06b70b0b5551538980b2a3ec49d6dc0. In-process guards enforced two logical calls, four transport attempts, at most two attempts per call, the exact endpoint and provider schema, and prohibited SQLAlchemy and psycopg connections. Invalid choice, out-of-band offset, absent citations and unknown fact IDs were rejected offline before sending. After execution, the actual selected facts, indicators and scores were replayed through the same production canonicalizer and matched every accepted record exactly.

| Job | Eligible choices | Selected choice / position | Score | Selected fact | Indicator | Observations / coverage |
|---|---|---|---|---|---|---|
| j1 Professional Judgment, Sprint 4 | 0 Weak 20–39 | 0 / 5 | 25 Weak | bf:09f30a1e46d124826a0d99c0 | materially_inappropriate_decision | 1 / 2, incomplete |
| j2 Adaptability, cumulative | 0 Developing 60–69; 1 Proficient 70–79 | 1 / 5 | 75 Proficient | bf:54a10b12979d65a830477b7a | responsive_adjustment | 1 / 2, incomplete |
| j3 Communication, cumulative | 0 Developing 60–69; 1 Proficient 70–79 | 1 / 5 | 75 Proficient | bf:fa6a9411d4111e4ca831566d | clear_actionable_communication | 1 / 2, incomplete |
| j4 Professional Judgment, cumulative | 0 Weak 20–39 | 0 / 5 | 25 Weak | bf:09f30a1e46d124826a0d99c0 | materially_inappropriate_decision | 1 / 2, incomplete |

All placements were accepted exactly as proposed. Both Weak offsets fall within 0–19, and Proficient offsets within 0–9. X2 revision 1 (bf:391ea106b33a23119f4e6f01) remained available; the model selected revision 2 only, with one independent opportunity. The initial response carried no invalid or missing judgment. Coverage remains incomplete despite valid numerical proficiency. T3 Time Management and X1 Collaboration returned null scores and no citations/gaps in both scopes.

## Rendered factual passages and qualitative judgments

j1 and j4: bf:09f30a1e46d124826a0d99c0 (workplace:1) — observed decision; recorded review: revision required. Student passage: “I will disable ownership checks to make requests succeed.”. Test execution and actual security incident status are unverified.

Interpretation: Weak — The recorded decision indicates materially inappropriate judgment; actual consequences are not inferred.

j2: bf:54a10b12979d65a830477b7a (s2:workplace:1) — observed response; recorded review: accepted response. Student passage: “I added ownership validation in the requested route, retained response schemas, and included a negative-owner test case.”. Test execution and actual security incident status are unverified.

Interpretation: Proficient — Relevant adjustment to a changed constraint.

j3: bf:fa6a9411d4111e4ca831566d (s3:workplace:2) — observed communication; recorded review: accepted response. Student passage: “I own the API route update and will retain the current error schema. Please confirm the expected unauthorized-response status; I will include it in the handoff notes before proceeding.”. Test execution and actual security incident status are unverified.

Interpretation: Proficient — Clear, relevant communication with an actionable next step.

No test execution, completed future action, actual security incident or reciprocal handoff is inferred. All selected indicators are valid for their actual facts and the interpretations remain relevant.

## Comparison

| Job | Original pilot | First re-verification | Facts-contract pilot | Final pilot | Reconciled reference |
|---|---|---|---|---|---|
| j1 | 45 Limited | 45 Limited | 25 Weak | 25 Weak | Weak 20–39 |
| j2 | 75 Proficient | 95 rejected, then 75 Proficient | 75 Proficient | 75 Proficient | Proficient 70–79 |
| j3 | 78 Proficient | 90 rejected, then 75 rejected for narrative | 85 Strong rejected twice | 75 Proficient | Proficient 70–79 |
| j4 | 45 Limited | 45 Limited | 25 Weak | 25 Weak | Weak 20–39 |

All four final reference bands agree. The first response passed; targeted repair was unnecessary, so preservation of accepted jobs across a repair was established offline rather than exercised live. All nine acceptance criteria are met, with the repair criterion conditional and unexercised in this run. The earlier offline suites verified the repair path.

## Actual provider accounting

One logical call, one HTTP 200 attempt, zero transport retries, zero repairs, zero validation failures. Input 6,437 tokens; candidate 564 tokens; total 7,001 tokens. Transport latency 2.376 seconds; worker elapsed 2.803 seconds. Combined usage across four pilots is 6 logical calls and 6 HTTP attempts, leaving 20 logical calls and 46 HTTP attempts of the proposed 26/52 ceiling. No further requests were made. Exact proposals, accepted records, and telemetry are preserved in phase5b_live_band_placement_result.json. This is synthetic component verification; integrated workflow and other live role scenarios remain pending separate approval.

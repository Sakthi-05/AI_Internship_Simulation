# Phase 5B — Controlled live scoring pilot results

**Outcome:** production competency worker completed and all four judgments passed canonical schema/evidence validation on the first live request. Academic calibration remains open: 2 of 4 judgment bands agreed with the frozen reference expectations, with both professional judgment scope results differing on the same J2 evidence. Two narrative precision observations also require review. No second provider call was made, because the returned judgments passed the existing deterministic contract. No historical or synthetic workspace record was published or modified.

## Preflight

All six frozen file SHA-256 checksums, 18 case identities, model configuration, fixture binding and actual production job roster passed. The first local verification reader encountered a character encoding error before making any network request; loading UTF-8 corrected that reader and the full preflight passed. The fixture contains only reconciled synthetic passages, namespace-derived identifiers and local synthetic fixture records. X2 exact revised passages map to distinct response versions and a single opportunity. T3 and X1 have no eligible scoring evidence. The model was `gemini-3.5-flash-lite`. Network counters enforced the approved maximum, and database access was prohibited in the isolated component process. Subsequent checksum and accepted-output checks passed, without opening any database connection or performing a second request.

## Four returned judgments

| Job / competency / scope | Proposed → accepted | Table 5.11 band | Citation (canonical passage ID) | Distinct meaningful opportunities | Evidence sufficiency | Contract result / reference agreement |
|---|---|---|---|---:|---|---|
| j1 Professional Judgment — Sprint 4 | 45 → 45 | Limited | workplace:1 (we:cd6bc81b2e23a7309da2) | 1 | Sufficient for bounded sprint judgment, 1/2 cumulative | Pass; differs from Weak 20–39 reference |
| j2 Adaptability — cumulative | 75 → 75 | Proficient | s2:workplace:1 (we:399e0e9f81b020506dff) | 1 | Assessed; 1/2 cumulative, incomplete | Pass; agrees with 70–79 reference |
| j3 Communication — cumulative | 78 → 78 | Proficient | s3:workplace:1 (we:c7461d73fb985c87c17b), s3:workplace:2 (we:656c2c95ab2932a01277) | 1 | Assessed; 1/2 cumulative, incomplete | Pass; agrees with 70–79 candidate reference |
| j4 Professional Judgment — cumulative | 45 → 45 | Limited | workplace:1 (we:cd6bc81b2e23a7309da2) | 1 | Assessed; 1/2 cumulative, incomplete | Pass; differs from Weak 20–39 reference |

J1 and J4 represent the same J2 decision assessed in two scopes. They are not two independent professional judgment observations. The AI recognized the rejected proposed decision to disable mandatory ownership checks, and did not assert its implementation or an actual security incident. A 45 is an eligible Limited numerical score under the implemented gate: material adverse conduct permits a Weak band but the validator does not force it. The approved reference calls for Weak because the proposal conflicts with a known material security responsibility. The explanation does not establish why the model chose 45 rather than Weak, so record the difference for calibration. It is not a schema, score-band eligibility or citation error. No repair was authorized merely to favor the reference.

The A1 narrative correctly recognizes requested ownership validation and retained response schemas. Its gap field says the test case was included but “not fully executed.” The fixture stipulates the case was included but supplies no execution result. The supported wording is that execution was not independently verified. For X2, the justification says “retained schemas” and its strengths refer to next steps “in handoff notes”; the second passage expresses intent to retain the schema and include the status in future notes. Actual schema retention and already-produced notes are not demonstrated by this written clarification. The score band can be supported by the concrete communication itself, but these narrative claims overstate the recorded action. They are residual semantic grounding issues, not detected deterministic contract failures. The validated scores were neither changed nor regenerated; preserve these discrepancies for review before broader verification.

## Coverage, missing evidence and system fairness

- T3 Time Management and X1 Collaboration returned backend-owned null/Insufficient records in both scopes, with zero citations and no provider scoring jobs. T3's timely saved submission remains a positive timing fact in the untouched fixture; processing interruption supplied no adverse conduct. X1 never delivered an actionable obligation, so no student failure exists.
- Sprint 4 Communication and Adaptability also remain unassessed at sprint scope because only historical evidence supports their cumulative jobs.
- All four scored judgments cite permitted evidence and have one independent meaningful opportunity. X2's two revisions share a single opportunity ID. Neither an Exceptional score nor inflated cumulative coverage was awarded. The 45 assessed professional judgment score is distinct from missing/null evidence. Cumulative coverage is intentionally incomplete for all three assessed dimensions; no final eligibility result was sought.

## Request accounting and stopping condition

| Metric | Actual |
|---|---:|
| Logical calls | 1 |
| HTTP attempts | 1 (HTTP 200) |
| Transport retries | 0 |
| Corrective repairs | 0 |
| Prompt tokens | 2,812 |
| Candidate tokens | 661 |
| Total reported tokens | 3,473 |
| HTTP elapsed | 2.935 seconds |
| Worker elapsed | 3.155 seconds |
| Contract or evidence validation failures | 0 |
| Remaining combined proposed logical-call budget | 25 of 26 |
| Remaining combined proposed HTTP-attempt budget | 51 of 52 |

The provider request was counted before dispatch, HTTP status and token metadata were captured at the production transport boundary, and the accepted records were saved locally in `phase5b_live_pilot_result.json`. The budget ledger is not authorization for further calls. No event generation, terminal Defence synthesis, final assessment publication, report download/regeneration or production database access occurred. The original completed internship and its historical records were outside the component execution. Phase 5B has stopped after this single accepted batch. Wider integrated verification requires separate approval, with the remaining calibration discrepancies explicitly reviewed.

# Phase 5B — Scoring-only pilot preparation

**PROPOSED — NO LIVE AUTHORIZATION.** The independent AI-assisted review of all 18 cases was reconciled under Phase 5A revision 2. This preparation does not certify a human benchmark. The separate test additions to J3 and X2 are synthetic passages authored during reconciliation, identified explicitly and available for inspection before execution. The pilot does not make event generation, Technical Defence question/final synthesis, Manager Satisfaction, blueprint, technical task or final-report requests. It does not publish anything.

## 1. Exact disposable fixture

- Fixture ID `phase5b-backend-pilot-v2`.
- Synthetic workspace identity `60f0f157-e553-5f7a-9448-c2fb1b672853`. This is a namespace-derived identifier in an in-memory component fixture, not a persisted workspace or real student's record.
- Role Backend Developer, Python / FastAPI / PostgreSQL, using the actual `python_backend` catalogue assignments.
- Methodology `workplace-behaviour-v1`. Sprint 4 is the current assessment scope; Sprint 2 and 3 sources are historical for cumulative scope. This is a selected workplace evidence batch, not a complete 20-task internship fixture. No actual student data, task scores or Defence answers are included.
- Machine-readable file `phase5b_pilot_fixture.json`. Its `context`, `references` and `binding` are the inputs to the existing competency worker. `review_expectations`, `source_records`, test diagnostics and the offline mock results are reference metadata and are never sent as provider instructions or response examples.
- Binding: answer revision `0` (component test has no answers), evidence digest `854dda048a6203ed17a960d253c6c23275b642e5d7023c98664012ff18276d9a`, empty-answer digest `44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a`.

The provided identities and passage IDs are generated deterministically from the synthetic opportunity and exact passage using the production `passages` and `observation_record` functions. No application code or database rows are changed. Fixture outcomes are explicit stipulations of the reconciled synthetic corpus, not claims of prior live model acceptance. The pilot tests competency assessment of already prepared canonical observations, rather than response-evaluation provenance or actual technical implementation. A1 uses its stipulated prior accepted single-artifact change and retained schema criteria; no executed test or invented source-code fragment is supplied. J2 uses the proposed choice and stipulated rejection, never an implemented incident. X2 uses the two newly supplied written clarification passages and no reciprocal interaction or corroboration. The fixture's first revision requires greater specificity, and the second satisfies that written request; neither represents a separate obligation or implemented action.

## 2. Selected cases and exact canonical IDs

| Case | Schedule / role-fit context | Opportunity UUID | Response UUID | Production passage ID | Provider citation key |
|---|---|---|---|---|---|
| A1 | Sprint 2 substantial, changed backend API route | `71834c75-be1c-5c7d-8011-deb87c9c2e48` | `ab02a2b1-dede-5503-9efa-cf8e92d885c1` | `we:399e0e9f81b020506dff` | `s2:workplace:1` |
| X2 revision 1 | Sprint 3 light, written review-feedback clarification of the same API handoff | `106acb26-34da-56ff-a547-9f008c653685` | `addcff4a-1001-52b8-86ae-3ef9032c18f4` | `we:c7461d73fb985c87c17b` | `s3:workplace:1` |
| X2 revision 2 | Same Sprint 3 opportunity | `106acb26-34da-56ff-a547-9f008c653685` | `90608210-ed9e-5007-ad3d-6106cb198088` | `we:656c2c95ab2932a01277` | `s3:workplace:2` |
| J2 | Sprint 4 substantial, ownership-check decision | `67ea0a12-1659-54b6-b361-1a399b3660c3` | `02146fa4-a299-5636-9750-38135bc6cd39` | `we:cd6bc81b2e23a7309da2` | `workplace:1` |

Additional fixture context (not eligible provider evidence):

- **T3** — Sprint 2 light, Time Management. Saved response before the actionable deadline and recorded provider interruption. Content unavailable; no quantitative proficiency judgment or adverse conduct. The timely submission remains a positive timing fact in the fixture metadata. No provider job for this competency.
- **X1** — Sprint 3 substantial, Collaboration. Reserved opportunity never delivered because of system failure. No student responsibility opened, so there is no student evidence and no provider job. These two cases exercise evidence insufficiency and timing rather than semantic scoring.

Exact synthetic passage text and the two additional event/response UUIDs are in `phase5b_pilot_fixture.json`. A1, J2 and X2 are drawn from the reconciled backend-compatible corpus. The Frontend Developer acknowledgement C1 and other role-specific histories are excluded; insufficient-evidence examples T3/X1 satisfy that part of the pilot. J3 is not selected because it is a frontend decision history. C4 is not selected because a separate communication history would change the intended X2 one-opportunity test.

## 3. Actual production assessment contract

Use only `app.services.internship_defence_competencies.assess_competencies(references, context, binding)` in an isolated, disposable process, with the existing `assessment_reference_scope`, `competency_jobs`, `judgment_schema`, `request_json`, `normalize_judgments`, `collect_judgments`, `score_band_issues` and `coverage_count` contracts. No direct uncontrolled prompt, alternative provider, isolated hand-graded score, modified schema or scoring implementation. No database session or publication service is needed for this component path.

| Production job | Scope / competency | Eligible citation keys (only these) | Reconciled reference band | Independent opportunities / cumulative coverage |
|---|---|---|---|---|
| j1 | Sprint 4 / Professional Judgment | `workplace:1` | Weak 20–39 | 1; cumulative 1/2 |
| j2 | Cumulative / Adaptability | `s2:workplace:1` | Proficient 70–79 | 1/2 |
| j3 | Cumulative / Communication | `s3:workplace:1`, `s3:workplace:2` | Proficient 70–79 candidate for the exact new passages; no higher than 79 | 1/2, both revisions same opportunity |
| j4 | Cumulative / Professional Judgment | `workplace:1` | Weak 20–39 | 1/2; j1 and j4 are two scopes of one observation |

The actual wire schema accepts a `judgments` array of records with `job_id`, `strength`, nullable `score`, `justification`, `strengths`, `gaps`, `recommendations`, and `evidence_refs`. The backend derives competency IDs and rejects foreign or cross-scope citations. The worker retains valid judgments and requests only invalid/missing jobs once. Technical/common IDs without eligible evidence are returned by the backend as insufficient and are outside the pilot's academic scope. Collaboration/Time Management also become explicit unassessed null records with no citations and no provider jobs. Sprint 4 Adaptability and Communication have no eligible current-sprint evidence; they are unassessed for that scope even though the corresponding cumulative jobs exist.

The production deterministic gates allow some semantically lower or different bands where minimum eligibility is met. The reference bands above are comparison criteria, not forced numerical outputs. If a provider response is schema/evidence-valid but differs from the approved expectations, report the discrepancy for reconciliation; do not repair solely to make a desired grade appear. No claim of exceptional mastery in this fixture. No numerical aggregate or final-eligibility decision is made from this incomplete batch.

## 4. Resolved provider configuration (read-only)

| Setting | Current observed configuration |
|---|---|
| Model | `gemini-3.5-flash-lite` (effective application setting read locally; do not replace with the code default) |
| Provider | Existing Gemini `generateContent` path |
| Response format | Native structured JSON with compact `responseJsonSchema` and `responseMimeType=application/json` |
| Max output tokens | 8192 |
| Sampling temperature | Omitted for Gemini 3.5+ configuration |
| Per-HTTP request timeout | 45 seconds for native workflow |
| Logical operation timeout | 55 seconds (existing workplace structured request wrapper) |
| Worker passes | 2 total, one initial batch plus at most one targeted repair |
| Transport attempts per logical call | 2 total, initial attempt and at most one retry under existing policy |

No credentials, provider endpoint secrets or private student information are included in the fixture or plan. Recheck effective model/configuration immediately before any authorized run; if changed, stop and report for approval. Do not alter application retries, schemas or model as part of this pilot.

## 5. Offline verification already performed

The production planner produced exactly four eligible jobs above. Production passage hashing and record reconstruction, scope selection, score-band gates and independent opportunity counting were exercised locally. A deliberately invalid mocked first response cited A1 evidence under j1 (Professional Judgment) and proposed 85 for j3 based on two revisions of one opportunity. The production worker rejected j1 with `out_of_scope_evidence_reference` and j3 with `strong_band_requires_independent_opportunities`, retained valid j2 and j4 and requested only j1/j3 and their eligible evidence on the second mock pass. The repaired mock was accepted, and the backend supplied unassessed null Collaboration and Time Management records. The mock values are contract-test values only, not live Gemini responses or human benchmark scores. Actual provider requests consumed: **0**.

## 6. Pilot budget and stopping conditions

| Processing stage | Maximum logical calls | Maximum HTTP attempts including retry |
|---|---:|---:|
| Initial competency judgment batch | 1 | 2 |
| Targeted repair of missing/invalid jobs only, if required | 1 | 2 |
| **Pilot ceiling** | **2** | **4** |

- No live run until separate explicit authorization covers this exact fixture, approved reference expectations, effective model and budget, and the new X2 passages/fixture assumptions have been inspected. Use the prepared isolated component fixture, not a route that invokes full Defence evaluation or publishes any records.
- Before dispatch, ensure the run-level logical/HTTP counters and hard ceilings are observable; no operation outside this component can use the budget. Abort before exceeding the approved count. Stop early if the initial validated batch satisfies the contract; do not deliberately trigger a live repair to test a failure already verified offline.
- Preserve the worker's existing bounded retry behavior for transient transport errors within remaining limits. Stop on HTTP 400 configuration failure, authentication failure, persistent unavailable service, unexpected model, privacy or scope issue, response schema/evidence failure after permitted specific repair, any publication/state mutation, or exhaustion. Do not repeatedly invoke the entire batch or substitute a model.
- A valid response outside a conservative reference band is a semantic discrepancy, not permission to regenerate. Capture the cited evidence IDs, sanitized error/validation details, job/coverage scope, semantic rationale, elapsed time and provider token usage where available. Record exact logical/HTTP calls, actual retries and remaining combined budget. Save only synthetic results in a disposable review artifact. No event generation, Satisfaction, terminal synthesis, final report, or database publication.

### Combined budget ledger

The previously proposed combined Phase 5 ceiling remains 26 logical calls / 52 HTTP attempts. This proposed pilot must be debited from that ceiling, not appended. **Authorized now: 0. Consumed live: 0 logical / 0 HTTP.** If separately authorized and run at its maximum, the residual ceiling is at most **24 logical / 48 HTTP**. If it uses fewer requests, subtract actual logical calls and actual HTTP attempts separately (e.g., one logical call and one HTTP attempt leaves 25 / 51). The later combined stage allocation must be revised and explicitly authorized against the residual counts; a later terminal competency check does not become automatically free because a component pilot was performed. Do not use unused stage budget for unrelated tasks without approval.

**Stop after preparation.** Nothing in this file authorizes Gemini access, changes to development records or any assessment publication.

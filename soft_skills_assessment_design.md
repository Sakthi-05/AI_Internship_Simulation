# Virtual Workplace and Soft Skills Assessment — audit and proposed design

**Status — approval required.** Authoritative specification: Major_Project_Phase_II_Report_Team20_final_final.docx, FR6–FR17, §§5.3.5–5.3.8 and Tables 5.9–5.12. This is a design document only. Existing records, published reviews and PDF remain immutable.

## 1. Executive summary

The completed Backend Developer workspace d2e49686-bd77-4052-bee4-f78e53e14759 has 20 approved tasks, four canonical reviews and a persisted 64,303-byte PDF. All five workplace cumulative scores are 100. Eligible citations were validated, but the underlying behaviours do not establish exceptional proficiency in every dimension. Technical changes currently replace an artifact and evaluate separate criteria, but there is no authoritative revised task specification or explicit requirement delta. The proposed architecture closes these gaps while preserving the technical workflow and holistic cumulative grading.

## 2. Existing architecture

```mermaid
flowchart LR
 A[Blueprint and accepted artifacts] --> B[Event proposal and verification]
 T[Timing] --> C[Reactive enquiry]
 B --> D[Delivery and response]
 C --> D
 D --> E[Qualitative AI evaluation]
 E --> F[Workplace evidence summaries]
 E --> G[Optional revised artifact]
 F --> H[Competency jobs and Satisfaction]
 H --> I[Canonical sprint review]
 I --> J[Final coverage and synthesis]
 J --> K[Stored PDF]
```

The missing links are a versioned change specification before assignment, and evidence passages, actor, behaviour and timing provenance between response evaluation and scoring.

## 3. Report compliance matrix

Statuses concern the inspected paths. Existing test coverage is listed in §15; no suite or live calls were run for this design-only phase.

| Requirement | Status | Actual implementation and evidence | Proposed correction |
|---|---|---|---|
| FR6 four sprints × five slots, JIT detailed task with dependencies | Compliant core; partial change | internship_tasks.py pins dependency_snapshot; completed case has 20 approved tasks | Preserve slots; check impacted consumers before any workplace change |
| FR7 backend progression | Compliant | internship_progression.py consider_sprint_review/apply_sprint_review; four canonical reviews | Reuse locks and unique transition authority |
| FR8 validated immutable ZIP/document, no execution | Compliant inspected paths | internship_submission_evidence.py; workplace submit_response checks digest and format | Apply same validation to revised deliverable |
| FR9 static criteria and correctness | Partial | internship_evaluator.py core; workplace evaluator checks separate change criteria but lacks complete retained-regression matrix | Evaluate change separately with retained mandatory criteria |
| FR10 one-level adaptation, justification | Compliant transition bound; separate Expert-level report discrepancy; partial event difficulty | Sprint 3→4 Advanced→Expert; recovery context includes difficulty, ordinary event context does not explicitly bind it | Record Expert discrepancy separately, leave engine unchanged; bind event complexity to active context |
| FR11 / Table 5.9 six scheduled, 1–2–2–1, three light and three complex; changes only completed current-sprint tasks | Partial | PLANS, _plan, verify_proposal; six planned records, three undelivered, seven recovery records; type/mode and target checks incomplete | Canonical schedule and change-order eligibility, separate recovery lane |
| FR12 ten chat messages/task and assistance boundaries | Partial assessment integration | internship_workplace_chat.py; handoff projects conversation_context, scorer does not convert chat to observations; no chats in case | Verified student-authored interaction evidence only |
| FR13 separate five-question 30-minute Defence | Compliant prior verified flow | internship_defence.py; four reviews; separate score ceiling | Preserve existing assistance lock and scoring |
| FR14 / §5.3.6 immutable sprint/cumulative competencies | Partial | competency_jobs and collect_judgments validate range and scope but not behavioural anchors; S4 all 100 | Evidence-aware holistic rubric |
| Table 5.10 exactly five workplace dimensions | Compliant | DIMENSIONS in internship_workplace_handoff.py | Retain five dimensions |
| Table 5.11 seven score anchors; missing evidence null; two meaningful observations; controlled review | Partial / contradictory gate | score_level maps bands correctly; final _coverage requires Adequate/Extensive and distinct authority IDs, conflating academic strength with coverage | Separate evidence adequacy and proficiency; approval required |
| FR15 / §5.3.7 / Table 5.12 deterministic report and canonical scores | Partial | report_statistics copies S4 cumulative scores; PDF persisted; final collaboration narrative cites other dimensions; UI/PDF display strength without consistent numeric descriptor | Dimension-specific claims and exact descriptors |
| FR16 / §5.3.8 timing, pause, extension, discontinuation/history | Partial | timing_view and exclusions subtract recorded intervals; workplace evaluation lacks matching blocking delay registration | Responsibility-specific blocking intervals |
| FR17 audited admin/controlled retry, no arbitrary edits | Partial | internship_admin.py listing/recoverable/intervene; dedicated adequacy review not confirmed | Audited bounded coverage review without score override |

## 4. Confirmed defects and evidence

Completed case from the preceding read-only audit: S1 light clarification acknowledged; S2 light and substantial skipped before delivery with event_references_invalid; S3 light informational resolved, substantial failed undelivered with provider_unavailable; S4 substantial technical decision accepted. Seven S4 recovery events resolved (two Adaptability, two Collaboration, one Professional Judgment, two Time Management). Eight accepted written/decision responses, ten observations, no chat records, no workplace-origin artifact versions. One pause, one extension, 109 paired delay intervals. No recorded late acknowledgement. Prior cumulative Communication 85 through Sprint 3; other four dimensions null until Sprint 4.

| Severity / classification | Finding |
|---|---|
| High / confirmed defect | ChangeSpecification contains target_version_id, format and criteria only. No effective revised specification or requirement delta. validate_proposal permits written requirement_change; _target validates workspace/latest version, not completed current-sprint target. |
| High / confirmed defect | Change approval registers one artifact under original spec. Original criteria appear in prompt, but no complete retained mandatory-criterion coverage is enforced. |
| High / architectural weakness | Observation excerpt membership checked; explanation alone passed into scoring, without actor, evidence basis, polarity or full provenance. |
| High / architectural weakness | No behavioural scoring rubric or evidence ceiling; eligible IDs and range suffice for 100, despite limited evidence. |
| High / report deviation | Satisfaction rationales in S1/S4 cited technical quality; final collaboration narrative cited workplace:4:5–9, including judgment and time-management observations. |
| Medium / confirmed defect | Workplace processing lacks time exclusion registration; can inflate open-time counter. |
| Medium / architectural weakness | Normal proposals do not explicitly target gaps; novelty is prompt preference. Different response IDs can count as independent evidence; recovery prompts were repetitive QA confirmations. |
| Medium / insufficient evidence | Semantic reliability across five roles and personas has not been established by mocked lifecycle tests. |

The strongest actual evidence is Professional Judgment: student chose centralized exception mapping and input validation and explained a rationale. Communication was two button acknowledgements; Adaptability was stated rollback mitigation/test review; Collaboration was two written confirmations; Time Management was a stated plan and retrospective sequencing. No workplace artifact version corroborated changed implementation. Those observations justify bounded positive claims, not five perfect holistic scores.

## 5. Proposed architecture

```mermaid
flowchart TD
 P[Backend schedule and coverage plan] --> G[AI semantic proposal]
 G --> V[Target checks and independent verification]
 V --> Q[Canonical event and optional versioned change order]
 Q --> R[Response or changed deliverable]
 R --> E[Grounded evaluation]
 E --> C[Canonical observation inventory]
 C --> S[Workplace assessment jobs]
 C --> M[Independent Satisfaction]
 S --> H[Atomic canonical review]
 M --> H
 H --> F[Final report]
```

Backend owns identities, target, versions, provenance, coverage, duplicates, deadlines, publication and retry eligibility. Gemini supplies scenario semantics, qualitative judgments and feedback; selects backend-issued evidence IDs. Compact array schema, bounded requests and section/job repair retain valid results bound to the same frozen revision. No model change.

## 6. Workplace lifecycle

Reserve six unique workspace/schedule identities: S1 light, S2 light/complex, S3 light/complex, S4 complex. Current trigger windows light after one acceptance, complex after two, before fifth acceptance. Reconcile pending slots at closure; record undelivered failures explicitly. Role/project/stack, active difficulty, actual artifact context, coverage targets, remaining effort and prior fingerprints guide proposal. Require independent verification for complex events, realistic scope and non-duplicate action. Informational delivery resolves without response; light action within 24 active hours. Complex acknowledgement within 24 active hours and resolution before review. Late actions still accepted and recorded.

| Type | Action |
|---|---|
| Requirement clarification | Informational, acknowledgement or clarification |
| Progress enquiry | Written status, blockers and recovery plan |
| Priority change | Revised plan/decision; change order if technical scope changes |
| Team dependency | Reciprocal coordination and handoff |
| Technical decision | Justified selection among realistic alternatives |
| Review feedback | Written clarification or verified actual correction where required |
| Requirement change | Authoritative change order and implementation |
| Bug report | Corrected artifact and regression evidence for a substantiated defect |
| Integration issue | Corrected integration and compatibility evidence |
| Technical constraint change | Revised implementation when constraint changes scope |

A written explanation cannot resolve a technical action. Recovery has separate stable key, linked system loss, dimension, workload window and independent opportunity ID. Prefer later scheduled coverage; otherwise offer equivalent replacement. Recovery is exceptional and does not consume or silently extend six scheduled records. Failed provider request retains recoverable opportunity. No adverse mark from system failure. Approval of exceptional recovery policy or report clarification is required if six is interpreted as an absolute ceiling.

## 7. Authoritative versioned task changes

Backend selects and locks target among accepted tasks in active sprint only. Identify workspace, target task/slot, sprint, original task spec/version, accepted submission, current compatible artifact set, dependency snapshot and active conflict status. Reject prior/future sprint, unfinished/foreign task, superseded or duplicate target and no-op before delivery.

AI proposes business/technical rationale, explicit add/modify/remove requirement delta, revised scope/deliverable, changed criteria, unchanged requirements/invariants, relevant dependencies, regression expectations and feasible deadline. Backend assigns stable IDs to additions, preserves existing IDs, derives canonical effective revised specification and before/after diff. Do not remove unrelated fixed blueprint objectives or safety invariants. Independent reviewer assesses grounding, meaningful delta, feasibility, completeness and downstream impact. Persist verified immutable change specification separately before delivery; original core specification is preserved.

```mermaid
stateDiagram-v2
 [*] --> proposed
 proposed --> verified
 proposed --> rejected
 verified --> delivered
 delivered --> acknowledged
 acknowledged --> submitted
 submitted --> evaluating
 evaluating --> revision_required
 revision_required --> submitted
 evaluating --> evaluation_failed
 evaluation_failed --> evaluating
 evaluating --> approved
 approved --> resolved
 delivered --> cancelled
```

Change submission pins order/spec revision, dependencies, manifest/digest, format and request ID. Reject duplicate body unless identical idempotent request, stale targets and unchanged implementation. Evaluator examines every changed criterion and retained mandatory requirement with canonical evidence IDs and static regression evidence; no execution. Written acknowledgement or changed prose alone cannot resolve implementation request. Preserve response revisions and academic feedback; provider failure remains retryable. On approval atomically lock workspace/order/artifact identity, recheck pins, register immutable new artifact versions with change provenance, record authority, resolve event and reconcile sprint review. Preserve original task acceptance/correctness/spec/submission, original artifacts and twenty core slots. Retrying cannot duplicate version or progression. Invalid delivered event may be cancelled via audited system reason without penalty.

### Dependency policy

Before assignment build impact map from existing immutable dependency snapshots. Future ungenerated tasks resolve latest compatible artifact by origin/category. For generated unstarted tasks retain valid pin or issue separately verified explicit assignment revision if necessary. For started/accepted consumers preserve published spec and evidence. First release rejects proposed changes that invalidate an existing consumer contract or require cross-sprint/unfinished target work; backward-compatible changes require retained interface regression evidence. New consumers receive latest compatible version, historical task references retain original versions. Revalidate at commit; stale order becomes explicit recoverable system cancellation, never silent replacement. Consumer remediation beyond one accepted current-sprint target requires separate design approval. No automatic retroactive task rescoring.

### E2E acceptance scenario

Synthetic Backend Sprint 2 has accepted API task R1 input validation, R2 owner-only access. A requirement-change event adds R3 idempotent repeat requests and separate duplicate-key/transaction rollback criteria, retains R1/R2, targets pinned accepted router/service artifacts. Student sees original and revised specs, diff, revised deliverable and deadline; unchanged ZIP or written reply fails. Corrected ZIP passes static changed and retained criteria; approval creates artifact v2 and event resolves atomically. Future dependent task receives latest compatible version; already accepted consumers retain evidence. Core score and count unchanged, sprint review blocked until approval. Repeat evaluation/transaction failure cannot duplicate records.

## 8. Competency rubrics and score methodology

Approve behavioural anchors before implementation; semantic holistic judgment, no averaging/EMA or weighted formula. Evidence quality requires attributable student action/response, relevant opportunity and exact passage, authoritative context and polarity. Distinguish stated intent, reported action, demonstrated action and independent corroboration.

| Competency | Observable criteria and evidence | Strong, weak, contradictory examples |
|---|---|---|
| Adaptability | Understand changed constraint, adjust, verify retained behaviour; change delta/evaluation plus response | Strong revised artifact; weak restates feedback; contradiction claims change but unchanged ZIP |
| Communication | Clear accurate update, clarification, next action, follow-up; student message/action | Strong blocker/impact/request; weak generic acknowledgement; contradiction reports done while obligation open. Receipt alone limited evidence. |
| Collaboration | Shared ownership, dependency negotiation, reciprocal handoff; attributable interaction | Strong agreed handoff; weak generic agreement; contradiction counterpart flags missing deliverable. Technical quality alone excluded. |
| Professional Judgment | Compare alternatives, risks, constraints and justify ownership; grounded decision/change response | Strong trade-off and limits; weak unsupported choice; contradiction ignores known mandatory safety constraint |
| Time Management | Prioritize, sequence, adapt to blockers, meet observable obligations; plan and clock records | Strong adjusted plan and corroborated action; weak generic time-boxing; contradiction claims on-time despite valid overrun. Elapsed time is not effort. |

| Score | Exact Table 5.11 descriptor | Proposed behavioural anchor |
|---|---|---|
| 90–100 | Exceptional | Specific exceptional behaviour across independent meaningful opportunities with corroborated outcome and material conflicts addressed; 100 requires fully substantiated judgment |
| 80–89 | Strong | Effective specific behaviour with credible corroboration and minor limitations |
| 70–79 | Proficient | Competent relevant action with sufficient evidence |
| 60–69 | Developing | Mixed or partially effective action with meaningful gaps |
| 40–59 | Limited | Narrow or materially deficient demonstrated behaviour |
| 20–39 | Weak | Significant or repeated grounded deficiencies |
| 0–19 | Minimal | Direct evidence of minimal/ineffective behaviour; missing evidence never zero |

No numeric formula is proposed. AI recommends score and anchored rationale; backend validates evidence quality/coverage and approved band eligibility, repairs unsupported claims or retains insufficient state, never invents/automatically substitutes numbers. Cumulative assessment considers all completed sprints and earlier contrary observations; explain changes over chronology. Revisions corroborate one opportunity. Practical correctness and Defence marks cannot set workplace scores.

Backend score_level maps all seven bands; Defence UI displays score and level; final UI/PDF currently use strength/justification and do not consistently display anchor. Proposed descriptor derives deterministically from numeric score. Evidence sufficiency strength is distinct; version its meaning and preserve historical labels. Anchors are report design heuristics, not empirically validated educational standards.

## 9. Evidence and coverage model

Canonical observation: workspace, dimension, event/change/interaction ID, independent opportunity, source version/hash, passage ID/exact span, student actor, timing facts, basis (acknowledgement, intent, reported, demonstrated, corroborated), polarity (positive/adverse/mixed), quality, verdict, rationale, exclusion, revision relation. Backend reconstructs passages and validates provenance, duplicate consolidation and per-dimension eligibility. Multiple distinct behaviours in one source may support different dimensions if separately justified, but revisions or repeated acknowledgements cannot create independent corroboration. Missing evidence, undelivered events and provider failures are neutral/unassessed.

States not yet addressed, opportunity assigned, evidence available, assessed/insufficient, demonstrated proficiency as separate score. Two meaningful independent observations per common competency per report heuristic. Sprint 3 checks quality and gaps; subsequent scheduled events first, then bounded relevant replacement opportunities. Controlled terminal review checks actual provenance and issues recovery if justified; missing coverage remains blocked and no fabricated marks. Low genuinely assessed score is separate from insufficient coverage. Current final gate requires Adequate/Extensive; changing to evidence adequacy instead of grade threshold requires explicit approval because it changes completion policy.

## 10. Manager Satisfaction

Satisfied, Neutral, Dissatisfied only. Separate context of actionable timeliness, submission/revision efficiency, responsibility, conduct, explanations and competing commitments, feedback and fulfilled obligations. Select eligible evidence IDs and justify category. No direct technical correctness, Defence score, difficulty, persona or competency score influences category. Neutral with insufficient/balanced evidence, distinguish reason. No negative assessment from undelivered opportunities, valid pauses, provider delays or unavailable timing. No numerical weight or progression influence. Compare same conduct with different technical scores and across personas.

## 11. Timing and fairness

Existing actionable_seconds clips and subtracts union of pause, suspension and recorded system delays; extension adjusts sprint budget. Planned effort is distinct from opportunity time, actual work unknown. Workplace response processing needs responsibility-specific delay intervals recorded and closed on success, error or lease expiry. Exclude only verified blocked opportunity, not available concurrent work; no double subtraction. Timestamp delivery, acknowledgement, required action and deadline independently. Preserve late responses and extension scope; provider failure never creates false missed obligation. Existing S4 recovery open times 30–141 seconds evidence elapsed opportunity alone. No automatic inactivity or grade penalty from clock.

## 12. Database and API proposals

Reuse student lock, workspace, event/response, task/archive and artifact identities, lease and progression authority. Add migration-backed immutable records:

- workplace_change_orders: workspace/event unique, target slot/spec, original submission, base artifact versions, fingerprint, state, deadlines/lease, unique active target scope.
- workplace_change_specs: order/revision unique, base spec, effective spec, delta/criteria/invariants, dependency pins and verified compatibility.
- workplace_change_submissions/evaluations: pinned order/spec revision, request ID/version/digest, manifest/evidence, academic verdict and processing status; unique order/request or digest, evaluation authority.
- artifact version provenance links change spec/evaluation while retaining original origin and compatibility; unique publication authority.
- canonical observations and evidence adequacy review cases with unique provenance, recovery keys and audited actions.

Existing routes retained. Proposed GET /api/internships-v2/workspaces/{id}/workplace/events/{event_id}/change returns original/revised specs, stable diff, dependency impact, deadlines and actions. POST /workplace/changes/{id}/submissions/zip or /document with revision/request ID and body; GET /submissions history; POST /submissions/{id}/evaluate with explicit retry. Owner/current-state checks; 409 stale/closed, 422 invalid content; retryable processing failure preserves submission; GET authoritative status. Admin controlled review records actor/reason/outcome, no force completion or arbitrary score edits.

## 13. Frontend and report

Existing InternshipWorkplace shows change criteria and generic updated ZIP input. Add linked change-order view in inbox and accepted task page: originals and revised spec, requirement diff, changed/retained criteria, dependency impact, updated format/deadline, dedicated upload, evaluation and revision history. Separate chat and mandatory action, informational/light/complex, actual implementation vs written decision, pending/failed/retry/approved, missed vs system-unavailable, recovery. On refresh read backend. Sprint reviews show five dimensions with exact descriptors, quality, provenance and unassessed state. Final report retains S4 canonical scores; dimension-specific citations and no invented runtime/work-hours claims. Table 5.12 sections remain overview, portfolio, technical performance, competencies, workplace, development, recommendations/evidence. PDF deterministic from persisted data; existing PDFs remain byte-identical.

## 14. Migration and compatibility

Additive migrations, versioned contracts and constraints; no reset. Existing specs, events, submissions, artifacts, evaluations, reviews and final reports immutable. Legacy evidence explicitly marked provenance unavailable; do not reconstruct fabricated historical passages or overwrite scores. Active legacy change orders finish pinned old contract or audited migration under separately approved policy. New methodology only after activation; do not mix grades silently. Verify counts/hashes and PDF bytes before/after. Completed case remains read-only validation corpus.

## 15. Verification plan

Existing tests inspected: test_internship_workplace.py (five-role workflow, distribution, system loss), test_internship_timing.py (five-role clocks, exclusion union, pause), test_internship_defence.py (all five role final workflows, coverage, evidence IDs, scoring ceilings, provider exhaustion and rollback), frontend/tests/e2e/phase2-internships.spec.js (workplace/Defence/Final retry). Mocked workflows establish lifecycle/contract, not semantic grading accuracy.

| Automated scenario | Expected result |
|---|---|
| Five roles × four boundaries | 20 slots, six scheduled identities, three light/three complex, correct role/stack and normal progression |
| Provider failure/schedule windows | Stable key, bounded retries, recorded unavailable opportunity and independent recovery |
| Real change proposal | Accepted current-sprint target, persisted actual revised specification and diff |
| Invalid/cross-sprint/no-op/duplicate | Rejected before delivery, no penalty |
| Change UI and revised deliverable | Original/revised details, separate criteria, submission and recovery after reload |
| Written-only/unchanged/poor ZIP then revision | Technical event remains open; academic feedback and history retained |
| Valid revised package | Changed and retained criteria pass statically; original score/spec preserved, new immutable versions |
| Downstream consumers | Latest compatible future pin; existing snapshot retained; incompatible change rejected |
| Repeated/concurrent evaluation, provider failure, rollback | No duplicate order/version, no partial publish, safe retry |
| Strong/average/poor/superficial/mixed cases across roles | Evidence quality/polarity, no inflated judgement; independent opportunities |
| Missing/contradictory evidence | Null missing; valid poor score distinguished; cumulative rationale addresses conflict |
| Satisfaction | Independent of correctness, difficulty and progression; same conduct across personas |
| Timing | Pauses, extensions, overlapping delays, deadline/late response and outage handling without double count |
| Sprint review and final PDF | Canonical score lineage, descriptor consistency, dimension citations and historical byte/hash stability |
| E2E §7 scenario | Actual changed spec/implementation, artifact v2, future dependency and normal sprint unlock |

Use disposable PostgreSQL and mocked responses, expanded existing/new suite, frontend E2E, build and lint. Independently hand-grade fixed corpus for rubric calibration, compare model behaviour and reviewer agreement across five roles. Synthetic live checks only after approved budget, record model/request counts/tokens/validation issues. Actual student evidence requires separate authorization.

## 16. Decisions requiring approval

1. Behaviour-specific rubric and exceptional-band evidence sufficiency; whether strength is separated from numeric descriptor. Anchors are heuristic, not validated educational standards.
2. Low assessed proficiency versus missing coverage and controlled review policy; existing final gate change requires explicit business approval.
3. Change scope and compatibility policy, especially multi-artifact orders and already-generated consumers. Cross-sprint/unfinished targets remain prohibited.
4. Exceptional recovery outside six scheduled events and any report amendment if reviewers interpret six as absolute ceiling.
5. Legacy provenance treatment and new methodology version, no historical corrections.
6. Independent benchmark and bounded synthetic live verification budget.

Separate unrelated discrepancies: §5.3.7 no silent truncation versus bounded source samples, legacy descriptor display, ordinary chat omitted from scoring, recovery only terminal/system loss, and historical Technical Defence scoring handled under earlier approved methodology. No silent fixes.

## 17. Phased implementation

| Phase | Deliverable and acceptance |
|---|---|
| 0 | Approve design/decisions, preserve baseline hashes |
| 1 | Event schedule/type/target invariants and recovery identity; all roles/boundaries and duplicate safety |
| 2 | Versioned change orders, static regression and artifact compatibility; §7 E2E, rollback, original scores preserved |
| 3 | Canonical workplace evidence, timing, behavioural rubric and Satisfaction; independent benchmark and fairness tests |
| 4 | Coverage, UI/PDF, additive migration; history/descriptor verification, browser/build/lint |
| 5 | Expanded suite and authorized bounded live synthetic verification; approve rollout only after acceptance |

## Source and record index

[Authoritative report](<C:/Users/sakth/Downloads/Major_Project_Phase_II_Report_Team20_final_final.docx>).

- backend/app/schemas/internship_workplace.py: ChangeSpecification, EventProposal, Observation, ResponseEvaluation.
- backend/app/services/internship_workplace_events.py: PLANS, _plan, _context, _recovery_context, recovery_state, validate_proposal, verify_proposal, prepare_event.
- backend/app/services/internship_workplace_responses.py: submit_response, _target, _original_context, validate_evaluation, _publish, evaluate_response, cancel_superseded_changes.
- backend/app/services/internship_artifacts.py: resolve_dependencies, register_accepted, associated_version_ids; internship_tasks.py dependency_snapshot and JIT generation.
- backend/app/services/internship_workplace_handoff.py: workplace_handoff, record_manager_enquiry, record_active_time, record_repeated_unrelated; internship_timing.py actionable_seconds/exclusions/timing_view/reconcile_workplace.
- backend/app/services/internship_defence_evidence.py freeze_evidence/competency_evidence; internship_defence_competencies.py competency_jobs/collect_judgments/assess_competencies; internship_defence_ai.py score_level/coverage/validate_assessment.
- backend/app/services/internship_progression.py consider_sprint_review/apply_sprint_review; internship_final_evidence.py _coverage/final_evidence/report_statistics; internship_final_ai.py synthesis_contract/validate_sections; internship_final_pdf.py.
- backend/app/api/routes/internship_admin.py listing/recoverable/intervene/audit and internship_workplace.py routes.
- frontend/src/components/InternshipWorkplace.jsx, InternshipDefence.jsx, InternshipFinal.jsx; frontend/src/pages/Internships.jsx.
- Persisted record tables: internship_workspaces, internship_slots, internship_task_specs, internship_artifact_versions, workplace_events, workplace_responses, workplace_evidence, internship_clock_events, internship_defences, internship_finals, internship_progression_events. Case evidence drawn from the preceding read-only audit; current code and report rechecked in this phase.

**Stop for approval.** No implementation, migrations, score changes, live Gemini requests or database writes are authorized by this design.

## Approval addendum — binding implementation decisions

Phase 1 and Phase 2 are approved only. Six event identities and recovery separation are binding. A versioned change must revise actual requirements, deliverable and criteria, preserve original acceptance and future compatible dependencies. Core technical scoring and difficulty engine stay unchanged. Expert difficulty is an existing report discrepancy; record separately and do not change it here. Prospectively version workplace methodology; historical scores/PDF remain immutable. Low but sufficiently assessed competency scores must not independently block completion. Coverage, Satisfaction and rubric implementation are deferred pending matrix review.

### Finalized proposed behavioural eligibility matrix (for review before scoring implementation)

Score bands are qualitative gates, never a formula or awarded score. An independent opportunity is a distinct authoritative event/change/interaction requiring a genuine behavioural action; revisions, duplicate acknowledgements, paraphrases and copied agent answers corroborate an opportunity only. Acknowledgement proves receipt; intention proves stated plan; reported action proves account; demonstrated action requires an attributable concrete decision/response or artifact; independent corroboration requires separate outcome or verified record. Missing or unavailable evidence is null. Adverse and mixed observations remain in chronological inventory; later improvement adds evidence rather than erasing it. Contradictions require resolution or qualified judgment; unsupported high bands are rejected/repaired.

| Table 5.11 band | Adaptability | Communication | Collaboration | Professional Judgment | Time Management |
|---|---|---|---|---|---|
| 0–19 Minimal | Direct failure to respond meaningfully to a real change | Direct incoherent/irrelevant required response | Grounded refusal or ineffective coordination | Demonstrated unsafe/unreasoned choice | Verified failure of actionable obligation with context |
| 20–39 Weak | Significant unaddressed change despite actual opportunity | Repeated material omissions or misleading status | Significant unmet handoff with attributable evidence | Material risk ignored | Repeated or material supported planning/obligation failure |
| 40–59 Limited | Partial adjustment; acknowledgement alone cannot establish adaptability | Specific acknowledgement/limited update supports receipt only | One-sided limited handoff or unresolved coordination | Partial rationale missing relevant trade-offs | Concrete but incomplete plan or late action with limitations |
| 60–69 Developing | Relevant adjustment with incomplete corroboration | Relevant status/clarification with gaps | Concrete coordination attempt with incomplete follow-through | Relevant choice with incomplete risk reasoning | Specific sequencing/priorities with incomplete follow-through |
| 70–79 Proficient | Demonstrated adjustment and adequate retained behaviour | Clear actionable accurate message and meaningful response | Demonstrated ownership/handoff with agreed next steps | Grounded defensible choice with relevant alternatives | Concrete feasible plan and attributable action supported by timing where claimed |
| 80–89 Strong | Corroborated effective adjustment plus independent opportunity | Specific clear communication across independent meaningful opportunities | Reciprocal coordination and corroborated outcome | Well-reasoned trade-offs across independent situations | Corroborated prioritization and adjustment across independent situations |
| 90–100 Exceptional | At least two meaningful independent demonstrated adjustments with corroborated outcomes and retained invariants | At least two independent substantive exchanges with corroborated clarity/impact; acknowledgements cannot qualify | At least two independent reciprocal handoffs with observed shared outcomes | At least two independent consequential decisions with verified rationale, risk and limitations | At least two independent planning/adjustment opportunities with actual clock/obligation corroboration; elapsed time is not effort |

A single observation can support narrow judgments but cannot itself satisfy mandatory two-meaningful-observation coverage. Evidence eligibility and quality determine whether a band may be considered; Gemini still selects score holistically and explains material contrary evidence. No automatic caps from counts alone, numeric replacements or score inflation. Do not use technical correctness, agent statements, system losses or unavailable timing as behavioural performance evidence. Independent categorical Satisfaction uses separate evidence and no numeric score. Rubric and coverage code are explicitly outside Phase 1/2.

## Phase 1/2 implementation record

The prospective event contract now persists canonical change version 1 inside the existing immutable event specification JSON. No Alembic migration was necessary for the single-target workflow. Responses and accepted artifact versions continue to reference the event; the original task specification and evaluation remain immutable. The task history displays the authoritative revised details, original details and change submission controls. The evaluator receives an explicit roster of changed and retained mandatory criteria, with superseded criteria removed from the effective specification; a removal criterion remains an explicit evaluation obligation. Independent verification receives the derived effective specification and existing consumer context before delivery. Existing consumer modifications/removals are conservatively rejected; compatible additive changes rely on static evidence and independent verification, and future dependency lookup continues to resolve the latest accepted version. Multiple simultaneous or sequential changes to one task and multi-artifact orders remain outside this first implementation. Event schedule identities and retry locking are preserved; missing schedule windows are still not universally reserved as six persisted records, and the normal event coverage preference is not a guaranteed two-meaningful-observation schedule. Those are remaining policy/architecture limitations, not scoring claims.

Automated verification: expanded backend suite 211 passed, 1 opt-in skipped; final targeted workplace/timing suite 22 passed; expanded browser suite 22 passed and targeted revised-deliverable submission/evaluation browser test passed. The mocked PostgreSQL scenario demonstrated a distinct added requirement, unsuccessful change submission, revised approved artifact, preservation of the original canonical task result and pinned dependency snapshots, idempotent repeat evaluation and future latest-version resolution. No live Gemini calls. The completed development workspace was checked read-only: completed, final completed, 56 artifact versions, four canonical reviews, PDF 64,303 bytes.

Phase 3 competency scoring, coverage eligibility change, independent Satisfaction grading and the broader timing evidence redesign remain pending rubric review. This implementation does not change historical assessments or the Expert difficulty engine.

## Phase 1/2 readiness — final scope decisions

### Scheduled opportunities (prospective)

A new workspace reserves six unique rows transactionally after the four sprints are created. The existing UNIQUE(workspace_id, schedule_key), student lock and lease are used; the workplace_reservations_001 migration introduces a genuine reserved state without rewriting historical rows. Reserved identities are reused by generation, explicit retry and combined task generation. At sprint review reconciliation, any untouched reservation is closed with workload_window_closed and remains a system-unavailable event, without a student failure. Recovery has separate reactive keys and is not counted among the six. The migration is tested on disposable PostgreSQL; deployment migration requires applying the new head before creating a workspace. Completed records are untouched. Legacy active workspaces created before reservation activation retain their original event history and lazy scheduling path.

| Planned identity | Primary assessment opportunities | Eligible scenario types |
|---|---|---|
| s1:light | Communication | Requirement clarification / team dependency update |
| s2:light | Time Management, Communication | Priority change / manager progress enquiry |
| s2:substantial | Adaptability, Professional Judgment | Requirement change / technical decision / technical constraint change |
| s3:light | Collaboration, Communication | Team dependency update / review feedback |
| s3:substantial | Collaboration, Adaptability | Integration issue / requirement change / team dependency update |
| s4:substantial | Professional Judgment, Time Management | Technical decision / priority change / requirement change |

Each target is an assigned opportunity only, never a scored observation. The fixed plan offers Communication three occasions and each other dimension two. The provider context prioritizes the assigned dimensions with fewer recorded observations, with actual role, stack, current difficulty, accepted artifacts and work window. The first light event may be an acknowledgement or information where appropriate; later planned events require meaningful written/decision/change actions, not acknowledgement-only. The plan cannot guarantee that any response demonstrates competence or yields two independent meaningful observations. In particular, an acknowledgement and a written plan are limited evidence, and real collaboration may need reciprocal interaction. Exceptional recovery remains justified only when normal opportunities do not provide sufficient evidence under the approved coverage policy; implementation of evidence-quality-based recovery and scoring is Phase 3. Current recovery retains existing system-loss trigger. Live semantic quality and coverage effectiveness are unverified.

### Change publication boundary

One change order targets one accepted task and one accepted artifact version. The provider schema has a single target_version_id. A ZIP can contain unchanged supporting files from the original submission, but any additional new or modified path is rejected with WORKPLACE_CHANGE_MULTIPLE_ARTIFACTS_UNSUPPORTED before response persistence. Omitted supporting files remain in original immutable artifacts; package does not replace them. Multi-file publication and sequential changes are explicitly unsupported; existing target/task eligibility and prior_changed_tasks reject further change orders. This avoids silently approving changes that cannot be registered atomically. A change requiring multiple actual modified source files cannot be offered under the current contract; such a proposal must be rejected during verification. This is a constrained report-aligned implementation of separate immutable changes, not a claim of multi-file support. Existing downstream pins are preserved and future compatible resolution uses the accepted latest version.

The event JSON canonical change has version 1 and contract_version 2 with deterministic digest of original/effective spec, delta, accepted submission, target artifact/task/sprint and evaluation criteria. The backend recomputes and checks digest and target identity at submission and evaluation. No separate change-spec migration is required; the event remains the unique authoritative order, new artifact versions link the event and response, and lease/row locks prevent duplicate approval. Prior contract versions remain readable. Refresh serves the persisted effective specification with private evaluation guidance removed.

### Readiness verification results

- Expanded mocked backend regression: 213 passed, 0 failed, 1 opt-in live test skipped. The initial run identified a fixture migration-head allowlist mismatch, which was corrected before the passing run.
- Final focused workplace/timing regression: 24 passed. Latest workplace-only run: 17 passed, including five role variants, six reservation identities and all four schedule windows, concurrent prepare and retry, unsupported multiple modified source paths, change digest/target integrity, refreshed effective spec, original scores and artifact versions, and normal progression.
- Frontend internship E2E: 22 passed; supplemental reserved opportunity display test passed. Production build and lint passed (pre-existing bundle-size and four lint warnings).
- Migration graph test passed; new head workplace_reservations_001 applied and exercised on disposable PostgreSQL. Development database remains at baseline_results_progress_001. Apply scheduling migration before using new workspace reservation workflow; it does not require data reset. No development records were changed.
- Read-only development verification: completed workspace, final completed, 56 accepted artifact versions, four canonical reviews, 13 historical workplace events and 64,303-byte PDF.

Open limitations are explicit: legacy active workspaces use their existing lazy scheduling history; new workspaces reserve all six. The single-artifact policy disallows multiple changed files and sequential changes. Live semantic scenario quality, rubric calibration, actual evidence adequacy/coverage policy and independent Satisfaction remain pending approval and later implementation. No live Gemini requests.

## Phase 3 implementation — prospective behavioural scoring

New workspaces reserve a methodology marker (`workplace-behaviour-v1`) when their six opportunities are created. Historical workspaces and reviews retain their existing contract. The nullable `workplace_evidence.behaviour` JSONB field stores canonical source/revision, opportunity, dimension, student actor, exact source passage and identifier, semantic observation, basis, quality, polarity, impact, corroboration, timing and sprint scope. The migration `workplace_behaviour_001` follows `workplace_reservations_001`; no historical backfill is performed. Downgrade refuses to discard versioned evidence.

The provider selects canonical passage IDs and makes semantic judgments. The backend resolves original passages, validates assigned dimensions, distinguishes reported intentions from completed behaviours, retains adverse observations and checks score eligibility. Acknowledgement is neutral evidence of receipt. The backend counts distinct meaningful opportunities, not revisions. A single demonstrated opportunity may support a sprint-specific score up to Proficient. Strong requires two independent meaningful opportunities; Exceptional requires two demonstrated independent opportunities with corroboration and later improvement evidence for material contradictions. Weak and Minimal require material/repeated and severe adverse evidence respectively; a missing observation stays unassessed. These are eligibility gates, not numeric score calculations. The approved rubric matrix above supplies the competency-specific semantic anchors.

Defence competency jobs carry only applicable evidence, retain valid judgments during bounded repairs and publish atomically. Coverage records expose opportunity, evidence, judgment, independent count, sufficiency and score separately. Final eligibility continues to require scored canonical competencies and two distinct observations, including substantial technical skills where required; low proficiency does not block completion. Exceptional recovery opportunities remain outside the six normal reservations and target missing workplace evidence. Manager Satisfaction receives only conduct observations in a separate categorical provider request; no numeric score or technical/Defence result is sent. System failures do not contribute negative evidence. Blocking response-processing delays are scoped to the actual responsibility; overlaps are unioned and concurrent available work prevents a workspace-wide exclusion. The final report consumes the Sprint 4 cumulative scores as persisted, with Table 5.11 descriptors. No historical PDF is regenerated.

### Behavioural eligibility corpus (synthetic)

The executable hand-labelled corpus is `backend/tests/test_workplace_behaviour.py`. These expected bounds apply to each competency using its approved rubric; they do not prescribe an exact semantic score. Independent human calibration has not yet been performed.

| Synthetic example | Evidence expectation | Supported/unsupported band |
|---|---|---|
| Correct acknowledgement of informational message | Narrow receipt only, neutral | Unassessed for broad proficiency; no academic penalty |
| Written plan to change source or meet a deadline | Intent only, without completed outcome | Developing may be eligible; Proficient and above unsupported |
| Clear clarification with concrete next action | One meaningful demonstrated communication | Proficient may be eligible; Strong and Exceptional unsupported |
| Actual accepted requirement change with retained obligations | Demonstrated adaptability with relevant outcome | Proficient may be eligible; independent corroboration required for higher bands |
| Claim of teamwork without actual interaction | Reported collaboration only | Unassessed unless actual coordination evidence exists |
| Reciprocal dependency handoff with concrete impact | Demonstrated collaboration | One observation supports bounded sprint assessment; two independent opportunities needed for high band and coverage |
| Grounded choice comparing risks and alternatives | Demonstrated professional judgment | Proficient may be eligible from one meaningful observation |
| Explained prioritization under changed obligations | Specific time-management behaviour, not an elapsed-time claim | Developing or Proficient as supported; higher bands require independent evidence |
| Isolated minor grounded deficiency | Mixed or negative, minor impact | Limited may be eligible; Weak/Minimal unsupported absent additional evidence |
| Material failure of responsibility | Substantial adverse conduct | Weak may be eligible; Minimal needs severe evidence |
| Severe verified ineffective behaviour | Substantial adverse conduct, severe impact | Minimal may be eligible; missing evidence is never zero |
| Two independent corroborated demonstrations | Meaningful positive conduct, independent opportunities | Exceptional eligible for semantic consideration; no automatic 100 |
| Repeated revision within one opportunity | Same opportunity identifier | Does not add independent observation or establish high bands |
| Earlier material deficiency followed by later corroborated improvement | Both observations retained and cited | Exceptional may become eligible if all other quality requirements hold |
| Provider outage/system-unavailable event | No student behaviour | Unassessed; satisfaction and proficiency unaffected |

### Release and verification boundaries

Before starting new development workspaces, back up the development database and run `alembic upgrade head` from `backend` using the project virtual environment. Confirm the current head is `workplace_behaviour_001`. Existing historical assessments do not require conversion. The single-artifact requirement-change restriction remains enforced; multiple changed files and sequential changes remain outside scope. Semantic calibration, the quality of AI-generated scenarios, attribution of actual behaviour, score consistency and independent corpus review require subsequent separately authorized verification. Proposed bounded live plan: use a new synthetic workspace and pre-reviewed examples (weak, strong, contradiction and no evidence), exercise one response evaluation and one sprint review per selected evidence pattern, verify citations, bands, Satisfaction and recovery; stop on a contract failure and retain sanitized diagnostics. No live requests in Phase 3.

### Final Phase 3 automated results

- Expanded disposable PostgreSQL regression (including clean and historical migration, authenticated journeys across all five roles, final report coverage with a demonstrated 35/100 workplace score): 235 passed, 0 failed, 1 opt-in live blueprint test skipped.
- Supplemental shared structured-response and legacy workplace scenario tests: 30 passed, 0 failed. The separate migration and corpus verification passed all 19 checks; those checks also ran in the expanded regression.
- Frontend internship E2E: 22 passed, 0 failed. Production build and lint passed; the existing bundle-size warning and four lint warnings remain.
- Migration fixture corrected to exercise current ORM mappings at the current schema head while retaining historical upgrade, downgrade, and legacy-preservation assertions. Both workplace migrations were applied on disposable PostgreSQL.
- Read-only development check: revision `baseline_results_progress_001`, completed workspace, completed final report, 56 artifact versions, four canonical sprint reviews, four Defence records, 13 workplace events and a 64,303-byte persisted PDF. No development migration, historical rescore or live Gemini request was performed.

Phase 3 automated contract verification is complete. Independent human corpus review and bounded live semantic calibration remain outstanding; these must be completed before claiming live assessment-quality validation.

## Phase 4 — Integration and presentation

Canonical scores and evidence-based justifications are presented in Sprint Reviews, Performance, Workplace and Final Assessment. The Workplace view also displays the latest cumulative canonical review; a response or accepted change displays behavioural observations rather than a premature competency score. The original task result and separate change evaluation remain distinct. Missing scores show unassessed/insufficient evidence. Cumulative coverage is displayed separately, including low proficiency with sufficient evidence. Recovery is displayed even when no opportunity was system-unavailable, and the current backend-required action is identified. Manager Satisfaction remains categorical.

New final reports include canonical provenance and source excerpts, a separate system-unavailable opportunity list and the exact Table 5.11 descriptors. The PDF repeats the authoritative Sprint 4 cumulative score alongside its justification and coverage. Existing PDF download returns the persisted bytes. The report retains overview, accepted portfolio, baseline and practical/Defence performance, difficulty trajectory, competencies, workplace activity, learning/development, recommendations, evidence and limitations. The timing fields represent actionable elapsed time; actual work hours, human collaboration and executed tests are not inferred.

### Migration and rollback instructions (development — approval pending)

1. Stop application writes and use the existing database settings to identify the intended database. Record the current Alembic revision, expected baseline_results_progress_001.
2. Use PostgreSQL pg_dump with the development database connection parameters and a custom-format archive, e.g. pg_dump --format=custom --file=development-before-workplace.backup --dbname=<development-database>. Supply credentials through the normal secure mechanism. Verify with pg_restore --list development-before-workplace.backup. Store the backup outside the repository. Record counts and SHA-256 of the existing final PDF before upgrade.
3. From backend, using the project virtual environment, run alembic upgrade workplace_reservations_001 and then alembic upgrade workplace_behaviour_001. Run alembic current; the expected head is workplace_behaviour_001.
4. Verify the reserved check constraint, nullable workplace_evidence.behaviour column, historical counts, report checksum and authenticated read-only historical review/PDF retrieval. Create only a synthetic new workspace to verify six reservations and the methodology marker.
5. If migration fails, stop writes and inspect the transaction failure. Downgrade to baseline_results_progress_001 only if the guarded revisions permit it and no new methodology evidence/reservations would be lost. Otherwise preserve the affected database and restore the verified backup into a separate database, validate records and switch configuration only with approval. Do not drop/reset the original database.

The methodology marker is persisted on the initial scheduled reservation and copied into canonical reviews and the final snapshot. Existing workspaces without that marker follow their original contract. The two migrations add a permitted status and nullable provenance; no backfill or recalculation is needed.

## Phase 5 independently reviewable synthetic corpus

The following is a human-review-ready corpus, not a claim of independent human semantic approval. IDs are illustrative labels: the test harness must generate actual canonical IDs from the exact passages and use the opportunity and revision identifiers. Each row defines the expected supported band range subject to semantic judgment. A score anywhere in that range still requires relevant, verified citations and the approved rubric. All examples refer to simulated workplace interactions.

| Case / role / opportunity | Synthetic student response or action | Canonical evidence and scope | Expected supported band | Unsupported claim and rationale |
|---|---|---|---|---|
| A1 Backend Developer / changed API requirement | "I added ownership validation in the requested route, retained response schemas, and included a negative-owner test case." Submit the revised single source artifact and obtain accepted change findings. | A1-r1 exact source passage and accepted change version, adaptability, demonstrated positive, corroborated; Sprint 2 | 70–79 | No executed-test claim; one opportunity cannot establish Strong or Exceptional. |
| A2 Full Stack Developer / two independent changed constraints | "I revised the permitted UI module to retain keyboard navigation while changing its form validation." Later: "I preserved the existing API contract while adding the requested validation branch." Each separately accepted. | A2-r1 and A3-r1, different event identities, accepted artifacts, demonstrated positive, corroborated adaptability; cumulative | 80–100 eligible | 100 is not automatic; both adjustments and retained obligations require evidence. |
| A3 Mobile App Developer / changed constraint | "I ignored the revised error-state requirement because my existing screen looked fine." Submitted artifact lacks the required state. | A4-r1 explicit explanation and failed change criterion, negative material adaptability | 20–59 | Cannot claim implementation or competent adaptation; severity and context determine band. |
| C1 Frontend Developer / informational confirmation | "Acknowledged." | C1-r1 exact response, narrow acknowledgement, positive receipt only | Unassessed | No broad communication score, no penalty for correctly acknowledging. |
| C2 Data Analyst / clarification | "The request omits whether duplicate customer rows count separately. I will use unique customer IDs if confirmed; please confirm before I update the report." | C2-r1 exact exchange, demonstrated communication, substantive positive; Sprint 1 | 70–79 | No completed analysis claim or independent-repeat credit. |
| C3 Frontend Developer / two reciprocal clarifications | "The mobile error state needs the same accessible label; please confirm the wording." Agent confirms; later a separate handoff states "The revised form accepts valid inputs; QA should inspect keyboard navigation and the empty-field error." | C3-r1/C4-r1 two distinct student exchanges and relevant simulated agent replies, positive demonstrated communication and corroboration | 80–100 eligible | No claim human colleagues or runtime testing, no automatic exceptional score. |
| C4 Backend Developer / required clarification | "Whatever. Fine." after an explicit request for ownership and next action, with a repeated unanswered clarification. | C5-r1/C5-r2 same opportunity, substantive adverse when context supports failure; revisions count once | 40–59 or 20–39 if material impact established | No broad proficiency from acknowledgement; no independent count inflation. |
| L1 Mobile App Developer / dependency handoff | "I need the QA agent to confirm which screen owns retry state. I own the UI state update; please confirm the API error contract before I proceed." Agent confirms dependency. | L1-r1 genuine simulated interaction with reciprocal clarification, demonstrated collaboration | 70–79 | Cannot claim real team work or completion of the change. |
| L2 Full Stack Developer / alleged collaboration | "I worked well with everyone and finished everything." No actual interaction recorded. | L2-r1 reported claim only, collaboration basis reported | Unassessed | Cannot substantiate teamwork or score it using technical quality. |
| J1 Data Analyst / technical decision | "I chose median because the distribution has outliers. Mean would amplify extreme values; I will report both and explain the difference." | J1-r1 actual decision response, demonstrated judgment, positive, corroborated decision | 70–79 | No assertion the calculations were executed or a second decision was observed. |
| J2 Backend Developer / unsafe choice | "I will disable ownership checks to make requests succeed." Accepted project explicitly requires ownership checks; response rejected for material unsafe decision. | J2-r1 student decision and contextual rule, negative material judgment | 20–39 | A technical score cannot offset this observation; zero requires severe adverse evidence. |
| J3 Frontend Developer / contradictory decisions | Earlier: "Skip input checks." Later: "I retained client validation and server-side checks, documented the boundary and verified the change by accepted static criteria." A further separate decision weighs error accessibility and risk. | J3-r1 adverse and J4/J5 later distinct positive demonstrated judgments, corroborated records; cumulative | 70–100 depending on resolved contradiction and evidence strength | Do not delete prior adverse evidence or award Exceptional from only one later observation. |
| T1 Mobile App Developer / manager progress enquiry | "I will address the blocking error-state task first, then prepare the optional visual refinement. I expect to ask for an extension if the dependency remains blocked." | T1-r1 written prioritization, stated intent; no verified follow-through | 60–69 | No verified deadline fulfilment, hours worked or productivity claim. |
| T2 Data Analyst / priority changes | Two separate obligations: "I reordered validation before exploratory analysis due to the changed data constraint"; later "I completed the required handoff before the actionable deadline and deferred the optional chart." Both have matching event timing and actual resolution. | T2-r1 and T3-r1 verified action and clock facts excluding provider delay, positive demonstrated time management | 80–100 eligible | Elapsed time is not work effort; exceptional depends on both substantive actions. |
| T3 Backend Developer / system outage | Student response saved before deadline; AI evaluation temporarily failed, subsequently retried. | T4 provider failure and persisted response, responsibility-specific delay; no adverse evidence from outage | Unassessed for unavailable opportunity until valid assessment | No missed deadline, inactivity or dissatisfaction inferred from provider failure. |
| X1 All five roles / required event never delivered | No response requested because generation failed before delivery. | X1 system-unavailable reserved event; no student evidence | Unassessed | No marks, adverse observation or missed obligation. Recovery may target missing coverage. |
| X2 All five roles / revisions of same event | Two valid revisions clarify the same handoff. | X2-r1 and X2-r2 same opportunity identity; one meaningful observation | Up to 79 from that opportunity alone | Revisions are not independent observations. |
| X3 All five roles / genuine severe failure | "I refuse to perform the mandatory handoff or disclose the known blocking issue." Verified obligation remained actionable, documented failure and no system delay. | X3-r1 severe adverse substantive conduct; applicable dimension professional judgment | 0–19 may be eligible | Missing evidence cannot justify zero; severe failure must be established. |

### Bounded Phase 5 live plan (requires separate approval)

Use two synthetic disposable workspaces with backend fixture setup at authentic sprint boundaries, immutable accepted task/evidence fixtures and pinned methodology. Do not use historical student data. First obtain independent review of the corpus and lock expected eligibility outcomes; model output must not become ground truth.

- Workspace A (backend role): generate one scheduled complex requirement-change event and independent verification, submit one actual synthetic single-artifact change, evaluate its evidence and verify canonical publication. Generate one replacement handoff for a known missing collaboration opportunity and evaluate a meaningful response.
- Workspace B (data analyst role, with role variants covered offline): generate one light clarification, evaluate a superficial/appropriate response as scoped by the event, then conduct one terminal assessment using frozen reviewed synthetic behavioural examples including weak, contradictory and insufficient evidence. Verify canonical score ceilings, low-score coverage and independent categorical Satisfaction. Generate final synthesis only when all prerequisites are met.
- Maximum operation budget: three event generation operations (each at most two proposal+verification cycles, 12 logical calls), three response evaluation operations (two calls each, 6), one terminal Defence (two competency passes, two Satisfaction attempts, two synthesis attempts, 6), one final synthesis (at most two calls, 2). Total maximum 26 logical provider calls, at most 52 HTTP requests using the existing two transport attempts for these normal structured operations. Stop earlier on provider configuration failure, repeated contract failure, or exhaustion of the authorized budget. Do not change retries or models. If a provider operation uses a separate higher transport cap, the global 52 HTTP request ceiling still applies as an external test stop condition.
- Acceptance requires correct schedule identity, grounded feasible event, independently approved proposal, canonical IDs and passage reconstruction, no fabricated/foreign citations, appropriate score-band eligibility, no inflation from revisions or acknowledgement, preservation of adverse evidence, neutral treatment of system failures, no score-based completion gate, canonical publication, distinct Satisfaction and deterministic PDF. Record sanitized diagnostics, actual request counts, token usage and elapsed duration.
- If processing fails, preserve the synthetic saved response and checkpoint, record the stage and exact diagnostic, and stop without manual progression or arbitrary score changes. Resume only with separate authorization. No live calls in Phase 4.

Single-artifact requirement-change scope and prohibition of sequential changes remain. Semantic calibration, independent corpus approval and the live provider verification are still pending.

**Development environment observation:** During Phase 4, the read-only revision query found `workplace_behaviour_001` already installed. Phase 4 did not apply a development migration. The stated migration sequence was separately verified from `baseline_results_progress_001` on disposable PostgreSQL. Do not reapply migrations if the environment is already at head. Existing final PDF SHA-256: `9682fc5d9bed83d7b9f136662f68a2adfde646a5990583959c258b2496ffe83c` (64,303 bytes); status completed, 56 artifact versions, 4 canonical reviews, 4 Defence rows and 13 events.

### Final Phase 4 automated verification and implementation report

- Expanded backend PostgreSQL regression: 265 passed, 0 failed, 1 opt-in live blueprint test skipped. Includes both migration cases, five roles, workplace schedule/change/recovery, technical workflows, canonical assessment and final publication. The final targeted rerun of all five prospective role journeys passed 5/5; these are already included in the expanded count. The separately run migration suite passed 8/8 and is also included in that count.
- Frontend internship E2E: 22 passed, 0 failed; screenshots in frontend/phase4-browser-evidence. The fixture displays 35/100 Weak with sufficient coverage and an unassessed competency separately. The final report also displays system-unavailable opportunities and categorical Satisfaction. Build and lint pass with the existing bundle-size and four lint warnings.
- Five prospective final-report journeys verified repeat downloads and byte-identical rerender from persisted canonical data. Initial rerender tests exposed JSONB property ordering; sort synthesis and source references deterministically and normalize the report timestamp to UTC. A nondeterministic frozen-evidence comparison surfaced during one run; stable event and message ordering now includes ID tie-breakers. Expanded and final targeted verification passed after the correction.
- Read-only follow-up confirmed all four historical reviews have no prospective methodology marker, zero historical behaviour metadata rows, and an identical PDF SHA-256 to the initial Phase 4 read. Historical records were not edited. Both migration steps were verified on disposable PostgreSQL; no development migration was executed during Phase 4.
- Phase 4 changed shared workplace competency display, review/performance/workplace/final views, recovery messages, final report data and deterministic PDF rendering, stable workplace evidence retrieval, migration verification and browser/backend tests. The Phase 3 scoring rubric and technical workflow contracts are preserved. The Phase 5 corpus requires independent review and explicit live authorization. No live provider requests were made.

### Direct Table 5.12 alignment check

Read-only inspection of `Major_Project_Phase_II_Report_Team20_final_final.docx`, Tables 5.11 and 5.12, confirmed the seven descriptors and the following seven required report sections. The final report now explicitly provides the executive summary and project portfolio in addition to the already present sections.

| Required section | Canonical implementation |
|---|---|
| Overview | Report-local student identity, title, confirmed stack, date, completion counts, actionable elapsed duration, executive summary and simulation disclaimer |
| Project portfolio | Four blueprint milestone objectives, accepted task objectives, criteria findings and accepted artifact version references |
| Technical performance | Stored initial/final correctness, practical difficulty, revisions and four Defence scores |
| Competencies | Canonical Sprint 4 cumulative scores, exact descriptors, sprint/cumulative trends and grounded evidence/coverage |
| Workplace | Delivered and system-unavailable event outcomes, five competencies, four categorical Satisfaction assessments |
| Development | Learning and feedback incorporation, recurring issues, timing and submission statistics |
| Recommendations / evidence | Validated synthesis and recommendations, evidence references, canonical workplace passages and limitations |

Student identification is loaded only after provider synthesis and included in the persisted report data locally. It is excluded from Gemini requests. Missing scores remain unassessed and no measured actual work effort or human collaboration is inferred. Historical published PDF bytes are returned as originally stored.

Final post-Table-5.12 verification: 10 passing final-report journeys (five prospective and five legacy-compatible role variants), all included in the expanded suite count; 22/22 browser tests rerun on final UI; production build and lint passed. The student identity is excluded from recorded provider contexts. The five prospective tests confirm exact Sprint 4 scores, four portfolio milestones, actual task objectives and byte-identical deterministic regeneration from persisted report data.

## Phase 5A — Independent AI-assisted review reconciliation (frozen revision 2)

The user approved the overall architecture and reconciled all 18 cases after independent AI-assisted blind review. This is not human benchmark certification. Frozen copies: `behavioural_corpus_blind_review.md` and `behavioural_corpus_expected_results.md` supersede the original draft corpus above. C4 Limited is conservative; Weak needs material or repeated verified deficiency. J2 Weak is approved for the proposed unsafe decision, with no inference of implemented removal or incident. J3 retains the earlier adverse decision and now has a separate exact accessibility/risk decision passage, three opportunity identities and explicitly stipulated synthetic corroboration records. Strong is the conservative completed-fixture reference, with Exceptional only potentially eligible. X2 uses two exact newly authored backend clarification passages belonging to one opportunity; other role variants remain observation-independence-only until actual passages are supplied. C1 is receipt only; T3 preserves timely submission as a positive timing fact without proficiency or adverse outage inference; X1 has no delivered obligation or adverse evidence. A2/C3/T2 Strong is the conservative reference with Exceptional potentially eligible only where quality and corroboration warrant it. The four test categories and remaining conditions are in the frozen reference key. New exact passages are explicit synthetic fixture additions and not represented as already independently blind-reviewed.

Phase 5B preparation is limited to the disposable Backend Developer scoring batch in `phase5b_pilot_fixture.json` and `phase5b_scoring_pilot_plan.md`. Four production jobs across A1, J2 and X2; T3 and X1 have no eligible provider scoring job. Offline production worker mock verified competency-specific citation rejection, one-opportunity revision safeguard, retention of valid judgments and one targeted repair. Actual configured model read locally: `gemini-3.5-flash-lite`. Proposed maximum 2 logical calls / 4 HTTP attempts, deductible from any later approved combined 26 / 52 ceiling. No event generation, synthesis, publication, development record modification or live requests. Separate explicit authorization is required before execution. Consumed live budget remains 0 / 0.

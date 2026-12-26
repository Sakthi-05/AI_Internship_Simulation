# Phase 5B — Backend-constrained behavioural score selection

## Contract and eligibility

The behavioural-facts-v1 source identities, facts, indicator options and deterministic factual narratives remain authoritative. The new score-selection contract is behavioural-band-placement-v1. The previous provider selected an unrestricted score and band, and both saved Communication proposals chose 85 Strong despite a single independent opportunity. The validator correctly rejected both; the provider's internal rationale is unknown.

Each job now receives an ordered list of eligible_bands with a zero-based choice, band name, inclusive lower and upper bounds, and position_max. These are derived against the complete meaningful competency/scope inventory by applying the existing rubric gates at each band's lower bound (the gates are constant across each band). Negative classifications require grounded adverse/mixed evidence; Minimal needs severe adverse evidence and Weak needs material or repeated adverse evidence. Proficient requires effective demonstrated behaviour. Strong requires two effective independent opportunities and corroborated demonstration; Exceptional additionally needs two independent positive demonstrated opportunities and later corroborated improvement after material/severe adverse evidence. A wholly adverse material rejected professional decision without effective counterevidence remains restricted to Weak or, if severe, Minimal. Revisions share the same opportunity identity.

The provider returns job_id, band_choice, position, fact_ids and indicators. The choice selects an offered entry; position is an integer offset from its lower bound, from zero through position_max inclusive. The canonical score is lower + position, with no rounding or weighted aggregation. For a sole band, choice is zero; the provider still interprets evidence and selects the offset and indicators. Null choice and position with empty selections represent insufficient evidence when allowed. A material rejected professional decision cannot be left unscored. Scores are never clamped, and invalid choices/positions trigger targeted repair. All selected facts and indicators are revalidated against their exact scope and the existing rubric gates. An offered band establishes scope-wide eligibility only; it does not guarantee the selected citations meet the rubric or that the semantic quality warrants that band. The backend records the placement metadata and reconstructs it during canonical validation. Historical records without placement metadata retain their existing contract.

| Band | Inclusive score range |
|---|---|
| Minimal | 0–19 |
| Weak | 20–39 |
| Limited | 40–59 |
| Developing | 60–69 |
| Proficient | 70–79 |
| Strong | 80–89 |
| Exceptional | 90–100 |

The behavioural-only compact provider schema has 779 bytes using sorted, compact UTF-8 JSON, SHA-256 7861629fc7b72e140276e387a9a18f28b06b70b0b5551538980b2a3ec49d6dc0. It uses fixed integer/null fields and static fact/indicator structures. Per-job choices are payload data, not dynamic schema branches.

## Offline replay

Both immutable j3 proposals of 85 Strong remain invalid under the original contract with strong_band_requires_independent_opportunities. The original proposal cannot be parsed as the new contract either. A separately constructed offline specimen selects choice 1 (Proficient), offset 6, and grounded fact/indicator selections, yielding 76. This is an illustrative contract test, not provider output or a published score. Invalid choice 2 and offset 15 are rejected. All six frozen corpus/fixture file hashes and previous pilot telemetry hashes are checked without modifying those files.

## Final proposed live verification (requires separate authorization)

Use the same frozen synthetic Backend Developer fixture, phase5b_pilot_fixture.json. Verify corpus checksums, fixture identity, model gemini-3.5-flash-lite, compact schema digest, synthetic-only records and no database access before sending a request. Use only the production competency worker.

| Job | Scope | Eligible choices | Permitted canonical facts |
|---|---|---|---|
| j1 Professional Judgment | Sprint 4 | 0 Weak 20–39 | bf:09f30a1e46d124826a0d99c0 |
| j2 Adaptability | Cumulative | 0 Developing 60–69; 1 Proficient 70–79 | bf:54a10b12979d65a830477b7a |
| j3 Communication | Cumulative | 0 Developing 60–69; 1 Proficient 70–79 | bf:391ea106b33a23119f4e6f01, bf:fa6a9411d4111e4ca831566d |
| j4 Professional Judgment | Cumulative | 0 Weak 20–39 | bf:09f30a1e46d124826a0d99c0 |

Three competencies produce four jobs because Professional Judgment is assessed in both sprint and cumulative scopes. X2 revisions remain one independent opportunity; T3 Time Management and X1 Collaboration remain unassessed. The reference expectation for J2 is Weak and for Adaptability and Communication Proficient, subject to defensible semantic variation within eligible bands. No exact mark is required.

Maximum two logical calls, four HTTP attempts including transport retries, one initial batch and at most one targeted repair for invalid or missing judgments. Previously accepted judgments are retained. Stop on preflight failure, provider configuration error, repeated validation failure, integrity/privacy exception, unexpected persistence or budget exhaustion. No event generation, terminal synthesis or final publication. No retry solely due to reference-score disagreement. Record proposals and accepted choices, offsets, scores, indicators, facts, independent counts, coverage, factual accuracy, diagnostics, requests, token usage and elapsed time. Successful completion requires all four judgments, preserved factual precision and grounded bands, null unassessed records, and unchanged frozen evidence and telemetry.

Current residual combined ceiling is 21 logical calls and 47 HTTP attempts; no calls were consumed in this offline work. Reserving this pilot's maximum leaves 19 logical / 43 HTTP for wider integrated verification. Deduct actual consumption after the separately authorized pilot.

## Limitations

Eligibility is an evidence-based outer bound. A model still must select appropriate indicators and support its chosen band with citations, and can produce invalid selection indices or semantically debatable marks. Scope-level eligibility uses all meaningful facts; in unusually large inventories the citation cap can make an otherwise eligible band impractical to support, and canonical validation will reject inadequate selections. The change does not certify semantic precision or live provider compatibility. Phase 5B remains open until separately authorized live verification succeeds.

## Automated verification

Expanded backend regression against disposable PostgreSQL: 297 passed, 0 failed, 1 skipped (opt-in live blueprint test). After adding the single-band endpoint/null test and the targeted invalid-choice repair case, the focused behavioural suite was rerun: 53 passed, 0 failed, 0 skipped. The expanded run preceded those two additional tests; the production implementation was unchanged between runs. The disposable PostgreSQL process was stopped and its tracked directory restored. No development database or live Gemini operation was used.

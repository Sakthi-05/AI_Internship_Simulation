# Step 1.8 · AI question generation and independent verification

Reviewed the Gemini provider and mock abstraction, model retry behavior, private baseline snapshots and deterministic allocation plan. Added `baseline_generation.py`, extended `baseline_snapshot.py` with a slot link and configured the existing transport for the v2 request size.

## Contracts and controls

The generator receives only canonical role/domain, normalized technology assignments, slot descriptors and applicable skill definitions. It supplies a slot ID, prompt, four options, one answer key, an explanation and optional secondary skill IDs. Role context and skill descriptions are untrusted data. The backend joins each exact unique slot and derives order, skill, complexity, tier and weight. It rejects malformed JSON, extra fields, wrong counts, repeated slot IDs, invalid option keys, duplicate option/prompt text and invalid secondary references.

The verifier uses a separate request for the full 24-question set. The declared keys are withheld from that request. For every slot the verifier must independently identify the same key and approve correctness, explanation, clarity, relevance, complexity and uniqueness. Any nonapproval, missing slot or mismatched key prevents publication. The operation permits one initial generation and up to two corrective generations of the complete set. Raw question JSON is private and v2 provider-response debug logging is disabled. The Gemini v2 request uses a separate system instruction, an 8,192-token output allowance and a 45-second transport timeout within a 150-second operation deadline. [Gemini generateContent request reference](https://aistudio.google.com/api-reference/generate-content/generate-content)

## Verification and acceptance

Focused mocked generation tests passed, including retry, duplicate text, invalid keys, incorrect response shape, verification inconclusive, timeout and mock-provider rejection. The final suite adds an HTTP transport shape test. PostgreSQL and Edge acceptance used controlled provider fixtures. No Gemini key was configured, so latency, tokens, quota and live question quality were not measured. Provider transport errors and incomplete review remain recoverable; there is no production mock fallback.

The execution environment and final regression commands are recorded in the [Phase 1 completion report](PHASE_01_COMPLETION_REPORT.md).

# P0-05 live baseline assessment report

**Result: LIVE BASELINE ACCEPTANCE PASSED — single live model execution.**

Executed on 27 December 2026 using only the configured Gemini API and the
configured model `gemini-3.5-flash-lite`. Exactly **one** live baseline
generation operation ran, consisting of **two** provider HTTP requests:
one question-generation request and one independent-verification request.
No other live AI requests were made.

## Execution scope

| Item | Value |
| --- | --- |
| Track / stack | Frontend Developer, predefined stack: HTML, CSS, JavaScript, React |
| Approved skills | 4 skills, each self-rated 1 |
| Assessment version | `baseline-v2.3`, scoring `3.0.0` |
| Live provider model | `gemini-3.5-flash-lite` |
| Live requests | 2 HTTP POST requests, both HTTP 200, no transport retries, no correction cycles |
| Database | Fresh disposable PostgreSQL 18 database `aiwse_phase16_test` on 127.0.0.1:55472 |
| Career-goal approval | Deterministic existing test helper through the real onboarding route (no provider call) |
| Blueprint generation | Not executed (P0-06 scope and would require another model call) |
| Evidence directory | `.p005-live-20261227/` (`journal.jsonl`, `evidence.json`, `live_summary.json`, logs) |

## Live provider requests

| # | Stage | Model | HTTP | Finish | Latency | Prompt tokens | Candidate tokens | Total tokens |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: |
| 1 | Question generation | `gemini-3.5-flash-lite` | 200 | STOP | 12.359 s | 5,460 | 7,058 | 12,518 |
| 2 | Independent verification | `gemini-3.5-flash-lite` | 200 | STOP | 4.531 s | 12,139 | 2,250 | 14,389 |
| **Total** | | | **2/2 200** | | **16.890 s** | **17,599** | **9,308** | **26,907** |

Both requests targeted
`https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent`.
A provider guard blocked any other URL, model, stage or extra request.

## Baseline generation validation

- Exactly 24 distinct MCQ IDs and 24 distinct non-empty prompts.
- Every question has options A, B, C, D (four distinct non-empty choices) and
  exactly one correct option that exists in its options.
- Skill coverage: all four approved skills are covered (7, 7, 5, 5 questions).
- Role and stack context: generation and verification requests carried
  `role_id=frontend_developer`, `domain_id=web_development`,
  `assessment_version=baseline-v2.3`, 24 slots, and technology IDs
  `html`, `css`, `javascript`, `react`, matching the confirmed stack.
- Difficulty allocation: 17 FOUNDATIONAL (weight 1), 4 APPLICATION (weight 2),
  3 ANALYTICAL (weight 3); maximum weighted marks 34; target levels 1/3/5
  match the 24 allocation slots exactly.
- Every question has `verification_metadata.verdict = APPROVED` from the
  independent verification pass. All 24 were generated in cycle 1.
- Semantic review: the questions are role-relevant beginner-to-advanced
  HTML/CSS/JavaScript/React items (for example HTML root/hyperlink elements,
  CSS id selectors and spacing, JavaScript `const`/`typeof NaN`, React props
  and hooks, CSS Grid, array filtering, render performance trade-offs).
  Distractors are plausible and options are distinct. Answer positions are
  A=12, B=5, C=6, D=1.

## Answer lifecycle, timer and confidentiality

- Start returned 24 public questions with four options each; no
  `correct_option_id` or `explanation` appeared in the start response,
  refresh response, status response or active attempt response.
- Result access before submission returned HTTP 409.
- A second synthetic student received HTTP 404 for attempt read, answer write,
  submit, result read and result continuation.
- An answer write with an extra client field (`correct`) was rejected with
  HTTP 422.
- Autosave: 18 selections were saved (10 initially correct, 8 initially
  incorrect). Question 11 was changed to its correct option using the
  optimistic `expected_saved_at` timestamp. Refresh and logout/login restored
  the same 18 selections and the same deadline.
- Timer: `started_at` to `deadline_at` was exactly 1,800 seconds. Refresh and
  re-login did not reset the deadline. The live attempt was submitted early;
  exact-boundary expiry enforcement was verified separately by the offline
  expiry tests and countdown browser flow.
- Submission produced one canonical result. Repeated submit and repeated
  result retrieval after login returned the identical result.

## Deterministic scoring and classification

Independent calculation from the persisted snapshot and saved selections:

| Metric | Expected | Persisted result |
| --- | ---: | ---: |
| Correct / Incorrect / Unanswered | 11 / 7 / 6 | 11 / 7 / 6 |
| Weighted earned / maximum | 11 / 34 | 11 / 34 |
| Weighted percentage | 32.3510... → `32.3529` (4 dp, half-up) | `32.3529` |
| Initial difficulty | BEGINNER | BEGINNER |

The per-question review matched every selected option and correctness flag.
Skill observation assigned counts summed to 24, weighted marks summed to 34,
and earned marks summed to 11. Submission reason was `early`. History and
handoff returned the same result and difficulty.

## Results display and progression

A real browser flow ran against the live backend and disposable database with
zero provider requests:

- Sign-in restored the student, and the saved results page displayed
  `32.35%`, `11 / 34`, difficulty `beginner`, counts `24 / 11 / 7 / 6`, and
  24 answer-review items.
- The `Continue to internships` action returned HTTP 204 and navigated to
  `/internships`, where the "Your internship awaits" heading appeared.
- The browser network log contained no `POST` to baseline or blueprint
  preparation endpoints.
- After continuation: eligibility returned HTTP 200 with the same attempt ID
  and `BEGINNER`; the Frontend framework returned 4 sprints with 5 slots each;
  configuration `pending_baseline_result_id` was cleared. Project blueprint
  generation remains the P0-06 next stage.

## Issues faced and recommended fixes

### Test-harness issues (no production defect)

1. **Wrong plan field path in the live harness.** The harness read
   `slot["skill"]["self_rating"]`; the allocation plan stores `self_rating`
   on the slot. Fixed to `slot["self_rating"]`. The persisted attempt was then
   resumed, so no second live generation request was made.
2. **HTTP 204 parsed as JSON.** `checked()` always called `response.json()`,
   but `/result/continue` returns 204 with no body. Fixed by asserting the
   status code directly. Recommended: keep explicit status checks for 204
   responses in live harnesses.
3. **Browser login race.** The browser script navigated before the sign-in
   request completed. Fixed by waiting for the URL to leave `/login`.
   Recommended: wait for the post-login state change before navigation.

### Product observations and recommended improvements

1. **Output-token headroom is small.** Generation used 7,058 candidate tokens
   against the 8,192 `maxOutputTokens` setting (about 86%). Complex custom
   stacks could hit `MAX_TOKENS`, which is treated as malformed output and
   triggers correction cycles. Recommended: raise the weighted-baseline output
   budget or monitor `finishReason=MAX_TOKENS` for other tracks/custom stacks.
2. **Answer-key position skew.** Correct options were A=12, B=5, C=6, D=1,
   even though the prompt asks for varied key positions. This does not violate
   the current contract, but a soft post-generation balance check or stronger
   corrective feedback is recommended if answer-position balance is required.
3. **Independent verification uses the same model.** The independent verifier
   is a separate prompt and pass, but it runs on the same Gemini model.
   Recommended: later P0-03A work should evaluate cross-provider verification
   and a manual sample review for stronger independence.
4. **Correction and failure paths were not exercised live.** Both requests
   returned HTTP 200 on cycle 1 with no retries or corrections. The earlier
   P0-04 HTTP 503 issue did not recur in this single sample. Recommended:
   retain bounded correction/retry tests offline and add controlled failure
   checks during P0-03A resilience work.
5. **Live coverage is one track/stack mode.** This execution intentionally
   used only one live model execution on the predefined Frontend stack. The
   harness can be reused later for other tracks and custom stacks when more
   live runs are permitted.

## Integrity

- Live provider requests: **exactly 2**, both to the configured Gemini model
  and endpoint. No Gemini secondary, OpenAI, Ollama or other provider was used.
- All writes used the disposable PostgreSQL database. The real application
  database and historical records were untouched. No commit or push was made.
- Added files for this task: `backend/tests/p005_live_check.py` (opt-in guarded
  live harness), `frontend/tests/p005-live-browser.mjs` (live results UI
  check), and `.p005-live-20261227/` evidence artifacts.
- No production source code was changed for this live execution.

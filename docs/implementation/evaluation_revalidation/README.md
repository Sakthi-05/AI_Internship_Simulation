# Evaluation revalidation

For the subsequent numerical-scoring continuation, including the offline-only versioned rubric and its limitations, see [Numerical calibration](NUMERICAL_CALIBRATION.md). The historical results below remain unchanged.

Historical observations remain in `backend/tests/phase8_observations.json`, `phase81_holdout_observations.json` and `phase81_revision_observations.json`. They use provisional coding-agent references, not independent human judgments. Follow-up and repeated observations are retained separately and are not independent first-attempt cases.

The evaluator retains backend-derived outcomes and a holistic model-generated score. Existing task criteria provide neither numerical weights nor partial-credit states, so introducing invented weights would change the approved assessment semantics. The current change clarifies criterion-first calibration without claiming deterministic scoring or semantic verification.

Treat all new live runs as preliminary unless labels have been independently reviewed and frozen in advance. Never use historical development cases as a new held-out estimate. Record provider failures and unfinished cases rather than excluding them silently.

## Root cause and architecture

The original evaluator already resolved outcomes in backend code: unmet mandatory criteria yield `CHANGES_REQUESTED`, outstanding assigned improvements yield `CONDITIONALLY_APPROVED`, and all criteria passed yields `APPROVED`. Scores are generated holistically by the model, validated to 0–100, and do not override those decisions. The historical premature approvals were upstream criterion-classification errors: DA-01's missing worked example and H-FS's missing visible empty state were marked passed. MO-01's unrelated text was instead scored as changes requested. Historical score differences are provisional reference comparisons, not proof of a unique scoring error or of a human gold standard.

The retained invalid-artifact incident involved a completed unrelated evaluation containing an internal validation diagnostic. A read-only aggregate query confirmed one such persisted outcome; the exact original invalid artifact field is not known. The preceding targeted fix constrained provider paths, categories and criterion IDs, guarded invalid-response reclassification and retained bounded recovery. Existing canonical student data was not rewritten. `.env.example` was formerly excluded by both the blanket `.env.*` path rule and the extension allowlist; an exact-file exception now preserves content checks and other archive restrictions.

This continuation makes two small changes. The prompt explicitly anchors scores and feedback to task criteria, distinguishes missing assigned improvements from extra suggestions, and retains static-evidence limitations. The visible-empty-state compatibility check now requires a UI cue and an empty-state phrase in the same cited excerpt. This structural check is necessary but does not prove semantic entailment. No score caps, new weights, secondary evaluator, automatic deductions or changes to canonical outcome rules were introduced.

## Results and provenance

The repository base is `fc77172dc6057c05ae57ef5e8848cc77ac126737` with uncommitted targeted changes. The new prompt SHA-256 is `60678be48bf83634d553fef62a6b2019f25e37e7023b295cecb79b0f3df9b028`. The blinded 40-record package SHA-256 is `0aa18a84041a0fec6267884c8468e7d970e5b47296c4ac1a52e02c2deb9fdf78`. These are synthetic task records, eight per role; some calibration cases share evidence with a revision and are not independent examples. Twenty-five are calibration records and 15 new task stems are unevaluated held-out candidates. All human judgments are blank. References and scores are not independent expert ground truth; reviewer adjudication is required before scoring the new package.

The historical 12-case aggregate combines distinct earlier experiments and one revision. It is included as a descriptive baseline only: 9/12 outcome agreement, 10 comparable scored pairs, MAE 11, RMSE 13.60, signed error +10, mandatory agreement 10/10, improvement agreement 8/10 and two incorrect full approvals. Its macro F1 is 0.589 across supported or predicted classes. Two unrelated cases were excluded from score error because their reference scores are null; one of those was incorrectly given a zero by the model and remains counted in the confusion matrix. Original raw files were not overwritten.

The later matched development rerun used five completed cases from the original six. It is not held-out and is not an independent human evaluation. Before versus after, exact outcome agreement was 3/5 versus 5/5; MAE was 15 versus 20 on four scored pairs; RMSE 16.58 versus 22.91; signed error +15 versus +20; mandatory agreement 4/4 versus 4/4; improvement agreement 3/4 versus 3/4. One previously incorrect full approval became conditional, and the unrelated document was classified as unrelated. However, BE-01 changed from 40 to 60 against provisional 25 and FS-01 from 40 to 50 against provisional 25. FS-01's improvement finding was incorrectly passed despite the correct overall changes-requested outcome. FE-01 scored 100 against provisional 95, and DA-01 scored 85 against provisional 70. The sixth case, BE-02, was not run after the request cap. These observations do not demonstrate improved score calibration.

The development run made eight actual HTTP requests: six HTTP 200 and two HTTP 503. Five of six planned cases completed; three extra requests were retries or structured corrections. Request median latency was 2,237.4 ms and nearest-rank p95 was 3,868.8 ms, across eight attempts. Successful responses reported 12,547 input and 2,336 output tokens. Token counts omit unsuccessful responses and are not a monetary cost estimate.

The separate repeatability run made 20 actual requests: 17 HTTP 200, two HTTP 503 and one HTTP 429. It stopped at 429. Four cases completed three repeats, FE-01 completed two and BE-02 completed none. BE-01 scores were 60, 65 and 60 (sample SD 2.89); FS-01 scores were 50, 50 and 50 (SD 0) but its improvement criterion differed in one repeat; DA-01 scores were 85, 85 and 85 (SD 0); MO-01 was unrelated and unscored in all three. FE-01 scored 100 twice and its third attempt failed validation. BE-02's first repeat was stopped by 429 and its other repeats did not run. The raw repeat file's `provider_authentication_failed` label for that first BE-02 repeat is a harness boundary artifact: its recorded HTTP status is 429, not 401; the harness has been corrected for future runs and the raw file remains unchanged. Successful repeat responses reported 35,668 input and 6,796 output tokens. Total for this continuation: 28 HTTP requests, 23 HTTP 200, four HTTP 503 and one HTTP 429.

The model name recorded in both new files is `gemini-3.5-flash-lite`. Native structured JSON uses `responseJsonSchema`, `maxOutputTokens=8192`, and no explicit temperature for this model family. There are up to two provider transport attempts and two local structured-contract attempts. A temperature omission does not imply deterministic output. The provider's underlying model revision and the original historical prompt fingerprint were not pinned, so before/after results may reflect provider or time changes as well as the prompt changes.

## Automated verification

The complete backend `python -m pytest tests -q --tb=short --disable-warnings` ran on disposable PostgreSQL: **784 passed**, 3,768 warnings, 250.00 seconds. It included the controlled lifecycle and existing security, adaptation and recovery tests. The complete frontend Node test collection reported **39 passed**, no skipped or failed, in 1.28 seconds. `npm run build` succeeded in 2.14 seconds with a warning about a JavaScript chunk larger than 500 KB. After adding the benchmark tools, the focused evidence and benchmark tests reported **14 passed**, 0.52 seconds. No test was disabled to obtain these results.

## Commands and review procedure

From `backend`, with the project virtual environment active:

```powershell
$env:PYTHONPATH = '.'
python tests/evaluation_revalidation_metrics.py
python -m pytest tests/test_evaluation_revalidation.py tests/test_phase82_evidence.py -q
```

`benchmark_blinded_40.json` is frozen. Two independent reviewers should grade copies without seeing model predictions, record criterion decisions, outcomes, scores and evidence notes, and obtain third-reviewer adjudication where needed. Do not regenerate or overwrite the frozen package. Once judgments for a partition are complete and locked, a new, explicitly live run can be made after checking quota and choosing an aggregate request cap:

```powershell
python tests/evaluation_revalidation_run.py HUMAN_GRADED.json held_out_unreviewed NEW_PREDICTIONS.json --cap 40
python tests/evaluation_revalidation_grade.py HUMAN_GRADED.json NEW_PREDICTIONS.json NEW_METRICS.json
```

The runner checks the frozen inputs and complete human judgments before contacting Gemini. It stops on authentication, permission or quota errors and persistent overload, and does not include judgments in model prompts. Each output must be new. The calibration partition can be run separately by replacing `held_out_unreviewed` with `calibration`. The historical development and repeatability scripts are `phase8_benchmark.py` and `evaluation_revalidation_repeats.py`; both contact Gemini and must use unique output paths and explicit caps. Do not rerun live experiments while the provider is returning 429.

## Limitations and next work

The requested independent held-out results, full 40-case reference assessments, report-ready ten-figure set, live up/down/unchanged adaptation matrix and broader repeatability experiment remain incomplete. Seven data-backed figures are supplied; missing plots are not replaced by fabricated data. The earlier observed single upward adaptation is not evidence for the two unobserved directions. The complete controlled lifecycle is not a live educational effectiveness study. No output establishes runtime execution, authorship, learning gain or employability. Restore provider capacity, complete independent grading and adjudication, and conduct a preregistered held-out study before drawing accuracy conclusions or claiming targets are met.

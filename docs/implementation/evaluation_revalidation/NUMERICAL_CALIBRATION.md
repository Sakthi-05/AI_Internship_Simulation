# Numerical calibration — provisional analysis and candidate rubric

## Status

The independently graded calibration and held-out experiments remain blocked. The frozen 40-case benchmark has no human judgments and the last live repeatability experiment stopped on HTTP 429. No Gemini requests were made during this continuation. The existing canonical evaluator and persisted scores remain unchanged; the new deterministic mechanism is an **offline candidate**, not the selected production scoring method. This avoids selecting weights or fitting a calibration model on unreviewed provisional scores.

## Diagnosis

The model's historical score is holistic while outcome resolution is criterion-based. BE-01 and FS-01 both had an unmet mandatory criterion, but their rerun holistic scores were 60 and 50 against provisional anchors of 25. BE-01's two criteria were marked unmet, suggesting holistic score generosity relative to those anchors. FS-01 also had an incorrectly passed improvement criterion, so its error combines criterion assessment and scoring uncertainty. DA-01 was correctly marked mandatory-passed/improvement-unmet but scored 85 against provisional 70; FE-01 scored 100 against provisional 95. These differences do not prove the provisional anchors are correct, and no independent reviewer assessed whether the task criteria deserve equal weight or whether each unmet finding merits partial credit. README claims and static code are not runtime execution evidence.

## Candidate rubric and safety

`backend/app/services/experimental_criterion_scoring.py` defines `criterion-equal-v1`. The rubric contains the criterion IDs, one integer weight unit per criterion, the total units and a SHA-256 fingerprint of the complete immutable task specification. It must be created before viewing a student's submission and frozen with that task. No existing task or historical evaluation has been migrated or overwritten. Until the candidate is selected and a reviewed persistence/integration design exists, it is not called by the production evaluator.

Each criterion has one of `passed`, `unmet` or `insufficient`, verbatim evidence, a justification, missing requirements and a credit value. Full satisfaction is 100; substantial, partial or limited supported work may receive 75, 50 or 25; demonstrably unmet work may receive zero. Insufficient evidence requires null credit and withholds the entire numerical score, rather than silently becoming zero. A passed criterion requires evidence and 100; an unmet criterion cannot receive 100 and requires a missing-requirement explanation; partial credit requires evidence. Positive credit requires compatible evidence and every cited excerpt must exist verbatim in the submitted evidence. These checks do not independently establish that an excerpt semantically entails the explanation.

The backend candidate calculates the weighted mean with decimal arithmetic and half-up integer rounding. It rejects duplicate or missing criterion IDs, changed task fingerprints, invalid weight totals, unequal weights for this version and fabricated references. It does not alter outcome resolution. Human calibration is necessary to judge whether equal weighting and the credit anchors match the intended rubric. Task-specific weighting and statistical calibration are not fitted or selected.

## Offline sensitivity comparison

The saved `numerical_offline_sensitivity.json` compares four matched scored development cases using provisional references. A is the historical holistic score, B is the later anchored holistic score, and the C column is an **extreme binary sensitivity calculation**, assigning 100 to a passed criterion and zero to an unmet criterion. Existing model findings contain no partial-credit assessments; C is not an observed implementation of the candidate 0/25/50/75/100 rubric and must not be used as student scoring.

| Method | Scored pairs | MAE | MSE | RMSE | Signed error | Median absolute | Maximum absolute |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A — historical holistic | 4 | 15.00 | 275.00 | 16.58 | +15.00 | 15.00 | 25 |
| B — anchored holistic | 4 | 20.00 | 525.00 | 22.91 | +20.00 | 20.00 | 35 |
| C — binary sensitivity only | 4 | 18.75 | 418.75 | 20.46 | -3.75 | 22.50 | 25 |

The unrelated MO-01 case is excluded from score error because its provisional reference has no score; its outcome remains part of the classification results in `metrics.json`. BE-02 did not run after the previous transport cap. The three bars do not establish a selected model or show a calibrated partial-credit result. Case-level data, role and reference-outcome breakdowns are retained in the JSON. Earlier outcome confusion matrices and repeatability observations remain in the same directory. Method D is unavailable because task-specific weights were not defined before submission. Method E is unavailable because no independent calibration judgments exist. No held-out model comparison has been performed.

## Reviewer preparation and leakage

`numerical_blinded_grading_sheet.json` contains blank, separate reviewer A, reviewer B and adjudication fields for each frozen case, including criterion credit, evidence, missing requirements and weights. It contains no model predictions or completed judgments. A reviewer should use it together with `benchmark_blinded_40.json`, record identities separately where appropriate, lock independent reviews before accessing outputs, and document adjudication before references are finalized. `numerical_partition_overlap.json` reports no exact shared title, criterion text or submitted/revision-evidence text between calibration and held-out partitions. This automated exact-match check does not rule out semantically related tasks, shared concepts or reviewer leakage; those require independent human review.

## Verification and reproducibility

Full backend regression on disposable PostgreSQL: **799 passed, 3768 warnings, 179.48 seconds**. The subsequently added offline tool tests and rubric tests reported **14 passed** in 0.86 seconds on the final focused run. The complete suite began before the final tool-only test file was added; that file is included in the focused run. Frontend: **39 passed**, no skips, 0.90 seconds; the production build succeeded in 1.16 seconds with a large-chunk warning. Full log files are stored as `numerical_backend_tests.log`, `numerical_frontend_tests.log` and `numerical_frontend_build.log` and are ignored by Git. No existing student database was used for destructive tests.

From `backend` with the project virtual environment active:

```powershell
python -m pytest tests/test_experimental_criterion_scoring.py tests/test_numerical_calibration_tools.py -q
python tests/numerical_calibration_figures.py
```

`numerical_calibration_review.py`, `numerical_calibration_leakage.py`, and `numerical_calibration_analysis.py` each refuse to overwrite their generated artifact. To reproduce from scratch, copy the repository and frozen benchmark into a fresh isolated working directory before running them. Reviewers must not see `development_live.json`, `development_repeatability.json`, or this analysis until independent grading is locked. After independent grading and adjudication, adapt the saved rubric-credit records to the existing partition-locked grading workflow described in `README.md`. Further live comparisons require restored quota and an explicit bounded protocol.

## Remaining work

Collect and adjudicate independent human references and criterion-credit judgments; separately validate calibration and held-out partitions and semantic leakage. Compare observed A/B/C on the same locked cases, with equal weights fixed in advance; evaluate task-specific weights only if independently justified, and fit any statistical calibrator on calibration cases only. Freeze the selected version and metadata before any held-out evaluation. No claim is made that the numerical targets are met, that this offline candidate should be deployed, or that static evidence proves execution, authorship, learning or employability.

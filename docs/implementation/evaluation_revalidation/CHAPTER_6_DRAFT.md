# Chapter 6 draft — Results and experimental validation

## Method

The practical evaluator inspected synthetic document and source-file evidence against predefined task criteria. The backend determined the workflow outcome from validated criterion states; the model supplied a bounded holistic correctness score. Experiments used the configured `gemini-3.5-flash-lite` model and native structured output. Submitted artifacts were treated as static data and were not executed. The reference outcomes and score anchors used in the historical and development samples were prepared with coding-agent assistance and were not independently adjudicated.

## Historical baseline

Across 12 previously recorded case observations, nine outcomes matched the provisional references. Ten scored pairs had mean absolute error of 11 points, root mean squared error of 13.60 points and signed error of +10 points. Mandatory decisions agreed in ten of ten comparable cases, while improvement decisions agreed in eight of ten. Two cases were incorrectly fully approved. The aggregate includes cases from separate experiments and one revision; it should not be interpreted as a random independent sample.

## Development revalidation

The revised prompt and evidence checks were tested on the historical development cases. Five of six planned cases produced validated results before the eight-request transport cap. On those five cases, provisional outcome agreement was five of five, compared with three of five in the earlier observations. On four comparable scored pairs, MAE increased from 15 to 20 points and signed error from +15 to +20. Thus, this small paired development sample does not establish better numerical calibration. One full-stack improvement criterion remained incorrectly passed despite a correct changes-requested outcome. The remaining planned case did not run and is not counted as a successful evaluation.

The development run recorded six HTTP 200 and two HTTP 503 responses across eight requests. The median request latency was 2,237.4 ms and nearest-rank p95 was 3,868.8 ms. Successful responses reported 12,547 input tokens and 2,336 output tokens. These counts do not establish production cost or throughput.

## Repeatability

An independent repetition of the development inputs stopped on HTTP 429 after 20 requests. Four cases completed three evaluations and one completed two. Three incorrect-backend scores were 60, 65 and 60, giving sample standard deviation 2.89; the three full-stack scores were all 50, although one improvement decision differed. The three data-analysis scores were all 85. The unrelated case remained unscored in three runs. One frontend repetition failed local validation, and the final backend case was not evaluated. These observations cover a small non-independent development sample.

## System verification

The full backend regression completed with 784 passing tests against disposable PostgreSQL. The frontend test collection completed with 39 passing tests and the production build succeeded. These controlled checks cover workflow contracts and do not measure human educational outcomes. A subsequent focused set of benchmark and evidence checks passed 14 tests.

## Limitations and conclusion

The 40-record blinded review package has no human ratings. Fifteen new task stems are reserved as held-out candidates, but no held-out accuracy result is available until independent reviewers complete and lock the reference judgments. The initial measurements indicate improved outcome agreement on a small development subset alongside worse numerical error and an inconsistent improvement decision. The evidence therefore does not support a claim that the suggested accuracy, bias or reliability targets have been met. A larger independently adjudicated study, repeatability across more quality levels and a live adaptation matrix remain future work.

## Numerical scoring candidate — provisional continuation

A versioned equal-weight rubric was implemented as an offline candidate. It associates direct evidence and a justified 0, 25, 50, 75 or 100 percent credit with each criterion. When a criterion cannot be assessed from the available evidence, the candidate returns no overall score. The candidate is not used for canonical student assessments and has not been selected on independent calibration evidence.

As a sensitivity check only, existing binary criterion decisions were mapped to 100 for passed and zero for unmet. Across four provisional matched development pairs, this extreme calculation produced MAE 18.75, MSE 418.75 and RMSE 20.46, compared with MAE 20, MSE 525 and RMSE 22.91 for the anchored holistic rerun. These are not observed partial-credit assessments, and the binary assumption may under-credit incomplete work. The result cannot establish that the candidate reduces genuine error. Independent human grading, held-out comparison and restored provider quota remain necessary before selecting a production scoring approach.

## Independent grading and final experiment status

A blinded 40-case workbook and controlled review-import and resumable comparison tools have been prepared. The 25 calibration and 15 held-out cases do not yet have independently adjudicated labels. Exact overlap screening found no identical artifacts; semantic independence still requires human review. The candidate remains offline. No new provider requests or independently measured accuracy results were obtained in this preparation. The most recent previously completed system regression recorded 799 backend and 39 frontend tests passing; this preparation does not replace that regression. Final selection, held-out results, figures and deployment decisions remain pending independent grading and restored provider access.

## Expanded AI performance and resource consumption

The expanded benchmark used the native Gemini production integration and its structured-response validation on synthetic workloads. Historical observations were kept separate. It recorded 345 HTTP attempts; the previously executed connectivity probe is excluded. Requests were deliberately paced by at least eight seconds. Five supported roles were represented, although final-synthesis evidence was heavily weighted toward frontend fixtures and other roles used reconstructed synthetic records. These repeated fixtures are not a random sample of real internships.

Successful-request latency below is measured per HTTP 200 response, including responses later rejected by validation. End-to-end completion requires the associated production operation to pass validation. Quartiles and p95 use linear interpolation; standard deviation is the sample standard deviation.

Practical evaluation: 109/110 HTTP 200 responses; latency median 2.21 s, Q1 2.06 s, Q3 2.35 s, p95 2.86 s, maximum 4.59 s and sample SD 0.40 s. Mean provider-reported input/output/total tokens were 2114/421/2536. 78/92 operations completed validation (84.8%).

Adaptive task generation: 114/117 HTTP 200 responses; latency median 3.08 s, Q1 2.76 s, Q3 3.35 s, p95 3.97 s, maximum 7.22 s and sample SD 0.64 s. Mean provider-reported input/output/total tokens were 2137/863/3000. 50/56 operations completed validation (89.3%).

Final synthesis: 112/118 HTTP 200 responses; latency median 3.29 s, Q1 2.92 s, Q3 3.70 s, p95 4.43 s, maximum 6.40 s and sample SD 0.66 s. Mean provider-reported input/output/total tokens were 8211/875/9086. 30/65 operations completed validation (46.2%).

Adaptive-task request counts include both generation and independent verification. There were 54 identified HTTP 200 generator calls and 50 identified verifier calls; stage information was not captured for ten earlier HTTP 200 calls. Some operations were interrupted by the ten-request per-batch boundary, which can surface a generic provider failure. Per-request logs retain the actual HTTP status and failures. End-to-end operation timing includes benchmark pacing, including waits before requests, and must not be interpreted as unthrottled production response time.

Figures 6.6 and 6.7, full latency and token tables, role and difficulty coverage, API status counts, raw observations, and reproducible commands are available in the separate `docs/implementation/performance_expanded` directory. These measurements support a computational-performance description only; they do not establish assessment accuracy or learner outcomes.

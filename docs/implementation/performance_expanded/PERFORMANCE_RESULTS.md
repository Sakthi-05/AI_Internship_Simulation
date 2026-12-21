# Expanded AI performance: measured observations

Preliminary. Historical observations are excluded. HTTP 200 request latency includes first attempts and retries; it does not imply that structured validation passed. Operation completion requires the production validation pipeline to complete. Sample standard deviation uses n−1; Q1, Q3 and p95 use linear interpolation (NumPy percentile method=linear). Box whiskers extend to the most extreme observation within 1.5×IQR; diamonds are means. Adaptive-task request counts include generation and its independent verification; stage counts are reported separately when captured. Token bars show mean ± sample SD; token counts are provider-reported and total can include additional token categories. Missing counts are excluded, never zero-filled.

## Request latency (seconds)

| Operation | HTTP 200 n | Min | Q1 | Median | Mean | Q3 | p95 | Max | SD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Practical evaluation | 109 | 1.37 | 2.06 | 2.21 | 2.23 | 2.35 | 2.86 | 4.59 | 0.40 |
| Adaptive task generation | 114 | 2.06 | 2.76 | 3.08 | 3.13 | 3.35 | 3.97 | 7.22 | 0.64 |
| Final synthesis | 112 | 2.15 | 2.92 | 3.29 | 3.39 | 3.70 | 4.43 | 6.40 | 0.66 |

## Tokens and reliability

| Operation | Mean input (n) | Mean output (n) | Mean total (n) | HTTP 200 / attempts | Completed / operations |
|---|---:|---:|---:|---:|---:|
| Practical evaluation | 2114.44 (109) | 421.39 (109) | 2535.83 (109) | 109/110 | 78/92 |
| Adaptive task generation | 2137.00 (114) | 862.70 (114) | 2999.70 (114) | 114/117 | 50/56 |
| Final synthesis | 8211.46 (112) | 874.79 (112) | 9086.25 (112) | 112/118 | 30/65 |

## API status and fixture coverage

- Practical evaluation: HTTP statuses {'200': 109, '503': 1}; operation failure codes {'invalid_evaluation': 14}; roles {'backend_developer': 19, 'data_analyst': 27, 'frontend_developer': 22, 'full_stack_developer': 18, 'mobile_app_developer': 24}; difficulties {'ADVANCED': 12, 'BEGINNER': 69, 'INTERMEDIATE': 29}; context bytes {'min': 1410, 'max': 2206}.
- Adaptive task generation: HTTP statuses {'200': 114, '503': 3}; operation failure codes {'provider_authentication_failed': 6}; roles {'backend_developer': 27, 'data_analyst': 20, 'frontend_developer': 24, 'full_stack_developer': 22, 'mobile_app_developer': 24}; difficulties {'ADVANCED': 40, 'BEGINNER': 37, 'INTERMEDIATE': 40}; context bytes {'min': 1929, 'max': 2356}.
- Final synthesis: HTTP statuses {'200': 112, '503': 6}; operation failure codes {'incompatible_observable_independence_evidence_basis': 1, 'insufficient_strengths_support': 3, 'invalid_provider_response': 3, 'provider_authentication_failed': 5, 'unsupported_concern_progression': 14, 'unsupported_cross_sprint_claim': 6, 'workplace_behaviour_from_acknowledgement': 3}; roles {'backend_developer': 7, 'data_analyst': 5, 'frontend_developer': 95, 'full_stack_developer': 5, 'mobile_app_developer': 6}; difficulties {}; context bytes {'min': 5522, 'max': 28899}.

Adaptive request stage counts (HTTP 200): {"generation": 54, "unavailable": 10, "verification": 50}. Early stage metadata is unavailable and is not guessed.

## Completed end-to-end operation latency (seconds)

The measured end-to-end time includes the benchmark’s minimum spacing before and between requests, including waits caused by a preceding operation. It therefore includes artificial pacing as well as provider and validation time.

| Operation | Completed n | Mean | Median | p95 | Max | SD |
|---|---:|---:|---:|---:|---:|---:|
| Practical evaluation | 78 | 8.20 | 7.98 | 11.15 | 16.98 | 2.11 |
| Adaptive task generation | 50 | 16.92 | 15.73 | 23.79 | 46.53 | 6.28 |
| Final synthesis | 30 | 11.98 | 14.71 | 16.65 | 24.08 | 5.27 |

Failed-request and retry latencies, uncompleted operations, individual timestamps, workload sizes and token availability are retained in `summary.json` and `requests.csv`. End-to-end operation durations are retained in `measurements.json`. Synthetic fixtures are not a random production sample. Some task-generation request stages and retry counts are unavailable in the earliest observations. Synthesis role coverage is listed in `summary.json`. Frontend synthesis reuses retained evidence; any other-role synthesis snapshots are explicitly synthetic reconstructions, not canonical internship records. Validation is only attributed to a request when the associated operation completed and it was the final request.

Commands (from backend, PowerShell):

```powershell
$env:PYTHONPATH=(Get-Location).Path
& .\venv\Scripts\python.exe tests/performance_expanded_run.py
& .\venv\Scripts\python.exe tests/performance_expanded_other.py
& .\venv\Scripts\python.exe tests/performance_expanded_tasks.py
& .\venv\Scripts\python.exe tests/performance_expanded_synthesis_roles.py
& .\venv\Scripts\python.exe tests/performance_expanded_synthesis_more.py
python tests/performance_expanded_report.py
```

Rerunning the live runner commands can incur additional API requests; existing recorded operations are skipped. Each runner invocation is capped at 10 HTTP requests, spaces calls by at least eight seconds and stops on 401/402/403/429 or consecutive 503 responses. A recorded stop or ambiguous in-flight request requires investigation before resuming. The per-batch request cap can interrupt an operation and surface the production wrapper’s generic provider-authentication failure code; check HTTP status before interpreting it as an actual 401/403. The user-supplied 500/day quota is a planning assumption; concurrent application use and provider retries share the project budget.

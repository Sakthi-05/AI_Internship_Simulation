# Final synthesis workflow outcomes

| Outcome | Operations | Percentage |
|---|---:|---:|
| Validated completion | 30 | 46.15% |
| Grounding rejection | 27 | 41.54% |
| Other structured validation rejection | 3 | 4.62% |
| Blocked before AI invocation | 0 | 0.00% |
| Confirmed provider or network failure | 0 | 0.00% |
| Incomplete or interrupted | 0 | 0.00% |
| Failure cause indeterminate | 5 | 7.69% |
| **Total** | **65** | **100.00%** |

**Figure caption:** Distribution of Final Synthesis Workflow Outcomes Across the Expanded Experimental Benchmark.

**Note:** An HTTP 200 response is not necessarily a validated workflow completion. Counts use operation IDs and keep correction requests and retries within their operation. The zero rows mean no *confirmed* cases were identifiable in those categories; they do not establish that none occurred. Five failed operations carry the generic `provider_authentication_failed` code, but the benchmark can emit that code when its request cap interrupts an operation. Their terminal cause cannot be established from the recorded data, so they are classified separately as indeterminate. Synthetic fixtures were used, with uneven role coverage; the historical seven-workflow experiment is excluded.

## Academic interpretation

Among the 65 recorded final-synthesis operations, 30 (46.15%) completed the full structured validation process. Grounding checks rejected 27 operations (41.54%), while 3 (4.62%) ended with an invalid structured provider response. A further 5 operations (7.69%) had an ambiguous terminal failure code that may reflect the benchmark request boundary; the available records do not support a more specific attribution. These figures are operation-level outcomes, not counts of HTTP responses, and corrections and retries are included within their corresponding operations. The findings indicate that receiving an HTTP success did not guarantee a validated synthesis. However, the workload used synthetic and reconstructed fixtures, with a strong frontend imbalance, so the distribution should not be generalized to all internship contexts or interpreted as a measure of assessment accuracy.

Reproduce from `backend`: `python tests/plot_synthesis_outcomes.py`. The script reads the preserved expanded measurement JSON and makes no network requests.

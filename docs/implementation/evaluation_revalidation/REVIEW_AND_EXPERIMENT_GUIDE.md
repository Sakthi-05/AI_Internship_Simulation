# Blinded grading and numerical experiment

The 40 frozen cases comprise 25 calibration cases and 15 held-out cases. Exact artifact-overlap screening found no exact matches; reviewers must also check for related tasks or artifacts and record any concerns before selection. Do not expose predictions, provisional labels, or comparison results to the reviewers. Independent review is self-attested, not established by the software.

## Grade and lock references

1. Open `outputs/review/blinded_grading.xlsx`. Save three separate copies as `reviewer_a.xlsx`, `reviewer_b.xlsx`, and `adjudicator.xlsx` in the same folder. For independence, reviewers A and B work separately, without seeing each other's answers or AI results. Have two different people grade all 25 `calibration` rows first; use pseudonyms rather than personal information.
2. In `Cases`, read the complete frozen specification and evidence. In `Review`, enter the reviewer pseudonym (H), outcome (I), independent holistic score 0–100 (J, only when numerically assessable), and `LOCKED` (K). For both mandatory and improvement criteria, enter credit (L/Q: 0, 25, 50, 75, 100, or `INSUFFICIENT`), evidence path (M/R), a verbatim excerpt (N/S), reason (O/T), and missing elements (P/U). For a zero or insufficient score, describe what is missing; never fabricate a quotation. Column V calculates the equal-weight reference automatically. Unrelated/superficial work has no numerical score or criterion credits: explain the decision in O. If the work is relevant but cannot be assessed, select `INSUFFICIENT_EVIDENCE`, leave J blank, use `INSUFFICIENT` for the relevant criterion, and document the missing evidence. Such cases remain documented but are excluded from numerical comparison.
3. After both reviewers lock their copies, a third person resolves disagreements in the adjudicator copy, enters their own pseudonym and `LOCKED`, and supplies a substantive decision rationale in W for every case. Preserve the separate originals. Use fresh copies and the same process for the 15 held-out rows; do not inspect held-out outcomes when choosing a scoring policy.
4. Import locked files with the bundled Python and its existing openpyxl installation. From PowerShell (adjust copy names only if necessary):

```powershell
Set-Location 'C:\Sakthi Mageswari V\Major_Project\AI_Internship_Simulation_Final\backend'
$reviewPython = 'C:\Program Files\WindowsApps\OpenAI.CodexPrimaryRuntime.v26-1123-915-0_26.1123.915.0_x64__3k8sg7r9htsxt\dependencies\python\python.exe'
$reviewDir = '..\docs\implementation\evaluation_revalidation\outputs\review'
& $reviewPython tests/numerical_workbook_import.py "$reviewDir/reviewer_a.xlsx" "$reviewDir/reviewer_b.xlsx" "$reviewDir/adjudicator.xlsx" calibration "$reviewDir/calibration_locked.json"
```

The importer checks frozen material, distinct pseudonyms, locking, evidence excerpts and adjudication; it refuses to overwrite an output. It cannot prove reviewers were independent or detect all semantic overlap. For held-out, save independently completed copies as `heldout_a.xlsx`, `heldout_b.xlsx`, `heldout_adjudicator.xlsx`, then substitute those paths, `held_out_unreviewed`, and `heldout_locked.json` in the same command. Keep both reference files private.

## Restore access without exposing credentials

In [Google AI Studio](https://aistudio.google.com/), select the project associated with the existing key and inspect its [usage and rate limits](https://aistudio.google.com/rate-limit?timeRange=last-28-days) and billing status. Check limits and usage for the configured model, including requests per minute, tokens per minute, and requests per day. Consult [rate limits](https://ai.google.dev/gemini-api/docs/rate-limits), [troubleshooting](https://ai.google.dev/gemini-api/docs/troubleshooting), and [pricing](https://ai.google.dev/gemini-api/docs/pricing). Daily limits reset at midnight Pacific time; limits vary by model and project. Respect the actual Retry-After value and any longer applicable quota window. Do not share the key, enable billing, change projects or switch models as part of this process. A 429 remains a stop, 401/403 require authentication/project-permission investigation, and 503 indicates service overload. A reset does not guarantee capacity.

Only after the project shows capacity, execute exactly one probe (no retries):

```powershell
& .\venv\Scripts\python.exe tests/numerical_provider_probe.py --confirm-single-request
```

Stop if it fails, especially on 429. Do not proceed until access is restored.

## Execute calibration and freeze the decision

The project virtual environment lacks Pillow on this machine; make the already bundled dependency visible in this shell without installing anything:

```powershell
$env:PYTHONPATH = 'C:\Program Files\WindowsApps\OpenAI.CodexPrimaryRuntime.v26-1123-915-0_26.1123.915.0_x64__3k8sg7r9htsxt\dependencies\python\Lib\site-packages'
& .\venv\Scripts\python.exe tests/numerical_resumable_runner.py "$reviewDir/calibration_locked.json" calibration "$reviewDir/calibration_run.json" --cap 10 --interval-seconds 10
```

Each invocation makes at most ten actual provider requests and resumes completed cases without repeating them. Ten seconds is a conservative spacing, not a guarantee against TPM or daily limits. Repeat the command as needed. Failed cases are not automatically retried: after understanding the failure add `--retry-failed`. After a provider stop, wait until quota and Retry-After permit a retry and add `--resume-after-stop --retry-failed`; never retry 429 repeatedly. A crash during a request leaves an ambiguous in-flight entry; inspect it before using `--acknowledge-ambiguous`, which may repeat a request. Each checkpoint contains sanitized status, validation, token and latency records, not the API key.

```powershell
& .\venv\Scripts\python.exe tests/numerical_compare_checkpoint.py "$reviewDir/calibration_locked.json" "$reviewDir/calibration_run.json" "$reviewDir/calibration_compare.json"
```

Compare the current anchored holistic evaluator against the equal-weight candidate on the same completed cases, against both human holistic and rubric scores; inspect coverage, per-role and high-error cases. The older unanchored holistic run and binary imputation are provisional historical observations, not independent paired partial-credit results. Determine whether weighting core criteria differently is justified *from task requirements*, and assess any simple statistical calibration using calibration data only. The current runner supports the equal-weight policy and current holistic policy; a new weighting or statistical fit needs a separately specified and tested implementation before it can be selected. Avoid picking a method from only a handful of cases. Document limitations and never treat human judgments as error-free ground truth. Choose a method before viewing held-out results. For example, if and only if the evidence supports equal weighting, replace the justification below with your actual rationale:

```powershell
& .\venv\Scripts\python.exe tests/numerical_freeze_selection.py "$reviewDir/calibration_compare.json" "$reviewDir/calibration_run.json" "$reviewDir/selection.json" --method criterion_equal --justification 'Replace with the actual calibration evidence and decision rationale.'
```

Use `--method holistic` instead if that is the justified selection. The mechanical minimum of one paired case is not adequate evidence by itself. Selection freezes input, prompts, code hashes, model and commit; do not edit those between calibration and held-out runs. Selection cannot be overwritten.

## Held-out evaluation and reporting

After selection is frozen and held-out reference grading is locked, run:

```powershell
& .\venv\Scripts\python.exe tests/numerical_resumable_runner.py "$reviewDir/heldout_locked.json" held_out_unreviewed "$reviewDir/heldout_run.json" --selection "$reviewDir/selection.json" --cap 10 --interval-seconds 10
& .\venv\Scripts\python.exe tests/numerical_compare_checkpoint.py "$reviewDir/heldout_locked.json" "$reviewDir/heldout_run.json" "$reviewDir/heldout_compare.json"
```

Apply the same stop/resume rules. The comparison JSON records planned, completed, paired, excluded and failed cases; outcome confusion and agreement; MAE, MSE, RMSE, signed error; role breakdown; request latency and available token counts. When holistic is selected it is run once, so the separate paired-two-method fields are empty; use its `all_planned` results and explain that original and selected are identical. Inspect per-case predicted and reference scores to identify high-error cases. Produce final tables and figures only from the locked, completed observations, label sample sizes and exclusions, and update Chapter 6 with the real results. No live or independent accuracy results are available yet. The candidate remains offline and must not be enabled for students without adequate independent validation and workflow regression tests.

# Phase 8 demonstration guide

## Isolated setup

Use the repository virtual environment, ReportLab, the frontend dependencies and Edge for Playwright. Create a fresh loopback PostgreSQL cluster on a non-default port. Use a login named `phase16` and a fresh database named `aiwse_phase16_test`. The demo and browser-server scripts refuse unrecognized database targets. Keep the token file in a private temporary directory and remove it after use.

Run from `backend` in PowerShell, substituting your disposable port.

```powershell
$env:DATABASE_URL = 'postgresql+psycopg://phase16@127.0.0.1:56445/aiwse_phase16_test'
$env:GEMINI_API_KEY = ''
$env:PYTHONPATH = '.'
..\.venv\Scripts\python.exe -m alembic upgrade head
..\.venv\Scripts\python.exe tests/phase8_demo.py --pdf "$env:TEMP/aiwse-phase8-final-demo.pdf" --measurements "$env:TEMP/aiwse-phase8-performance.json" --browser-session "$env:TEMP/aiwse-phase8-browser.json"
..\.venv\Scripts\python.exe tests/phase8_server.py
```

Run the frontend in a second terminal.

```powershell
$env:VITE_API_BASE_URL = 'http://127.0.0.1:56446'
npm run dev -- --host 127.0.0.1 --port 56447 --strictPort
```

Run `node tests/phase8-browser.mjs "$env:TEMP/aiwse-phase8-browser.json" "$env:TEMP/aiwse-phase8-final-demo.pdf"` from `frontend` to exercise the synthetic browser session and verify the downloaded bytes. The temporary session injects a disposable student bearer token only into its local Playwright context. To inspect admin monitoring separately, provision an administrator on the same disposable database with `python -m app.provision_admin EMAIL NAME`, then sign in through the frontend.

## Presentation sequence

1. Show the Frontend Developer role, HTML/CSS/JavaScript/React stack and 24-question theoretical baseline. Identify the baseline as starting context.
2. Open the Library Reservations internship. Show the four sprints, 20 distinct slot objectives and first-task correctness change from **39 to 82** after a submitted revision. Explain that the fixture drives controlled evaluation of synthetic document and ZIP evidence.
3. Show the practical difficulty trajectory and accepted dependency versions. Open workplace history to show the three resolved responsibilities and Sprint 2 technical change. The accelerated clock records one pause and one overdue extension. The demo script backdates only the synthetic starting records.
4. Open the defence and assessment appendix. Compare the Sprint 1 partial and limited answers with a demonstrated answer. Show that the 20 written questions and review performance are held separately from practical correctness and cumulative competency scores. Point out initially unavailable competency evidence and the documented learning concern through resolution.
5. Open the completed report in history. Show the prioritized next action and its success check. Download the PDF and point out the planned duration, measured actionable time and final competency provenance.
6. Show the protected admin lifecycle filters, report availability and telemetry surfaces. Controlled fixture calls generate no native Gemini telemetry. Use the sanitized experiment JSON to show actual live request timings and validation failures.

## Reproduction and recovery

For a scheduler demonstration, run `phase8_server.py --seed-deadline` while the deadline job is disabled. It prints the disposable defence row ID. Restart the isolated server with `--deadlines` and check the row in PostgreSQL. Its status becomes `submitted` and its finalization timestamp equals the stored deadline.

Run `python tests/phase8_benchmark.py OUTPUT.json --cap 18` for the complete submission pilot, or add `--cases DA-01 MO-01` for the two follow-up cases. Run `python tests/phase8_extended.py WORKSPACE_UUID OUTPUT.json --cap 10` for task and synthesis pilots against the disposable demo snapshot, or pass `--synthesis-only`. These are explicitly live commands. Apply one aggregate request budget across invocations, stop on provider rejection or persistent overload, and use a new output file each time to preserve unsuccessful observations.

If final synthesis fails, retain the immutable snapshot and use the existing retry action after reviewing the sanitized reason. A rendering failure can be retried without running synthesis again. The PDF is a controlled demonstration with fixture-derived outcomes. It does not represent a human-scored internship or a fully live AI journey.

[Synthetic assessment PDF](<C:/Users/sakth/AppData/Local/Temp/aiwse-phase8-final-demo.pdf>)

The current test fixture uses a simulated clock and a controlled submission timestamp. Its latest output is `.phase82_pdf_review/corrected.pdf`, with a partial canonical export and comparison in the same directory. Full statistical reconciliation and detailed page readability verification remain pending; present it as a controlled draft.

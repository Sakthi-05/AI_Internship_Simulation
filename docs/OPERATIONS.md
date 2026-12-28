# Operations

## Local startup

Create or select a local PostgreSQL database and configure the ignored `backend/.env` from [the example](../backend/.env.example). The consolidated VTU instance uses `ai_internship`. `ai_internship_demo` is the isolated seeding source. Verify the target before any migration. Keep database credentials, signing secrets and the Gemini key out of source and logs.

Open two PowerShell terminals. In the first, run from the repository root:

```powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic heads
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Use the existing virtual environment if one is already provisioned. The expected single Alembic head is `merge_workplace_comms_001`. Back up an existing database before upgrading. The backend health endpoint is `http://127.0.0.1:8000/health`.

In the second terminal, run:

```powershell
Set-Location frontend
npm ci
npm run dev
```

Open `http://localhost:5173`. Set `VITE_API_BASE_URL` locally only if the backend URL differs. The [Compose file](../docker/docker-compose.yml) is for local development. For a hosted deployment, supply private credentials, restrict PostgreSQL exposure, run migrations once before starting workers, and verify scheduler ownership before using multiple workers.

## Demonstration

Synthetic student logins follow `demo-{track}-{checkpoint}@example.invalid`. Track identifiers are `frontend-developer`, `backend-developer`, `full-stack-developer`, `data-analyst`, and `mobile-app-developer`. Each has the following checkpoints:

| Checkpoint | Walkthrough |
|---|---|
| `accepted` | Open the workspace and inspect the verified brief and first available task. |
| `revision` | View the original submission, evaluation and revision gate. |
| `defence` | Inspect Sprint 3, one pending workplace notification and the Defence prerequisite. |
| `final-ready` | Inspect the existing reviews and final assessment eligibility. Starting synthesis is a live operation on the normal backend. |
| `completed` | Reopen the canonical report and download its stored PDF. |

Use the Full Stack `fresh` account for onboarding and the designated existing administrator for Mission Control. Obtain approved credentials privately. The [guarded seeder](../backend/demo_seed.py) accepts an explicit loopback `DEMO_DATABASE_URL` targeting `ai_internship_demo` only. From the backend directory, run `python demo_seed.py --track <track_id>` using underscore-form track IDs. Add `--verify-only` to inspect checkpoints. Do not run the older reset-capable seeder against demo data. Consolidation is a separate, guarded operation with a restored-copy rehearsal.

## Provider operation and recovery

The configured single model is `gemini-3.5-flash-lite`. The default per-attempt limits are 20 seconds for standard requests and 45 seconds for native structured requests. Standard requests allow two HTTP attempts, and legacy technical review allows three. Backoff is 1–1.25 seconds, then 2–2.5 seconds where a second retry is allowed. HTTP 408, temporary 429, 500, 502–504 and transient transport failures can retry. Authentication, configuration and hard quotas stop the current operation. A Retry-After value beyond the automatic wait policy ends automatic retries. Validation repairs are separate and bounded by the workflow. Output budgets are 16,384 tokens for the weighted baseline and 8,192 for other native structured requests.

After an interrupted request, reopen the saved operation before retrying. If it is pending, wait for it to settle. If it has a retryable error, retry that same evaluation or generation rather than submitting another artifact or replacing saved answers. Check the operation and outcome in Mission Control. Live outage behaviour remains provider-dependent.

## Backup and restore

Use compatible PostgreSQL client tools and the server’s approved authentication mechanism. Before migration or transfer, verify the connection identifies the intended database. Create a custom-format archive outside the repository and record its file hash. Review its archive listing and restore to a new isolated database with `pg_restore --exit-on-error --single-transaction`. Verify the restored Alembic revision, account counts, workspace relationships and canonical PDF hashes. Rehearse consolidation on that copy before applying a guarded transaction to the original. Keep backup files and credentials private.

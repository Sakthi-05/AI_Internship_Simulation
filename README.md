# AI Internship Simulation

A VTU major project that simulates an internship from technical onboarding to a downloadable performance report. Students work through a role-specific project in a virtual workplace. Administrators monitor progress, assessment evidence and service reliability in Mission Control.

## Problem and objectives

Students need an opportunity to practise project work, technical communication and professional judgment before a real internship. A quiz can measure theoretical knowledge, but it cannot show how a student revises an artifact, handles a requirement change or explains a technical decision. This project keeps those forms of evidence separate and makes the resulting assessment traceable.

- Personalize project work using a confirmed career track, technology stack and weighted baseline.
- Give students a structured project with practical tasks, revisions, workplace responsibilities and sprint reviews.
- Preserve submitted evidence, accepted artifact versions and the reasoning behind adaptive decisions.
- Give students and administrators a clear view of progress, service failures and assessment results.

## Career tracks

| Track | Representative project work |
|---|---|
| Frontend Developer | Build and validate an accessible, responsive user interface. |
| Backend Developer | Implement service routes, data models, persistence and validation. |
| Full Stack Developer | Connect the user interface, API and data layers. |
| Data Analyst | Prepare data, validate calculations, visualize results and explain limitations. |
| Mobile Application Developer | Build mobile interfaces, navigation and local or API-backed application flows. |

## What the application does

| Stage | Student experience |
|---|---|
| Onboarding | Register, enter a career goal, choose a predefined stack or submit a custom one for review, confirm it and rate the approved skills. |
| Baseline | Complete 24 weighted multiple-choice questions. The backend starts the deadline and retains saved answers and published results. |
| Internship | Review and accept a verified project blueprint. Complete 20 core tasks across four sprints. The baseline sets the initial difficulty, and later changes use accepted evidence and existing progression rules. |
| Practical work | Submit the required document or ZIP, review criterion-level feedback and revise when needed. Downstream tasks pin accepted artifact versions. |
| Virtual Workplace | Use task-scoped team chat and act on workplace inbox notifications. Required actions can include acknowledging a notice, responding in writing or revising an accepted artifact. |
| Defence and reviews | Answer five written Defence questions per sprint. Canonical reviews preserve practical, Defence and workplace findings, including unassessed competencies where evidence is insufficient. |
| Completion | View the final assessment and download the compact performance PDF or the original published report. |

Administrators sign in at `/login` and land in `/admin`. Mission Control provides student and internship monitoring, a student detail view, AI Monitoring and activity logs. Authorized administrators can reconcile timing or recover eligible operations. These controls follow existing role and workflow guards.

## Technology and architecture

| Layer | Technology |
|---|---|
| Browser | React, Vite, React Router, Axios and Recharts |
| API | Python 3.12, FastAPI and Pydantic |
| Persistence | PostgreSQL, SQLAlchemy, Psycopg and Alembic |
| AI and reporting | Gemini REST integration and ReportLab PDF rendering |
| Verification and deployment | pytest, Playwright and local Docker Compose |

```mermaid
flowchart LR
    Student[Student] --> Web[React application]
    Admin[Administrator] --> Web
    Web --> API[FastAPI]
    API --> Rules[Workflow and assessment services]
    Rules --> DB[(PostgreSQL)]
    Rules --> Gemini[Gemini provider]
    Rules --> PDF[PDF renderer]
    PDF --> Web
```

The backend owns workflow gates, scoring rules, evidence validation and publication. The configured Gemini model is `gemini-3.5-flash-lite`. Provider output passes application validation before it can affect an assessment. Detailed model settings, bounded retries and recovery instructions are in [Operations](docs/OPERATIONS.md).

## Repository structure

| Path | Contents |
|---|---|
| `frontend/` | Student and administrator interfaces, frontend dependencies and browser tests |
| `backend/app/` | API routes, lifecycle services, database models and schemas |
| `backend/alembic/` | Database migrations |
| `tests/`, `backend/tests/` | Automated checks, fixtures and guarded research runners |
| `backend/demo_seed.py` | Offline synthetic demonstration seeder |
| `docker/`, `scripts/` | Local container and startup configuration |
| `docs/` | Technical reference, operations, verification and retained academic evidence |

## Install and run locally

Use Python 3.12, PostgreSQL and Node.js 20.19+ on the 20.x line or Node.js 22.12+. Create or select a local database. Copy [the backend environment template](backend/.env.example) to `backend/.env` and configure the intended database and signing secret privately. Supply a Gemini key only when authorized to run live operations. The local repository and submission ZIP contain configuration templates.

In a PowerShell terminal from the repository root:

```powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Confirm the database target before migrating and back up existing data first. The expected head is `merge_workplace_comms_001`. In a second terminal from the repository root:

```powershell
Set-Location frontend
npm ci
npm run dev
```

Open `http://localhost:5173`. The backend health endpoint is `http://127.0.0.1:8000/health` and API documentation is served at `http://127.0.0.1:8000/docs`. Use [the frontend template](frontend/.env.example) if overriding the default local API address. See [Operations](docs/OPERATIONS.md) for Compose, deployment boundaries and backups.

## Demonstration

Use the `accepted`, `revision`, `defence`, `final-ready` and `completed` checkpoints to demonstrate each track without replaying an entire internship. The Full Stack `fresh` checkpoint is available for onboarding. Use a private, designated administrator account for Mission Control. For a fresh environment, the guarded seeder targets the isolated loopback `ai_internship_demo` database. Prepare its schema and set `DEMO_DATABASE_URL` privately before running the seeder from `backend/`. Detailed checkpoint identifiers and seeding instructions are in [Operations](docs/OPERATIONS.md).

## Tests and verification

Run offline tests against dedicated disposable PostgreSQL databases using [the test setup](docs/VERIFICATION.md). Keep live Gemini disabled. From the repository root:

```powershell
python -m pytest -q tests backend/tests
npm --prefix frontend run build
```

The [verification guide](docs/VERIFICATION.md) records the tested environments, prior results and remaining live acceptance checks.

## Limitations

- Practical evaluations inspect submitted evidence. They do not establish that code ran, that the student authored every line or that the student is ready for employment.
- Missing competency evidence remains unassessed. A lost provider response is a processing condition and may require retry or a replacement opportunity.
- The local Compose setup is intended for development. Production deployment needs private configuration, a verified scheduler topology and review of retained legacy authentication paths.
- The demo checkpoints use synthetic evidence. They complement scoped live verification, and fresh end-to-end live coverage across all tracks remains incomplete.

For assessment policy and record relationships, see the [Technical reference](docs/TECHNICAL_REFERENCE.md).

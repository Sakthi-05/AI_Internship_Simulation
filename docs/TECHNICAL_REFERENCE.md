# Technical reference

## Architecture

The React application uses Vite, React Router, Axios and Recharts. The root restores the student stage from persisted state, and authenticated administrators land in Mission Control at `/admin`. The versioned workspace is under `/internships`. FastAPI exposes OpenAPI at `/docs` on the backend. Pydantic validates API and provider payloads. SQLAlchemy persists data to PostgreSQL, and Alembic manages schema revisions. [Frontend routes](../frontend/src/App.jsx) · [Backend routes](../backend/app/main.py)

The primary record chain is account → finalized technical profile and skill snapshot → baseline attempt → verified blueprint → workspace → sprint and task slot → task specification → submission and evaluation → accepted artifact version. Workplace events, responses and observations and Defence and final records are scoped to the workspace. Versioned routes check account role and ownership. Legacy simulations remain available for compatibility, and Mission Control separates legacy history from canonical internship data.

## Student workflow

| Stage | Current contract |
|---|---|
| Onboarding | Approve the career goal, choose a domain, select a predefined or reviewed custom stack, explicitly confirm the normalized stack, rate its approved skills and finalize the profile. The assessment capacity is 12 skills. |
| Career tracks | Frontend Developer, Backend Developer, Full Stack Developer, Data Analyst and Mobile Application Developer. Each track has its own framework and approved technology and competency mapping. |
| Baseline | New attempts use baseline-v2.3 and scoring 3.0.0. There are 24 four-option questions, including calibration and personalized coverage. Question allocation is deterministic and AI-generated questions undergo independent verification. The backend starts the deadline only on Start, persists answers, and computes the weighted result from the private answer key. Self-ratings do not award marks. Historical attempts keep their recorded methodology. |
| Blueprint and tasks | A finalized, eligible baseline supports verified project preparation and explicit acceptance. The workspace locks the stack and contains four sprints with five core slots each. The first task uses the initial baseline difficulty. Later micro and macro decisions use accepted evidence and canonical reviews, with at most one level of change between consecutive tasks. The system records rationale and verifies generated tasks independently. |
| Practical work | Each task specifies a supported document or ZIP format. The evaluator checks criteria and cited evidence via static inspection. Approval requires mandatory criteria to pass. Revisions remain in submission history. Artifact versions are numbered independently, and downstream tasks pin accepted versions. |
| Virtual Workplace | Team Chat has a ten-message allowance per core task and assistance restrictions. The six scheduled opportunities are distributed 1–2–2–1. Informational notices close on delivery. Acknowledgement-only events record receipt. Written, decision and technical-change events require accepted responses. A technical change targets one pinned artifact and can publish a new version while preserving earlier records. Inbox notifications are derived from pending obligations. System-unavailable opportunities remain distinct from missed student actions. |
| Workplace assessment | Canonical facts distinguish intent, reported actions, demonstrated behaviour and corroboration. Scores require eligible evidence and score-band support. Revisions of one event do not create independent opportunities. Manager Satisfaction uses recorded evidence. Missing evidence remains unassessed and may require a recovery opportunity for final coverage. |
| Defence and sprint review | Five fully approved tasks and applicable workplace obligations precede Defence. Five saved answers are evaluated using grounded evidence IDs. The overall score is capped at 20 points per answered question. A canonical review combines technical work, Defence and workplace evidence. There is no minimum Defence passing score for sprint progression. A valid publication advances the workflow atomically. |
| Final assessment | Completion requires the canonical reviews and mandatory evidence coverage. Synthesis is validated against a frozen evidence snapshot. The completed PDF is stored and downloaded from the canonical result. |

## Administration and boundaries

Mission Control includes Overview, Students, AI Monitoring and Activity Logs. Student detail shows baseline skills, task and sprint progress, current and initial difficulty, adaptation history, evaluations, workplace evidence, reviews and report status. AI Monitoring aggregates stored transport and validation outcomes.

Administrators can suspend protected student access, restore the saved state, reconcile delivered-event active clocks, or recover eligible failed operations. A reason and authorized role are required. Timing reconciliation does not update academic records or progression gates.

Some legacy routes check ownership without applying the current suspension guard. Legacy WebSocket authentication uses a query-string bearer. Timing reconciliation returns clock deltas in its response; historical audit rows store only the result and administrative context. The current workflow uses static artifact evidence, and published competency scores must not be interpreted as proof that code was executed. See [verification and open checks](VERIFICATION.md).

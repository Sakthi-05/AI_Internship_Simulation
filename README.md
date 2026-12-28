# AI Internship Simulation

The VTU project simulates a local internship from technical onboarding to a downloadable final assessment. Students confirm a career track and technology stack, take a baseline assessment, then complete a project through practical tasks, workplace responsibilities and written Technical Defence. Mission Control gives administrators access to persisted student progress and operational records.

The five tracks are Frontend Developer, Backend Developer, Full Stack Developer, Data Analyst and Mobile Application Developer. Each internship has four sprints and 20 core tasks, with versioned submissions, evidence-based adaptation and assessed workplace activities. Completed students can download a compact performance PDF or the original published report. The repository includes guarded synthetic demo seeding, database migrations and offline verification fixtures.

| Guide | Use it for |
|---|---|
| [Technical reference](docs/TECHNICAL_REFERENCE.md) | Architecture, workflows, assessment rules and application boundaries |
| [Operations](docs/OPERATIONS.md) | Local startup, migrations, demo walkthrough, backups and recovery |
| [Verification](docs/VERIFICATION.md) | Test commands, verified results and remaining acceptance checks |

The application uses React, Vite and FastAPI with PostgreSQL. Local setup requires Python 3.12, Node.js 20.19+ on the 20.x line or Node.js 22.12+, and a local PostgreSQL instance. Follow the operations guide before starting either service.

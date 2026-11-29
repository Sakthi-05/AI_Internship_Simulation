# Step 1.11 · Frontend integration

Reviewed the existing React entry page, router, auth context, API client, internship resume hooks and legacy history UI. Reworked `Onboarding.jsx` with the existing styling and routes. Added `BaselineAssessment.jsx` and Phase 1 API helpers/tests. Removed development login calls from the auth context. Server status codes now remain available through the API interceptor.

The entry page reads and resumes persisted personal information, role, ratings, stack, additional inputs and pending confirmation. Technical and role selections come from the API. Rating 0, rating 1 and unrated are distinct. Stack details surface compatibility dependencies and preference exclusions. The user must explicitly confirm the applicable preview. An older validation does not override current scope.

Baseline preparation, retry, explicit start, server-synchronized countdown, question navigation, autosave confirmation, clearing, early confirmation and expired-result recovery use the v2 API. Answer controls show the acknowledged server selection and prevent submission with a pending local save unless the student explicitly keeps the server selection. Review exposes both finalized v2 and legacy history. The completion screen reports initial difficulty without offering legacy new-internship generation. Existing internships can still be resumed.

## Verification and acceptance

**38 Node tests passed**, the Vite production build succeeded, and **one real Edge browser run passed** against disposable PostgreSQL and mocked AI. The browser covered registration, role/stack/rating updates, explicit confirmation, generation failure and retry, explicit start, autosave, refresh, submission and mobile result review. Other roles completed via authenticated API tests. Browser-specific network-failure cases were not all exercised separately.

- [Desktop active assessment](screenshots/active-assessment-desktop.png)
- [Mobile result and review](screenshots/baseline-result-mobile.png)

The execution environment and final regression commands are recorded in the [Phase 1 completion report](PHASE_01_COMPLETION_REPORT.md).

# Phase 7 · Timing, administration and security

## Verdict and migration

Phase 7 adds authoritative timing, lifecycle controls, administrator monitoring and recovery, and timing-aware reports. The five-role controlled timing matrix, full backend suite, student and admin browser journeys, and one bounded live Gemini workflow passed. The limits below describe where monitoring and administrative recovery remain narrower than the brief.

`phase7_timing_001` follows `phase6_final_001`. It adds `internship_clock_events`, `student_suspensions`, `internship_admin_actions` and `internship_ai_requests`. The timing service derives the current state from UTC lifecycle records. The existing workspace, defence, evaluation, progression and report services retain their assessment authority.

## Clocks and lifecycle

- The internship has 28 planned days and each sprint has an independent seven-day budget. Time continues across logout, inactivity and restart. The backend subtracts the union of voluntary pauses, administrative suspensions and recorded blocking provider leases. Ordinary chat latency does not stop the clock. Task timeliness additionally excludes applicable enforced cooldowns and measures to the submission that achieved mandatory acceptance. The task’s expected upper bound determines the contextual overrun band.
- Pause retains the workspace and blocks new student write activity. Valid in-flight task evaluations and sprint assessments can be retained for publication on resume. A verified task generated during pause is withheld from the current task view until resume. The independent defence timer prevents a voluntary pause during active writing.
- Overdue sprints remain recoverable. A reason and recovery plan are stored with the bounded deterministic grant, remaining work, request ID and revised actionable budget. Replaying the same request does not extend the budget again. A new justified request can extend it again after the revised budget is exhausted.
- Discontinuation records the reason, stops elapsed time and releases the active-workspace restriction. Account suspension freezes the applicable workspace and the protected student routes reject access until an administrator restores it. Earlier work and completed report bytes are preserved.
- The existing workplace timing handoff measures delivered responsibilities and creates a deduplicated manager enquiry for significant overruns or overdue actions. No correctness score is adjusted from a clock observation.

## Operations, security and administration

- The standalone protected admin route supports student and lifecycle filtering, role and baseline summaries, progression, coverage blockers, report availability, operation recovery, telemetry aggregates and an action log. Actions require a reason and persist actor, target, UTC timestamp and outcome. Explicit recovery covers failed or expired final, task evaluation, workplace response and sprint assessment operations. Task correction uses the existing versioned correction authority and verifier. Event and defence issue escalation records the authorized target for investigation.
- The native Gemini boundary records request IDs, operation correlation, attempt number, start and end timestamps, model, HTTP outcome, latency and token usage where supplied. Scoped validators record sanitized outcome codes. The evaluation and report tables remain the authority for canonical publication.
- Existing password hashing, signed JWTs and ownership boundaries remain in use. The admin role must match the persisted account. Production configuration requires a private signing secret and explicit HTTPS CORS origins. Provision administrators from a trusted backend shell with `python -m app.provision_admin EMAIL NAME`, which prompts for the password and refuses existing accounts. Public registration continues to create students.
- The existing ZIP and document limits, path and file checks, secret detection, static-only evaluation, evidence validators and React/PDF escaping remain active. For deployment, terminate TLS at a trusted gateway, configure request and authentication rate limits there, inject private secrets and a least-privilege database URL at runtime, restrict database access and maintain tested backups. No password-reset flow was added.

## Report improvements

New reports resolve competency catalogue names, use wider readable chart labels, repeat table headings and separate actionable elapsed time from unobservable actual work hours. They show sprint budgets, pause and extension counts, and timing to mandatory acceptance. Historical timing stays unavailable when no authoritative clock start exists. Historical reports remain immutable and default Neutral satisfaction remains distinct from evidence-supported satisfaction.

## Verification

- `python -m pytest tests -q --tb=short --disable-warnings` from `backend` with disposable loopback PostgreSQL passed **718 tests**. The focused timing, submissions and workplace run passed **25 tests**. Frontend Developer, Backend Developer, Full Stack Developer, Data Analyst and Mobile App Developer each exercised pause, resume, overdue extension, suspension, restoration and discontinuation. The final focused run passed **8 tests**, including repeated extensions, in-flight evaluation publication on resume and the complete timed report journey.
- `node --test` over frontend source tests passed **38 tests**, and `npm run build` passed with Vite’s bundle-size advisory.
- Playwright Edge drove real React, HTTP and PostgreSQL through pause, refresh, resume, student admin denial, administrator recovery of a failed final synthesis, audited completion and PDF download. The admin route was moved outside the legacy simulation prerequisite after the browser exposed that dependency.
- Rendered and visually inspected all **13 pages** of the updated synthetic PDF. Text extraction checked the page numbers, 20 defence questions, catalogue labels, task timing and final defence reference. The browser-downloaded report was also checked against the canonical stored bytes. [Updated synthetic PDF](<C:/Users/sakth/AppData/Local/Temp/aiwse-phase7-timing-inspection.pdf>)

## Live Gemini

**One actual request** used `gemini-3.5-flash-lite` for `workplace_response`, attempt 1. It returned **HTTP 200** in **1,595 ms**, with **1,066 input tokens** and **168 output tokens**. The sanitized telemetry row recorded `validated`. The synthetic timing-generated manager enquiry was deduplicated, the response published as `ACCEPTED`, and the event became `resolved`. No other live operation was regenerated. Schedulers remained disabled throughout verification and all writes used disposable loopback PostgreSQL.

## Limitations and Phase 8 handoff

Durable transport telemetry is scoped to instrumented versioned workspace operations. Pre-workspace baseline and blueprint calls and the legacy simulation do not have the new durable correlation records. Canonical operation state is verified through its existing record, independently of the transport outcome. Event and defence escalation records an issue for investigation. It does not automatically rewrite accepted events or questions. The browser used controlled AI during admin recovery. The live smoke verifies function and telemetry without measuring scoring accuracy or certifying production security.

Branch `multi-agent-system` remains at `05f29dc`. Final status showed 36 modified tracked files and 112 untracked entries, including the existing work from earlier phases. `git diff --check` passed. Nothing was staged, committed or pushed. The disposable PostgreSQL cluster and temporary browser credentials were removed. Application data, credentials, model and billing were preserved. Phase 8 was left untouched.

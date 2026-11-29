# Phase 6 · Final evaluation and report generation

## Verdict

Phase 6 passed controlled completion for Frontend Developer, Backend Developer, Full Stack Developer, Data Analyst and Mobile App Developer. The Edge journey used real React, HTTP and disposable PostgreSQL. Live Gemini published a canonical final synthesis and the internship completed with a downloadable PDF. A separate live three-file ZIP evaluation published an approved canonical result.

## Persistence and eligibility

- `phase6_final_001` follows `phase5_defence_001`. The new `internship_finals` table stores one versioned report per workspace, the frozen snapshot, blockers, leased operations, accepted synthesis, deterministic report data, PDF bytes and completion timestamp. Upgrade and clean migration tests covered legacy record preservation.
- Final eligibility requires four canonical reviewed defences, 20 fully approved core tasks, resolved workplace responsibilities and no relevant pending evaluations. Sprint 4 cumulative assessments must have Adequate or Extensive strength and sufficient distinct evidence for every applicable competency. A demonstrated defence answer can corroborate practical evidence only when the canonical defence finding cites that answer. Domain skills still need a practical demonstration. Insufficient coverage persists with a competency-specific explanation and never produces a score or report.
- `internship_final_evidence.py` freezes canonical reviews, task evidence and versions, accepted outcomes, workplace history, exclusions, learning and verified event timing. `internship_final_ai.py` uses scoped references, compact native Gemini output and local validation. It sends canonical summaries and selected excerpts. The synthesis adds no scores. The report preserves Sprint 4 cumulative scores and separates theoretical baseline, practical correctness, defence, workplace and categorical satisfaction.

## Publication and presentation

- `internship_final.py` runs synthesis and PDF rendering outside database transactions. Failed synthesis retries reuse the frozen snapshot. Failed rendering reuses accepted synthesis. Eligibility is rechecked at publication, and the PDF, report data and workspace completion commit together. Repeated and concurrent requests return the same record. Report and accepted artifact routes require ownership.
- `InternshipFinal.jsx` extends the internship workspace and history with eligibility, recovery, the completed dashboard, charts, a score progression table, task and defence appendices and PDF download. Completed submission and artifact views are read-only. Earlier incomplete or discontinued internships are preserved.
- `internship_final_pdf.py` renders A4 pages with ReportLab. Statistics distinguish initial evaluated, first accepted and final accepted scores, count evaluated and scored submissions separately, and use actual valid delivered event denominators. Timing is shown only when measured. Default Neutral is labeled separately from evidence-supported satisfaction.

## Verification

- `python -m pytest tests -q --tb=short --disable-warnings` from `backend` with disposable PostgreSQL passed **712 tests**. The full four-sprint controlled journey ran for each of the five roles and produced 20 approved tasks, 20 evaluated questions, one PDF and one canonical completed workspace per role. A separate four-sprint journey persisted insufficient-coverage blockers. Tests also exercised same-snapshot synthesis recovery, render-only recovery, concurrent publication, ownership, unchanged cumulative scores and a deterministic deferred-improvement statistic.
- The final focused backend run passed **5 tests** after the evidence excerpt and PDF layout updates. `node --test` over the frontend source test files passed **38 tests**. `npm run build` passed with Vite’s bundle-size advisory. The Playwright Edge smoke test drove final evaluation, rendered the dashboard, downloaded the PDF, opened completed history and reopened the same report.
- Rendered every page of the 13-page synthetic inspection PDF and checked page numbers, charts and appendix layout. Extracted text confirmed the task and question counts, unavailable measured duration and the final task and answer references. Rendering the same canonical snapshot, synthesis and timestamp twice produced identical bytes. [Synthetic inspection PDF](<C:/Users/sakth/AppData/Local/Temp/aiwse-phase6-report-inspection.pdf>)

## Live Gemini

Four actual native requests used the configured `gemini-3.5-flash-lite` model. All returned HTTP 200 with finish reason `STOP`. The four-sprint prerequisite evidence came from controlled fixtures. No live baseline, blueprint, task or sprint review was regenerated.

1. Final synthesis attempt 1 took **3.628 s**, with **6,294 input** and **930 output tokens**. A local contract correction was needed. The first rejected field or rule was not retained in the smoke diagnostics.
2. Final synthesis correction took **2.952 s**, with **6,301 input** and **598 output tokens**. It passed validation and published one strength, one observed concern and one prioritized recommendation, together with the section findings. The Sprint 4 scores were preserved exactly. The stored PDF downloaded successfully, and canonical workspace status was `completed`.
3. ZIP evaluation attempt 1 took **2.881 s**, with **1,993 input** and **515 output tokens**. The local validator rejected an invalid accepted artifact reference.
4. ZIP evaluation correction took **1.921 s**, with **1,997 input** and **398 output tokens**. The three-file submission published a canonical `APPROVED` evaluation.

## Limitations and handoff

The live synthesis smoke used controlled canonical reviews and synthetic observations. It demonstrates validation, publication and recovery through correction. It does not establish statistical scoring accuracy or factual correctness of every prose inference beyond the checked evidence contract. Internships with insufficient evidence remain blocked. Phase 7 retains responsibility for complete authoritative timing.

Branch `multi-agent-system` remains at `05f29dc`. The working tree contains the existing uncommitted Phase 1–5.1 work and the Phase 6 changes. Nothing was staged, committed or pushed. Verification used loopback PostgreSQL with schedulers disabled. The disposable cluster was removed after testing. Application data, the configured model, credentials and billing were preserved.

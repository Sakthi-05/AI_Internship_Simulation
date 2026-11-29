# Phase 5.1 Sprint Assessment Stabilization

## Failure and fix

- The previous live assessment failed with `unsupported_satisfaction_evidence`. The prompt exposed a shared reference namespace and the provider schema allowed arbitrary reference strings. The local validator accepts only current-sprint workplace references for satisfaction. The correction failed with `invalid_provider_response`. The historical diagnostic did not retain field paths or validation types, so the exact rejected field in that response could not be recovered.
- The combined prompt now lists eligible technical, workplace and satisfaction references separately, with a competency-to-reference map for each assessment scope. The Gemini schema enumerates eligible IDs and references. Satisfaction uses the frozen timing flag and is explicitly null on the wire when there is no eligible workplace evidence. The backend records Neutral with no evidence references in that case.
- The provider receives fewer task-specification fields and need only assess competencies with eligible evidence. The backend records other omitted competencies as Insufficient with null scores. Missing eligible rows, ineligible citations and invalid complete assessments still fail closed. Correction attempts now receive sanitized schema field paths and error types. Publication still uses the existing operation lease and atomic review and progression transaction.

## Live verification

- Reused synthetic accepted-task and defence fixtures on disposable PostgreSQL with scheduler startup disabled. The first combined assessment returned HTTP 200 and published a canonical Sprint 1 review. A strong answer was demonstrated, a weak answer was limited, and three unanswered questions were classified as unanswered. Fifteen competencies remained unassessed. Satisfaction was Neutral with timing unavailable. Sprint 2 became active.
- The second combined assessment published a canonical Sprint 2 review with three eligible workplace references for satisfaction and timing still unavailable. Sprint 3 became active. A live substantial event also passed independent verification and was published and resolved in the same disposable workspace.
- Four successful Gemini requests are confirmed from the captured smoke result and persisted outcomes. The first run used one request. The second run was capped at six and its request-counter output was unavailable, so the exact total including any retries could not be recovered. The total was between four and seven, within the ten-request cap.
- Both combined assessments published successfully, so a split fallback was unnecessary. The disposable database was removed after verification.

## Focused regression tests

Nine affected defence and structured-output tests passed. Two targeted cases passed after adding checks for technical citation rejection in satisfaction and concurrent evaluation. The concurrent case verified that the duplicate request saw an in-progress review without an assessment while the next sprint stayed locked. Completion published one review, unlocked the next sprint and returned the same assessment on replay. The controlled workflow also exercised recovery from a failed combined evaluation and null scores for insufficient evidence.

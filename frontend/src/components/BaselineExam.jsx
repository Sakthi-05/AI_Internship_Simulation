import { useEffect, useRef } from "react";

import AssessmentText from "./AssessmentText";

export default function BaselineExam({ attempt, role, skills, position, navigate, remaining, closed, busy,
  unsaved, error, save, refresh, discard, confirm, setConfirm, submit }) {
  const dialog = useRef(null);
  const heading = useRef(null);
  const question = attempt.questions[position];
  const saved = attempt.saved_answers.find(row => row.question_id === question?.id)?.selected_option_id;
  const selected = unsaved && question && unsaved.questionId === question.id ? unsaved.option : saved;
  const answered = new Set(attempt.saved_answers.filter(row => row.selected_option_id != null).map(row => row.question_id));
  const total = attempt.question_count ?? attempt.questions.length;
  const percentage = Math.round(100 * answered.size / (total || 1));
  const timer = remaining == null ? "Checking time" : `${Math.floor(remaining / 60)}:${String(remaining % 60).padStart(2, "0")} remaining`;
  const canSubmit = !closed && !busy && !unsaved && attempt.status === "started";

  useEffect(() => {
    const element = dialog.current;
    if (confirm && !closed && !element.open) element.showModal();
    if ((!confirm || closed) && element.open) element.close();
  }, [confirm, closed]);

  function go(index) {
    navigate(index);
    heading.current?.focus();
  }

  return <div className="baseline-exam">
    <header className="exam-header">
      <div><h1>Baseline Assessment</h1><p>{role}</p></div>
      <span role="timer" aria-live="off" data-warning={remaining == null ? undefined : remaining < 60 ? "critical" : remaining < 300 ? "low" : undefined}>{timer}</span>
    </header>
    <div className="exam-content">
      <section className="exam-progress" aria-label="Assessment progress">
        <span>{answered.size} of {total} answered</span><span>{percentage}%</span>
        <progress aria-label="Questions answered" value={answered.size} max={total || 1} />
      </section>
      {closed && <p role="status">Time is up. Retrieving your result… Only saved responses are counted.</p>}
      {error && <p className="onboarding-error" role="alert">{error}</p>}
      <div className="exam-grid">
        <section className="exam-panel" aria-label="Current question">
          {question && <>
            <h2 tabIndex={-1} ref={heading}>Question {position + 1} of {total}</h2>
            {skills.find(skill => skill.id === question.primary_skill_id)?.name && <p className="exam-muted">{skills.find(skill => skill.id === question.primary_skill_id).name}</p>}
            <div className="exam-text" id="exam-question"><AssessmentText text={question.prompt} /></div>
            <fieldset className="exam-options" aria-labelledby="exam-question" disabled={closed || Boolean(busy) || Boolean(unsaved)}>
              {question.options.map((option, index) => <label key={option.id} data-selected={selected === option.id}>
                <input type="radio" name={question.id} checked={selected === option.id} onChange={() => save(question.id, option.id)} />
                <span className="exam-letter" aria-hidden="true">{String.fromCharCode(65 + index)}</span>
                <span className="exam-text"><AssessmentText text={option.text} /></span>
              </label>)}
              <button className="onboarding-secondary" disabled={selected == null} onClick={() => save(question.id, null)}>Clear response</button>
            </fieldset>
          </>}
          <p className="exam-muted" role="status">{busy === "save" ? "Saving response…" : unsaved ? "Latest response has not been confirmed." : saved != null ? "Response saved." : "No response saved for this question."}</p>
          {unsaved && !closed && !busy && <div className="exam-actions">
            <button className="onboarding-secondary" onClick={() => save(unsaved.questionId, unsaved.option)}>Retry save</button>
            <button className="onboarding-secondary" onClick={discard}>Keep server-saved responses</button>
          </div>}
          {error && <button className="onboarding-secondary" disabled={Boolean(busy)} onClick={refresh}>Refresh assessment status</button>}
          {question && <div className="exam-actions exam-navigation">
            <button className="onboarding-secondary" disabled={position === 0} onClick={() => go(position - 1)}>Previous question</button>
            {position + 1 < attempt.questions.length
              ? <button className="onboarding-primary" onClick={() => go(position + 1)}>Next question</button>
              : <button className="onboarding-primary" disabled={!canSubmit} onClick={() => setConfirm(true)}>Review submission</button>}
          </div>}
        </section>
        <aside className="exam-panel exam-sidebar">
          <details open>
            <summary>Question navigator</summary>
            <p className="exam-muted">{answered.size} answered · {total - answered.size} unanswered</p>
            <nav className="exam-numbers" aria-label="Question navigation">
              {attempt.questions.map((item, index) => <button key={item.id} type="button"
                aria-label={`Question ${index + 1}, ${answered.has(item.id) ? "answered" : "unanswered"}`}
                aria-current={index === position ? "step" : undefined} data-answered={answered.has(item.id)}
                onClick={() => go(index)}>{index + 1}</button>)}
            </nav>
            <p className="exam-legend"><span>Answered</span><span>Unanswered</span><span>Current</span></p>
            <button className="onboarding-primary" disabled={!canSubmit} onClick={() => setConfirm(true)}>Submit assessment</button>
          </details>
        </aside>
      </div>
    </div>
    <dialog ref={dialog} className="exam-dialog" aria-labelledby="exam-submit-title" onClose={() => setConfirm(false)}>
      <h2 id="exam-submit-title">Submit your assessment?</h2>
      <p>Your assessment will be finalised and you will no longer be able to change your answers.</p>
      <p>{answered.size} answered · {total - answered.size} unanswered</p>
      {answered.size < total && <p>Unanswered questions will receive zero marks.</p>}
      <div className="exam-actions">
        <button className="onboarding-secondary" autoFocus disabled={busy === "submit"} onClick={() => setConfirm(false)}>Continue assessment</button>
        <button className="onboarding-primary" disabled={!canSubmit} onClick={submit}>{busy === "submit" ? "Submitting…" : "Confirm submission"}</button>
      </div>
    </dialog>
  </div>;
}

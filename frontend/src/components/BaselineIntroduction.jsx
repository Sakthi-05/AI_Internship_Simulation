import { useEffect, useRef } from "react";

// Matches the server's AttemptView defaults before an attempt exists.
const assessmentDefaults = { question_count: 24, duration_seconds: 1800 };
const icons = {
  questions: <><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z"/><path d="M14 2v6h6M8 13h8M8 17h8"/></>,
  duration: <><circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/></>,
  type: <><rect x="3" y="5" width="6" height="6" rx="1"/><path d="m4 8 2 2 4-4m3 2h8M4 16h4m5 0h8"/></>,
};

export default function BaselineIntroduction({
  finalized, state, attempt, acknowledged, onAcknowledge, phase, error, start, refresh, refreshRequired, acknowledgeLegacy,
}) {
  const title = useRef(null);
  useEffect(() => { title.current?.focus(); }, []);
  const { revision, skills = [] } = finalized;
  const labels = new Map(skills.map(skill => [skill.id, skill.name]));
  const preparing = phase === "preparing" || attempt?.status === "generating";
  const starting = phase === "starting";
  const ready = attempt?.status === "ready";
  const failed = attempt?.status === "generation_failed";
  const historical = attempt?.assessment_version === "baseline-v2.2";
  const canStart = Boolean(state && revision.status === "finalized" && !state.blockers.length
    && (ready || state.eligible_to_prepare) && !preparing && !phase && !refreshRequired);
  const details = attempt ?? assessmentDefaults;
  const timerConfirmedStopped = state && (!attempt || (!attempt.started_at
    && ["generation_pending", "generating", "generation_failed", "ready"].includes(attempt.status)));

  return <section className="baseline-intro" aria-labelledby="baseline-intro-title">
    <header className="onboarding-intro">
      <p className="onboarding-step-label">Baseline assessment</p>
      <h1 id="baseline-intro-title" ref={title} tabIndex={-1}>Assess your technical skills</h1>
      <p>Complete a personalised technical assessment to help us determine the appropriate starting difficulty for your internship.</p>
    </header>
    <dl className="baseline-facts">
      {[
        ["questions", details.question_count, "Questions"],
        ["duration", `${details.duration_seconds / 60} min`, "Duration"],
        ["type", "MCQ", "Question type"],
      ].map(([icon, value, label]) => <div key={icon}>
        <svg aria-hidden="true" viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor"
          strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">{icons[icon]}</svg>
        <dt>{label}</dt><dd>{value}</dd>
      </div>)}
    </dl>
    <section className="baseline-panel" aria-labelledby="baseline-scope">
      <h2 id="baseline-scope">Your assessment scope</h2>
      <dl className="baseline-scope">
        <div><dt>Domain</dt><dd>{revision.domain_label}</dd></div>
        <div><dt>Technical role</dt><dd>{revision.role_label}</dd></div>
      </dl>
      <ul className="stack-technologies" aria-label="Approved skills">{[...labels].map(([id, label]) => <li key={id}>{label}</li>)}</ul>
      <p className="baseline-muted">{historical ? "This prepared assessment uses its original approved scope."
        : "Questions are personalised using your selected skills and self-reported proficiency levels."}</p>
    </section>
    <section className="baseline-instructions" aria-labelledby="baseline-instructions">
      <h2 id="baseline-instructions">Assessment instructions</h2>
      <ol>
        <li>Select the correct answer for each multiple-choice question.</li>
        <li>{historical ? "Questions vary in difficulty." : "Questions vary in difficulty based on your technical profile."}</li>
        <li>{historical ? "Correct answers receive the marks assigned to each question." : "More challenging questions carry higher marks."}</li>
        <li>Incorrect and unanswered questions receive zero marks.</li>
        <li>Complete the assessment within the allotted time.</li>
        <li>The timer begins when you start the assessment.</li>
      </ol>
    </section>
    <section className="baseline-panel baseline-next" aria-labelledby="baseline-next">
      <h2 id="baseline-next">What happens next?</h2>
      <p>Your performance determines your initial internship difficulty. Your internship will adapt as you demonstrate your skills through practical tasks.</p>
    </section>
    {!state && !error && <p role="status">Loading your assessment status…</p>}
    {(preparing || starting) && <section className="baseline-status" role="status">
      <span className="onboarding-spinner" aria-hidden="true" />
      <div>
        <h2>{starting ? "Starting your assessment" : "Preparing your assessment"}</h2>
        {preparing && !starting && <>
          <p>We are generating and verifying questions based on your approved technology stack.</p>
          {timerConfirmedStopped && <p>Your assessment timer has not started.</p>}
        </>}
      </div>
    </section>}
    {ready && !starting && !preparing && !refreshRequired && <p role="status">Your assessment is ready. Your timer has not started.</p>}
    {failed && !preparing && !error && <p className="onboarding-error" role="alert">Your assessment could not be prepared. Your technical profile is saved.</p>}
    {error && <p className="onboarding-error" role="alert">{error}</p>}
    {state?.blockers.length > 0 && <div role="status">
      <p>{state.legacy_unfinished_ids.length ? "Preserve your unfinished legacy attempts before continuing."
        : "Your current configuration does not authorise starting this assessment."}</p>
      {state.legacy_unfinished_ids.length > 0 && <button type="button" className="onboarding-secondary" disabled={Boolean(phase)}
        onClick={acknowledgeLegacy}>Preserve unfinished legacy attempts and continue</button>}
    </div>}
    <div className="baseline-actions">
      <label className="stack-check">
        <input type="checkbox" checked={acknowledged} disabled={Boolean(phase) || preparing}
          onChange={event => onAcknowledge(event.target.checked)} />
        <span>I have read the instructions and am ready to begin.</span>
      </label>
      <button type="button" className="onboarding-primary" disabled={!acknowledged || !canStart} onClick={start}>
        {failed ? "Retry preparation" : "Start assessment"}
      </button>
      {(refreshRequired || (state?.blockers.length > 0 && !state.legacy_unfinished_ids.length)) &&
        <button type="button" className="onboarding-secondary" disabled={Boolean(phase)} onClick={refresh}>Refresh assessment status</button>}
    </div>
  </section>;
}

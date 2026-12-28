import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { apiClient } from "../api/client";
import { baselinePath } from "../lib/phaseOne";
import AssessmentText from "./AssessmentText";

const classifications = { CRITICAL: "Mandatory", INTERMEDIATE: "Secondary", OPTIONAL: "Optional" };
const percentage = value => value == null ? "Unavailable" : `${Number(value).toFixed(2)}%`;

function Meter({ value, label }) {
  return value != null && <progress className="result-meter" value={Number(value)} max={100} aria-label={label} />;
}

export function BaselineResult({ value, skills = [], progression = false }) {
  const navigate = useNavigate();
  const continuing = useRef(false);
  const [continueError, setContinueError] = useState("");
  const [continueBusy, setContinueBusy] = useState(false);
  async function continueToInternships() {
    if (continuing.current) return;
    continuing.current = true;
    setContinueBusy(true);
    setContinueError("");
    try {
      await apiClient.post(`${baselinePath}/${encodeURIComponent(value.attempt_id)}/result/continue`);
      navigate("/internships");
    } catch {
      setContinueError("Continuation could not be confirmed. Try again to continue with this assessment.");
    } finally {
      continuing.current = false;
      setContinueBusy(false);
    }
  }
  const title = useRef(null);
  useEffect(() => { if (progression) title.current?.focus(); }, [progression]);
  const { score } = value;
  const observations = new Map(score.skill_observations.map(item => [item.skill_id, item]));
  const ordered = skills.length ? skills : score.skill_observations.map(item => ({
    id: item.skill_id, name: item.skill_id.replaceAll("_", " "),
    importance: score.review.find(question => question.primary_skill_id === item.skill_id)?.importance,
  }));
  return <section className="baseline-results" aria-labelledby={progression ? "baseline-results-title" : undefined}>
    {progression && <header className="onboarding-intro">
      <p className="onboarding-step-label">Assessment completed</p>
      <h1 id="baseline-results-title" tabIndex={-1} ref={title}>Your assessment results</h1>
      <p>Your technical performance determines the starting difficulty of your internship.</p>
    </header>}
    <section className="result-overall" aria-label="Overall assessment result">
      <dl>
        <div><dt>Technical proficiency</dt><dd>{percentage(score.weighted_percentage)}</dd></div>
        <div><dt>Weighted marks</dt><dd>{score.weighted_earned} / {score.weighted_maximum}</dd></div>
        <div><dt>Initial internship difficulty</dt><dd className="result-level">{score.initial_difficulty.toLowerCase()}</dd></div>
      </dl>
      <Meter value={score.weighted_percentage} label="Technical proficiency" />
    </section>
    <dl className="result-counts">
      {[
        ["Total questions", score.raw.total], ["Correct answers", score.raw.correct, "correct"],
        ["Incorrect answers", score.raw.incorrect, "incorrect"], ["Unanswered questions", score.raw.unanswered],
      ].map(([label, count, tone]) => <div key={label} data-tone={tone}><dt>{label}</dt><dd>{count}</dd></div>)}
    </dl>
    <section className="baseline-panel" aria-label="Skill performance">
      <h2>Skill performance</h2>
      <p className="baseline-muted">Skill scores are preliminary indicators based on the questions assessed.</p>
      <ul className="result-skills">{ordered.map(skill => {
        const evidence = observations.get(skill.id);
        const weighted = evidence?.weighted_percentage != null;
        return <li key={skill.id}>
          <div className="result-skill-heading"><strong>{skill.name}</strong>
            <strong>{weighted ? percentage(evidence.weighted_percentage) : "Weighted score unavailable"}</strong></div>
          <p>{[classifications[skill.importance], evidence && `${evidence.assigned} ${evidence.assigned === 1 ? "question" : "questions"}`,
            weighted && `${evidence.weighted_earned} / ${evidence.weighted_maximum} marks`].filter(Boolean).join(" · ")}</p>
          <Meter value={evidence?.weighted_percentage} label={`${skill.name} proficiency`} />
        </li>;
      })}</ul>
    </section>
    <details className="baseline-panel result-review">
      <summary><strong>Review your answers</strong><span>Correct answers and brief explanations.</span></summary>
      <ol>{score.review.map(item => {
        const index = item.options.findIndex(option => option.id === item.correct_option_id);
        const correct = item.options[index];
        return <li key={item.question_id}>
          <div className="exam-text"><AssessmentText text={item.prompt} /></div>
          {correct && <div className="result-correct exam-text"><strong>Correct answer: {`ABCD`[index]}. </strong><AssessmentText text={correct.text} /></div>}
          {item.explanation && <p className="exam-text"><AssessmentText text={item.explanation} /></p>}
        </li>;
      })}</ol>
    </details>
    {progression && <section className="baseline-panel baseline-next result-next">
      <h2>Your internship starts here</h2>
      <p>Future tasks will adapt based on your practical performance throughout the internship.</p>
      {continueError && <p role="alert">{continueError}</p>}
      <button className="onboarding-primary" type="button" disabled={continueBusy} onClick={continueToInternships}>Continue to internships</button>
    </section>}
  </section>;
}

export default function SavedBaselineResults({ id, finalized, readOnly = false }) {
  const [request, retry] = useState(0);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    apiClient.get(`${baselinePath}/${encodeURIComponent(id)}/result`, { signal: controller.signal })
      .then(({ data }) => {
        if (controller.signal.aborted) return;
        if (data.profile_revision_id !== finalized.revision.id) {
          setError("This result belongs to a different profile revision.");
        } else setResult(data);
      })
      .catch(failure => {
        if (controller.signal.aborted) return;
        setError([403, 404, 422].includes(failure.status) ? "This assessment result is unavailable to your account."
          : "Your assessment results could not be loaded. Try again.");
      });
    return () => controller.abort();
  }, [id, finalized.revision.id, request]);
  if (result) return <BaselineResult value={result} skills={finalized.skills} progression={!readOnly} />;
  if (!error) return <p role="status">Loading your assessment results…</p>;
  return <section>
    <h1 className="text-2xl font-bold">Unable to load your assessment results</h1>
    <p role="alert" className="onboarding-error">{error}</p>
    <button className="onboarding-secondary" onClick={() => { setError(""); retry(value => value + 1); }}>Retry loading results</button>
  </section>;
}

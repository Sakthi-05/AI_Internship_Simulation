import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { apiClient } from "../api/client";
import { baselinePath, remainingSeconds, serverOffset } from "../lib/phaseOne";
import AssessmentHistory from "./AssessmentHistory";

const textStatus = {
  FINALIZED_PROFILE_REQUIRED: "Finalize your technical profile first.",
  UPDATED_PROFILE_REQUIRED: "Create a new profile revision to include the current language and framework skills.",
  ACTIVE_INTERNSHIP: "A current internship must end before preparing a new baseline.",
  LEGACY_ACKNOWLEDGEMENT_REQUIRED: "Acknowledge the transition to preserve your unfinished legacy attempts.",
};

export function BaselineResult({ value }) {
  const { score } = value;
  const metrics = [
    ["Raw score", `${score.raw.correct} / ${score.raw.total}`],
    ["Weighted score", `${score.weighted_earned} / ${score.weighted_maximum}`],
    ["Weighted percentage", `${Number(score.weighted_percentage).toFixed(2)}%`],
    ["Initial difficulty", score.initial_difficulty],
  ];
  return <section className="space-y-4" aria-label="Baseline results">
    <h2 className="text-xl font-bold">Theoretical baseline result</h2>
    <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">{metrics.map(([label, amount]) =>
      <div className="card p-3" key={label}><dt>{label}</dt><dd className="font-bold">{amount}</dd></div>
    )}</dl>
    <p>{score.classification_explanation}</p>
    <p>{score.raw.correct} correct, {score.raw.incorrect} incorrect, {score.raw.unanswered} unanswered.</p>
    <div className="grid gap-3 sm:grid-cols-2">
      {[["Complexity", score.complexity], ["Importance", score.importance]].map(([label, groups]) =>
        <section className="card p-3" key={label}><h3 className="font-bold">{label}</h3>
          <ul>{Object.entries(groups).map(([name, item]) => <li key={name}>{name}: {item.correct}/{item.total} correct</li>)}</ul>
        </section>
      )}
    </div>
    <details><summary>Skill observations</summary><ul className="my-2 space-y-2">{score.skill_observations.map((item) =>
      <li key={item.skill_id}><strong>{item.skill_id.replaceAll("_", " ")}</strong> · {item.observation}
        {item.explanations.map((detail, index) => <p key={index}>{detail}</p>)}</li>
    )}</ul></details>
    <details><summary>Question review</summary><ol className="mt-2 space-y-3">{score.review.map((item) =>
      <li className="card p-3" key={item.question_id}>
        <p className="whitespace-pre-wrap">{item.prompt}</p>
        <p>{item.complexity} · {item.primary_skill_id.replaceAll("_", " ")} · {item.earned_weight}/{item.weight} points</p>
        <p>Your answer: {item.options.find(option => option.id === item.selected_option_id)?.text || "Unanswered"}</p>
        <p>Correct answer: {item.options.find(option => option.id === item.correct_option_id)?.text}</p>
        <p>{item.explanation}</p>
      </li>
    )}</ol></details>
    <p>Your profile and baseline are complete. The initial difficulty is ready for the next internship phase.</p>
  </section>;
}

function History() {
  const [items, setItems] = useState(null);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  async function load(path, setter) {
    try { setter((await apiClient.get(path)).data); setError(""); }
    catch (err) { setError(err.message); }
  }
  return <section className="space-y-3" aria-label="Assessment history">
    {!items && <button className="btn-secondary" onClick={() => load(baselinePath + "/history", setItems)}>Load assessment history</button>}
    {error && <p role="alert">{error}</p>}
    {items?.length === 0 && <p>No assessments yet.</p>}
    {items?.map(item => (
      <div className="card p-3" key={item.id}>
        <p>{item.format === "legacy" ? "Legacy assessment" : "24-question baseline"} · {item.status.replaceAll("_", " ")}</p>
        {item.format === "baseline_v2" && item.status === "finalized" &&
          <button className="btn-secondary" onClick={() => load(`${baselinePath}/${item.id}/result`, setResult)}>Review saved result</button>}
        {item.format === "legacy" && item.legacy_score != null && <p>Original score: {item.legacy_score}</p>}
      </div>
    ))}
    {result && <BaselineResult value={result} />}
    {items?.some(item => item.format === "legacy" && item.status === "completed") && <AssessmentHistory />}
  </section>;
}

export function BaselineAssessment({ revision, onRevise }) {
  const [state, setState] = useState(null);
  const [attempt, setAttempt] = useState(null);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [position, setPosition] = useState(0);
  const [remaining, setRemaining] = useState(null);
  const [unsaved, setUnsaved] = useState(null);
  const [confirm, setConfirm] = useState(false);
  const offset = useRef(0);
  const sequence = useRef(0);

  const applyAttempt = useCallback(next => {
    if (next) offset.current = serverOffset(next.server_time);
    setAttempt(next);
  }, []);

  const refresh = useCallback(async () => {
    const request = ++sequence.current;
    const response = (await apiClient.get(baselinePath + "/status")).data;
    if (request !== sequence.current) return;
    setState(response);
    applyAttempt(response.attempt);
    if (response.attempt?.status === "finalized") {
      const retrieved = (await apiClient.get(`${baselinePath}/${response.attempt.id}/result`)).data;
      if (request === sequence.current) setResult(retrieved);
    }
  }, [applyAttempt]);

  useEffect(() => {
    refresh().catch(err => setError(err.message));
    return () => { sequence.current += 1; };
  }, [refresh, revision.id]);

  const deadline = attempt?.status === "started" ? attempt.deadline_at : null;
  useEffect(() => {
    if (!deadline) return;
    const tick = () => setRemaining(remainingSeconds(deadline, offset.current));
    tick();
    const handle = setInterval(tick, 250);
    return () => clearInterval(handle);
  }, [deadline]);

  useEffect(() => {
    if (busy || !(attempt?.status === "generating" || attempt?.status === "submitted" || (deadline && remaining === 0))) return;
    const handle = setTimeout(() => refresh().catch(err => setError(err.message)), 1200);
    return () => clearTimeout(handle);
  }, [attempt, busy, deadline, remaining, refresh, error]);

  async function perform(action) {
    setBusy(true);
    setError("");
    sequence.current += 1;
    try { await action(); }
    catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }

  function operation(suffix) {
    return perform(async () => {
      const response = await apiClient.post(baselinePath + suffix, undefined, { timeout: 165000 });
      if (suffix.endsWith("/submit")) setResult(response.data);
      await refresh();
    });
  }

  async function save(questionId, option) {
    const current = attempt.saved_answers.find(row => row.question_id === questionId);
    const request = { questionId, option };
    await perform(async () => {
      setUnsaved(request);
      await apiClient.put(`${baselinePath}/${attempt.id}/answers/${questionId}`, {
        option_id: option, expected_saved_at: current?.saved_at ?? null,
      });
      setUnsaved(null);
      await refresh();
    });
  }

  const question = attempt?.questions[position];
  const selected = attempt?.saved_answers.find(row => row.question_id === question?.id)?.selected_option_id;
  const closed = remaining === 0;
  return <div className="space-y-5">
    <section className="card space-y-2 p-5">
      <h2 className="text-xl font-bold">Baseline assessment</h2>
      <p>{revision.domain_label} · {revision.role_label}</p>
      {!attempt && !result && <button className="btn-secondary" onClick={onRevise}>Create a new profile revision</button>}
      {error && <p role="alert">{error}</p>}
      {state?.blockers.map(code => <p key={code}>{textStatus[code] || code}</p>)}
      {state?.legacy_unfinished_ids.length > 0 && <button className="btn-secondary" disabled={busy}
        onClick={() => perform(async () => {
          await apiClient.post(baselinePath + "/legacy-acknowledgement", { acknowledge: true });
          await refresh();
        })}>Preserve unfinished legacy attempts and continue</button>}
      {(!attempt && state?.eligible_to_prepare) && <button className="btn-primary" disabled={busy} onClick={() => operation("/prepare")}>Prepare assessment</button>}
      {attempt?.status === "generation_failed" && <div><p role="status">Questions could not be published ({attempt.failure_code?.replaceAll("_", " ")}). Your timer has not started.</p>
        <button className="btn-primary" disabled={busy} onClick={() => operation(`/${attempt.id}/retry`)}>Retry generation</button></div>}
      {(attempt?.status === "generating" || busy && !attempt) && <p role="status">Generating and independently verifying questions…</p>}
      {attempt?.status === "ready" && <>
        <p>{attempt.instructions}</p><p>{attempt.timer_policy} Select an option to autosave, or clear your selection.</p>
        <button className="btn-primary" disabled={busy} onClick={() => operation(`/${attempt.id}/start`)}>Start 30-minute assessment</button>
      </>}
      {attempt && ["ready", "generation_pending", "generation_failed"].includes(attempt.status) &&
        <button className="btn-secondary" disabled={busy} onClick={() => operation(`/${attempt.id}/cancel`)}>Cancel preparation</button>}
      {question && !result && <>
        <p className="font-bold">{closed ? "Time is up. Retrieving your result…" : `${Math.floor((remaining ?? 1800) / 60)}:${String((remaining ?? 1800) % 60).padStart(2, "0")} remaining`}</p>
        <p>{attempt.answered_count} answered · {attempt.unanswered_count} unanswered</p>
        <nav className="flex flex-wrap gap-1" aria-label="Question navigation">{attempt.questions.map((item, index) =>
          <button type="button" className="btn-secondary" key={item.id} aria-current={index === position ? "step" : undefined}
            onClick={() => { setPosition(index); setConfirm(false); }}>{index + 1}</button>
        )}</nav>
        <fieldset className="space-y-3" disabled={closed || busy}>
          <legend className="whitespace-pre-wrap">{position + 1}. {question.prompt}</legend>
          {question.options.map(option => <label className="block" key={option.id}>
            <input type="radio" name={question.id} checked={selected === option.id} onChange={() => save(question.id, option.id)} /> {option.text}
          </label>)}
          <button className="btn-secondary" disabled={selected == null} onClick={() => save(question.id, null)}>Clear answer</button>
        </fieldset>
        {unsaved && !closed && !busy && <div role="alert">The latest selection was not confirmed by the server.
          <button className="btn-secondary" onClick={() => perform(refresh)}>Refresh saved answers</button>
          <button className="btn-secondary" onClick={() => save(unsaved.questionId, unsaved.option)}>Retry save</button>
          <button className="btn-secondary" onClick={() => perform(async () => { await refresh(); setUnsaved(null); })}>Keep server-saved selections</button>
        </div>}
        {unsaved && closed && <p role="alert">The latest selection was not confirmed. Only previously saved answers are counted.</p>}
        {!closed && !confirm && <button className="btn-primary" disabled={busy || Boolean(unsaved)} onClick={() => setConfirm(true)}>Review submission</button>}
        {confirm && !closed && <div><p>Submit {attempt.answered_count} saved answers and leave {attempt.unanswered_count} unanswered?</p>
          <button className="btn-primary" disabled={busy || Boolean(unsaved)} onClick={() => operation(`/${attempt.id}/submit`)}>Confirm submission</button>
          <button className="btn-secondary" disabled={busy} onClick={() => setConfirm(false)}>Keep working</button>
        </div>}
      </>}
      {!result && (attempt?.status === "submitted" || attempt?.status === "finalized" || error) &&
        <button className="btn-secondary" disabled={busy} onClick={() => perform(refresh)}>Refresh assessment status</button>}
      {result && <>
        <BaselineResult value={result} />
        <Link className="btn-primary" to="/internships">Continue to internships</Link>
      </>}
    </section>
    <History />
  </div>;
}

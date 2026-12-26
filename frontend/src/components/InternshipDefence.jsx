import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { apiClient } from "../api/client";
import { workspaceUrl } from "../lib/internshipWorkspaceRoutes";
import WorkplaceCompetencyResults from "./WorkplaceCompetencyResults";

export default function InternshipDefence({ workspace, sprint, refresh, mutable, overdue, lifecycleRevision, onRunning, onAssessment }) {
  const path = `/api/internships-v2/workspaces/${workspace.id}/sprints/${sprint.number}/defence`;
  const [state, setState] = useState(null);
  const [index, setIndex] = useState(0);
  const [draft, setDraft] = useState("");
  const [offset, setOffset] = useState(0);
  const [clock, setClock] = useState(Date.now());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [loadedScope, setLoadedScope] = useState(null);
  const question = state?.questions[index];
  const saved = state?.answers[question?.id] ?? "";
  const dirty = draft !== saved;
  const scope = `${workspace.status}:${lifecycleRevision}`;
  const canAct = mutable && loadedScope === scope && workspace.status === "sprint_review" && sprint.status === "review";

  function update(next, loadAnswer = false) {
    setState(next);
    if (next) {
      setOffset(Date.parse(next.server_time) - Date.now());
      if (loadAnswer) setDraft(next.answers[next.questions[index]?.id] ?? "");
    }
  }

  useEffect(() => {
    let cancelled = false;
    apiClient.get(path).then(({ data }) => {
      if (cancelled) return;
      setState(data);
      setLoadedScope(scope);
      setIndex(0);
      setOffset(data ? Date.parse(data.server_time) - Date.now() : 0);
      setDraft(data?.answers[data.questions[0]?.id] ?? "");
    }).catch(failure => { if (!cancelled) setError(failure.message); });
    return () => { cancelled = true; };
  }, [path, scope]);

  useEffect(() => {
    if (state?.status !== "started") return undefined;
    const timer = setInterval(() => setClock(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [state?.status]);

  useEffect(() => {
    if (busy || !["generating", "evaluating"].includes(state?.status)) return undefined;
    const timer = setInterval(async () => {
      try {
        const { data } = await apiClient.get(path);
        setState(data);
        if (data?.status === "reviewed") await refresh();
      } catch (failure) {
        setError(failure.message);
      }
    }, 2500);
    return () => clearInterval(timer);
  }, [busy, path, refresh, state?.status]);

  const remaining = state?.status === "started"
    ? Math.max(0, Math.ceil((Date.parse(state.deadline_at) - clock - offset) / 1000)) : null;
  const running = remaining > 0;
  useEffect(() => {
    onRunning?.(running);
    return () => onRunning?.(false);
  }, [onRunning, running]);
  const answerWindowOpen = remaining > 0;
  useEffect(() => {
    if (remaining !== 0) return;
    apiClient.get(path).then(({ data }) => setState(data)).catch(failure => setError(failure.message));
  }, [remaining, path]);

  useEffect(() => {
    if (!canAct || !dirty || busy || error || !question || !answerWindowOpen || state.status !== "started") return undefined;
    const timer = setTimeout(async () => {
      setBusy(true);
      try {
        const { data } = await apiClient.put(path + "/answers/" + encodeURIComponent(question.id), {
          revision: state.answer_revision, answer: draft,
        });
        setState(data);
      } catch (failure) {
        setError(failure.message);
      } finally {
        setBusy(false);
      }
    }, 600);
    return () => clearTimeout(timer);
  }, [canAct, dirty, busy, error, question, answerWindowOpen, state, draft, path]);

  async function action(name, body = {}) {
    setBusy(true);
    setError("");
    try {
      const { data } = await apiClient.post(path + "/" + name, body, { timeout: name === "evaluate" ? 245000 : 125000 });
      update(data, true);
      if (data.status === "reviewed") await refresh();
    } catch (failure) {
      setError(failure.message);
      if (name === "evaluate" && !failure.status) {
        // An interrupted POST may have reached the API. Check the saved operation
        // before offering another submission; never replay the write automatically.
        try {
          const { data } = await apiClient.get(path);
          update(data, true);
          if (["evaluating", "reviewed"].includes(data?.status)) setError("");
        } catch {
          // Keep the transport error and saved answers visible while disconnected.
        }
      }
      await refresh().catch(() => {});
    } finally {
      setBusy(false);
    }
  }

  const result = state?.assessment;
  useEffect(() => {
    if (result) onAssessment?.(sprint.number, result, state.competency_labels);
  }, [result, onAssessment, sprint.number, state?.competency_labels]);
  return <section className="card space-y-4 p-5">
    <h2 className="text-xl font-bold">Sprint {sprint.number} technical defence</h2>
    {error && <div role="alert"><p>{error}</p><button className="btn-secondary" onClick={async () => {
      try {
        const { data } = await apiClient.get(path);
        update(data, true);
        setLoadedScope(scope);
        setError("");
      } catch (failure) { setError(failure.message); }
    }}>Reload saved answers</button></div>}
    {canAct && (!state || state.status === "generation_failed") &&
      <button className="btn-primary" disabled={busy} onClick={() => action("prepare")}>
        {state ? "Retry question preparation" : "Prepare defence"}
      </button>}
    {["generating", "evaluating"].includes(state?.status) && <p role="status">Processing defence…</p>}
    {state?.status === "evaluation_failed" && <div role="alert" className="space-y-2">
      <p>{state.failure_code === "answer_integrity_unverified" ? "The saved answer record could not be verified. Contact support before retrying; no score has been assigned." : state.failure_code?.startsWith("provider_") ? "The AI service is unavailable. Your submitted answers are saved. You can retry evaluation when ready." : "We could not complete the Technical Defence evaluation. Your submitted answers are saved. You can retry evaluation when ready."}</p>
    </div>}
    {state?.status === "generation_failed" && <p role="alert">We could not prepare the Defence questions. Retry question preparation to continue.</p>}
    {state?.status === "ready" && <>
      <p>Answer five written questions about your sprint work. The 30-minute timer starts when you select Start defence and continues if you leave this page.</p>
      {canAct && <button className="btn-primary" disabled={busy || overdue} onClick={() => action("start")}>Start defence</button>}
    </>}
    {state?.status === "started" && question && <>
      <p role="timer">{Math.floor(remaining / 60)}:{String(remaining % 60).padStart(2, "0")} remaining</p>
      <nav aria-label="Defence questions" className="flex flex-wrap gap-2">{state.questions.map((item, position) =>
        <button className="btn-secondary" key={item.id} disabled={busy || dirty} aria-current={position === index ? "step" : undefined}
          onClick={() => { setIndex(position); setDraft(state.answers[item.id] ?? ""); }}>Question {position + 1}</button>)}</nav>
      <label className="block">{question.text}
        <textarea className="block w-full rounded border p-2" rows={6} value={draft} maxLength={2000}
          disabled={!canAct || busy || remaining === 0} onChange={event => setDraft(event.target.value)} />
      </label>
      <p role="status">{dirty ? "Saving answer…" : "Saved"}</p>
      {canAct && <button className="btn-primary" disabled={busy || dirty || remaining === 0}
        onClick={() => action("submit", { revision: state.answer_revision })}>Finalize saved answers</button>}
    </>}
    {canAct && ["submitted", "evaluation_failed"].includes(state?.status) && <button className="btn-primary" disabled={busy || overdue}
      onClick={() => action("evaluate")}>{state.status === "submitted" ? "Evaluate defence" : "Retry evaluation"}</button>}
    {["submitted", "evaluation_failed", "reviewed"].includes(state?.status) && state.questions?.length > 0 &&
      <details><summary>View saved Defence answers</summary>
        {state.questions.map(item => <div key={item.id} className="space-y-1 py-2">
          <p className="font-semibold">{item.text}</p>
          <p className="whitespace-pre-wrap">{state.answers[item.id] || "Unanswered"}</p>
        </div>)}
      </details>}
    {state?.accepted_work.map(item => <details key={item.ref}>
      <summary>{item.title} · Initial {item.initial_correctness ?? "—"} · Accepted {item.accepted_correctness}</summary>
      {Object.entries(item.evidence).map(([name, content]) => <div key={name}>
        <p>{name}</p><pre className="whitespace-pre-wrap break-words">{content}</pre>
      </div>)}
    </details>)}
    {result && <div className="space-y-3">
      <h3 className="text-lg font-bold">Sprint Review Performance · {result.review_performance}/100</h3>
      {result.defence_scoring && <p>{result.defence_scoring.answered} of {result.defence_scoring.question_count} answers submitted · evidence-based score ceiling {result.defence_scoring.ceiling}/100.</p>}
      <ul>{result.findings.map(item => <li key={item.question_id}>{item.question_id} · {item.feedback}</li>)}</ul>
      {["sprint", "cumulative"].map(scope => <details key={scope}><summary>{scope} competency assessment</summary>
        <ul>{result[scope + "_competencies"].filter(item => !["adaptability", "communication", "collaboration", "professional_judgment", "time_management"].includes(item.id)).map(item => <li key={item.id}>
          {state.competency_labels?.[item.id] ?? item.id} · {item.score == null ? "Insufficient evidence" : item.score + "/100 · " + result.levels[scope][item.id]} · {item.justification}
        </li>)}</ul>
        <WorkplaceCompetencyResults assessment={result} labels={state.competency_labels} scope={scope} />
      </details>)}
      <p>Manager satisfaction · {result.satisfaction.category}</p>
      {!result.satisfaction.timing_available && <p>Authoritative timing evidence was unavailable.</p>}
      <ul>{result.satisfaction.reasons.map(reason => <li key={reason}>{reason}</li>)}</ul>
      {result.adaptation && <p>Next sprint · {result.adaptation.difficulty} · {result.adaptation.rationale}</p>}
      {sprint.status === "completed" && workspace.sprints.find(item => item.number === sprint.number + 1)?.status === "active" &&
        <Link className="btn-primary inline-block" to={workspaceUrl(workspace.id, "tasks")}>Open Sprint {sprint.number + 1} tasks</Link>}
      {result.learning.map(item => <p key={item.dimension}>{item.dimension.replaceAll("_", " ")} · {item.observation}</p>)}
      {result.coverage_plan.map(item => <p key={item.competency_id}>
        {state.competency_labels?.[item.competency_id] ?? item.competency_id} · {item.recommendation}</p>)}
    </div>}
  </section>;
}

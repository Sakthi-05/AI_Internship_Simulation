import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { apiClient } from "../api/client";
import { baselinePath, remainingSeconds, serverOffset } from "../lib/phaseOne";
import { configurationPath } from "../lib/onboarding";
import AssessmentHistory from "./AssessmentHistory";
import BaselineExam from "./BaselineExam";
import BaselineIntroduction from "./BaselineIntroduction";

import { BaselineResult } from "./BaselineResults";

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

export function BaselineAssessment({ finalized, onExamChange, onResultsChange, onConfiguration }) {
  const { revision } = finalized;
  const [search, setSearch] = useSearchParams();
  const [state, setState] = useState(null);
  const [attempt, setAttempt] = useState(null);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [position, setPosition] = useState(0);
  const [remaining, setRemaining] = useState(null);
  const [unsaved, setUnsaved] = useState(null);
  const [confirm, setConfirm] = useState(false);
  const [acknowledged, setAcknowledged] = useState(false);
  const [phase, setPhase] = useState("");
  const [refreshRequired, setRefreshRequired] = useState(false);
  const pending = useRef(false);
  const examPending = useRef(false);
  const offset = useRef(0);
  const sequence = useRef(0);
  const expiryChecks = useRef(0);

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
    return response;
  }, [applyAttempt]);

  useEffect(() => {
    refresh().catch(err => { setError(err.message); setRefreshRequired(true); });
    return () => { sequence.current += 1; };
  }, [refresh, revision.id]);

  useEffect(() => {
    if (result?.attempt_id && search.get("baselineResult") !== result.attempt_id) {
      setSearch({ baselineResult: result.attempt_id }, { replace: true });
    }
  }, [result, search, setSearch]);

  const deadline = attempt?.status === "started" ? attempt.deadline_at : null;
  const expired = Boolean(deadline && remaining === 0);
  useEffect(() => {
    if (expired) setError("");
  }, [expired]);
  const inExam = ["started", "submitted", "finalized"].includes(attempt?.status);
  useEffect(() => {
    onExamChange(inExam && !result ? revision.id : null);
    return () => onExamChange(null);
  }, [inExam, onExamChange, result, revision.id]);
  useEffect(() => {
    onResultsChange(Boolean(result));
    return () => onResultsChange(false);
  }, [result, onResultsChange]);
  useEffect(() => {
    if (!deadline) return;
    const tick = () => setRemaining(remainingSeconds(deadline, offset.current));
    tick();
    window.addEventListener("focus", tick);
    document.addEventListener("visibilitychange", tick);
    const handle = setInterval(tick, 250);
    return () => {
      clearInterval(handle);
      window.removeEventListener("focus", tick);
      document.removeEventListener("visibilitychange", tick);
    };
  }, [deadline]);

  useEffect(() => {
    if (busy || phase || result || (error && attempt?.status !== "generating") ||
      !(["generating", "submitted"].includes(attempt?.status) || (deadline && remaining === 0))) return;
    const handle = setTimeout(() => {
      if (attempt.status !== "generating" && expiryChecks.current++ >= 8) {
        setError("Could not retrieve the latest assessment status.");
        return;
      }
      refresh().catch(() => setError("Could not retrieve the latest assessment status."));
    }, 1200);
    return () => clearTimeout(handle);
  }, [attempt, busy, deadline, phase, remaining, refresh, result, error]);

  async function recover() {
    const { data } = await apiClient.get(configurationPath);
    if (data.next_action !== "prepare_baseline" || data.finalized?.revision.id !== revision.id) {
      onConfiguration(data);
      return null;
    }
    const current = await refresh();
    setRefreshRequired(false);
    return current;
  }

  async function introduce(action) {
    if (pending.current || (action === "start" && (!acknowledged || refreshRequired))) return;
    pending.current = true;
    setError("");
    setPhase(action === "start" ? attempt?.status === "ready" ? "starting" : "preparing" : "refreshing");
    try {
      if (action === "legacy") {
        await apiClient.post(baselinePath + "/legacy-acknowledgement", { acknowledge: true });
      }
      const current = await recover();
      if (!current || action !== "start" || current.blockers.length) return;
      let prepared = current.attempt;
      if (prepared?.status !== "ready" && current.eligible_to_prepare) {
        const endpoint = prepared?.status === "generation_failed" ? `/${prepared.id}/retry` : "/prepare";
        prepared = (await apiClient.post(baselinePath + endpoint, undefined, { timeout: 185000 })).data;
        applyAttempt(prepared);
        if (prepared.status !== "ready") {
          await refresh();
          return;
        }
      }
      if (prepared?.status !== "ready") return;
      setPhase("starting");
      const { data } = await apiClient.post(`${baselinePath}/${prepared.id}/start`);
      applyAttempt(data);
      if (data.status !== "started") await refresh();
    } catch {
      try {
        const current = await recover();
        if (current && !["started", "submitted", "finalized", "generating"].includes(current.attempt?.status)) {
          setError(current.attempt?.status === "ready"
            ? "Your assessment is still prepared. Select Start assessment to try again."
            : "The assessment request could not be completed. Your technical profile is saved. Try again.");
        }
      } catch {
        setRefreshRequired(true);
        setError("We could not confirm the assessment status. Refresh it before trying again.");
      }
    } finally {
      pending.current = false;
      setPhase("");
    }
  }

  useEffect(() => {
    if (!unsaved || !deadline || remaining === 0) return;
    const warn = event => { event.preventDefault(); event.returnValue = ""; };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [unsaved, deadline, remaining]);

  useEffect(() => {
    if (!deadline) return;
    const reconnect = () => {
      if (!examPending.current) refresh().catch(() => setError("Connection interrupted. Refresh assessment status to try again."));
    };
    window.addEventListener("online", reconnect);
    return () => window.removeEventListener("online", reconnect);
  }, [deadline, refresh]);

  async function perform(kind, action) {
    if (examPending.current) return;
    examPending.current = true;
    setBusy(kind);
    setError("");
    sequence.current += 1;
    try { await action(); }
    catch {
      setError("The assessment request could not be confirmed. Check your connection and refresh the assessment status.");
    } finally {
      examPending.current = false;
      setBusy(false);
    }
  }

  function activeNow() {
    return deadline && remainingSeconds(deadline, offset.current) > 0;
  }

  function submit() {
    if (!activeNow() || unsaved) return;
    return perform("submit", async () => {
      try {
        const current = await refresh();
        if (current?.attempt?.status !== "started" || !activeNow()) return;
        const { data } = await apiClient.post(`${baselinePath}/${attempt.id}/submit`);
        setResult(data);
      } catch {
        const current = await refresh();
        if (current?.attempt?.status === "started") {
          setError("Submission was not confirmed. Review your saved responses before trying again.");
        }
      } finally {
        setConfirm(false);
      }
    });
  }

  function save(questionId, option) {
    if (!activeNow() || (unsaved && unsaved.questionId !== questionId)) return;
    return perform("save", async () => {
      setUnsaved({ questionId, option });
      const current = unsaved ? await refresh() : { attempt };
      if (current?.attempt?.status !== "started" || !activeNow()) return;
      const previous = current.attempt.saved_answers.find(row => row.question_id === questionId);
      if (unsaved && (previous?.selected_option_id ?? null) === option) {
        setUnsaved(null);
        return;
      }
      try {
        const { data } = await apiClient.put(`${baselinePath}/${attempt.id}/answers/${questionId}`, {
          option_id: option, expected_saved_at: previous?.saved_at ?? null,
        });
        setAttempt(before => before?.status === "started" && before.id === attempt.id
          ? { ...before, saved_answers: [...before.saved_answers.filter(row => row.question_id !== questionId), data] }
          : before);
        setUnsaved(null);
      } catch {
        const latest = await refresh();
        const persisted = latest?.attempt?.saved_answers.find(row => row.question_id === questionId);
        if (latest?.attempt?.status === "started" && (persisted?.selected_option_id ?? null) === option) setUnsaved(null);
        else if (latest?.attempt?.status === "started") setError("Your response could not be saved. Retry or keep the server-saved responses.");
      }
    });
  }

  if (!inExam) return <BaselineIntroduction finalized={finalized} state={state} attempt={attempt}
    acknowledged={acknowledged} onAcknowledge={setAcknowledged} phase={phase} error={error}
    refreshRequired={refreshRequired} start={() => introduce("start")} refresh={() => introduce("refresh")}
    acknowledgeLegacy={() => introduce("legacy")} />;
  if (!result && (!activeNow() || busy === "submit")) return <section className="baseline-panel" aria-busy={!error}>
    <h1 className="text-2xl font-bold">{error && attempt.status === "finalized" ? "Unable to load your assessment results"
      : error ? "Unable to verify assessment status" : busy === "submit" && activeNow() ? "Submitting your assessment" : "Assessment time has ended"}</h1>
    {error ? <>
      <p role="alert">{attempt.status === "finalized" ? "Your assessment has been completed. Please retry loading your results."
        : "Check the status of your existing assessment to recover your saved progress."}</p>
      <button className="onboarding-secondary" type="button" disabled={Boolean(busy)} onClick={() => {
        expiryChecks.current = 0;
        perform("refresh", refresh);
      }}>
        {attempt.status === "finalized" ? "Retry loading results" : "Retry status check"}
      </button>
    </> : <p role="status" className="flex items-center gap-2">
      <span className="onboarding-spinner" style={{ borderTopColor: "var(--royal-primary)" }} aria-hidden="true" />
      Your saved answers are being evaluated. Please wait while your results are prepared.
    </p>}
  </section>;
  if (!result) return <BaselineExam attempt={attempt} role={revision.role_label} skills={finalized.skills ?? []}
    position={position} navigate={setPosition} remaining={deadline ? remainingSeconds(deadline, offset.current) : remaining}
    closed={!activeNow()} busy={busy} unsaved={unsaved} error={error} save={save}
    refresh={() => perform("refresh", refresh)}
    discard={() => perform("refresh", async () => { await refresh(); setUnsaved(null); })}
    confirm={confirm} setConfirm={setConfirm} submit={submit} />;
  return <div className="space-y-5">
    <BaselineResult value={result} skills={finalized.skills} progression />
    <History />
  </div>;
}

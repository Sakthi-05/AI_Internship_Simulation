import { useCallback, useEffect, useRef, useState } from "react";
import { apiClient } from "../api/client";

const path = "/api/admin/internships-v2";
const count = new Intl.NumberFormat().format;
const label = value => (value || "").replaceAll("_", " ");
const descriptions = {
  suspend: "Block this student's access and pause their current internship clock. Saved work and assessments are retained.",
  restore: "Restore student access and the saved internship state. Work already evaluated may be published under the existing rules.",
  reconcile_timing: "Recompute active elapsed time for delivered workplace events from recorded clock exclusions. This does not change scores, evidence, deadlines or progression gates.",
};

function ActionDialog({ busy, onClose, children }) {
  const dialog = useRef(null);
  useEffect(() => { dialog.current.showModal(); }, []);
  return <dialog ref={dialog} aria-labelledby="admin-action-title"
    className="card m-auto w-[min(32rem,90vw)] p-5 text-text backdrop:bg-black/60"
    onCancel={event => { event.preventDefault(); if (!busy) onClose(); }}>
    {children}
  </dialog>;
}

export default function InternshipAdmin({ studentId }) {
  const [result, setResult] = useState(null);
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const [offset, setOffset] = useState(0);
  const [change, setChange] = useState(null);
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const load = useCallback(async () => {
    try {
      const response = await apiClient.get(path, { params: { q: query, status: status || undefined, offset, student_id: studentId } });
      setResult(response.data);
      setError("");
    } catch (failure) {
      setError(failure.message);
    }
  }, [query, status, offset, studentId]);
  useEffect(() => {
    const timer = setTimeout(load, 200);
    return () => clearTimeout(timer);
  }, [load]);
  async function apply(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const { data } = await apiClient.post(`${path}/${change.id}/actions`, {
        action: change.action, target_id: change.targetId, reason,
      }, { timeout: 215000 });
      setChange(null);
      setReason("");
      await load();
      setNotice(change.action === "reconcile_timing"
        ? (data.timing_changes?.length ? data.timing_changes.map(item =>
          `Event ${item.event_id}: ${item.before ?? "unrecorded"} → ${item.after} active seconds.`).join(" ")
          : "Timing reconciled. No delivered event clocks changed.")
        : change.action === "suspend" ? "Student access suspended."
          : change.action === "restore" ? "Student access restored." : `Action result: ${label(data.outcome)}.`);
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }
  return <section className="card space-y-4 p-5">
    <h2 className="text-xl font-semibold">Internship operations</h2>
    {error && <p role="alert" className="text-status-blocked">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    <div className="grid gap-2 sm:grid-cols-[minmax(0,20rem)_minmax(0,14rem)]">
      <input className="input" aria-label="Find internship student" placeholder="Search student" value={query}
        onChange={event => { setOffset(0); setQuery(event.target.value); }} />
      <select className="input" aria-label="Internship lifecycle" value={status}
        onChange={event => { setOffset(0); setStatus(event.target.value); }}>
        <option value="">All lifecycle states</option>
        {["active", "paused", "overdue", "sprint_review", "completed", "discontinued"].map(value =>
          <option key={value} value={value}>{label(value)}</option>)}
      </select>
    </div>
    {!result && !error && <p role="status">Loading internship records…</p>}
    {!result && error && <button className="btn-secondary" onClick={load}>Retry loading</button>}
    {result && <>
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-6">
        {Object.entries(result.counts).map(([key, value]) => <div key={key} className="rounded-xl border border-white/10 p-3">
          <p className="text-sm capitalize text-text-muted">{label(key)}</p><p className="font-display text-2xl font-bold">{count(value)}</p>
        </div>)}
      </div>
      {!result.items.length && <p role="status" className="py-4 text-text-muted">No internships match these filters.</p>}
      <ul className="space-y-2">{result.items.map(row => <li key={row.id} className="rounded border border-current/20 p-3">
        <details open={Boolean(studentId) || undefined}>
          <summary className="cursor-pointer">
            <span className="font-semibold">{row.student.replace(/^\[Synthetic demo\]\s*/i, "")}</span>{" "}
            {/^\[Synthetic demo\]/i.test(row.student) && <span className="chip">Demo</span>}
            <span className="chip capitalize">{label(row.status)}</span>
            {row.overdue && row.status !== "overdue" && <span className="chip">Overdue</span>}
            {row.suspended && <span className="chip">Access suspended</span>}
          </summary>
          <div className="my-3 space-y-2 text-sm">
            {row.role && <p className="text-text-muted">{row.role} · {row.domain} · Baseline {row.baseline == null ? "unavailable" : `${Number(row.baseline).toFixed(2)}%`}</p>}
            <ol className="mc-sprint-list" aria-label="Sprint progression">{row.sprints.map(sprint =>
              <li className="capitalize" key={sprint.number}><strong>Sprint {sprint.number}</strong> · {label(sprint.status)}</li>)}</ol>
            <p>{row.task_counts.accepted || 0} approved core tasks · {row.report_available ? "Report available" : "Report unavailable"}</p>
            {Object.values(row.task_counts).some(value => value > 0) && <progress className="w-full accent-brand-500"
              aria-label="Approved core tasks" value={row.task_counts.accepted ?? 0}
              max={Object.values(row.task_counts).reduce((total, value) => total + value, 0)} />}
          </div>
        </details>
        {row.coverage_blockers.length > 0 && <p>{row.coverage_blockers.map(item => item.label || label(item.competency || item.code)).join(", ")}</p>}
        {row.final_failure && <p>{label(row.final_failure)}</p>}
        <button className="btn-secondary mr-2" onClick={() => setChange({ id: row.id, student: row.student, action: row.suspended ? "restore" : "suspend" })}>
          {row.suspended ? "Restore access" : "Suspend access"}
        </button>
        {["failed", "pending"].includes(row.final_status) && <button className="btn-secondary"
          onClick={() => setChange({ id: row.id, student: row.student, action: "recover_final" })}>Recover final report</button>}
        {row.recoverable.map(item => <button className="btn-secondary mr-2" key={item.id}
          onClick={() => setChange({ id: row.id, student: row.student, action: item.action, targetId: item.id })}>
          {label(item.action)} · {label(item.failure) || "expired lease"}
        </button>)}
        <button className="btn-secondary" onClick={() => setChange({ id: row.id, student: row.student, action: "reconcile_timing" })}>
          Reconcile timing
        </button>
      </li>)}</ul>
      <div className="flex gap-2">
        <button className="btn-secondary" disabled={offset === 0} onClick={() => setOffset(offset - 25)}>Previous page</button>
        <button className="btn-secondary" disabled={result.items.length < 25} onClick={() => setOffset(offset + 25)}>Next page</button>
      </div>
    </>}
    {change && <ActionDialog busy={busy} onClose={() => { setChange(null); setReason(""); }}>
      <form onSubmit={apply} className="space-y-3">
      <h3 id="admin-action-title" className="text-lg font-semibold capitalize">{label(change.action)}</h3>
      <p className="text-sm text-text-muted">Apply this action to {change.student}?</p>
      {descriptions[change.action] && <p className="text-sm">{descriptions[change.action]}</p>}
      {error && <p role="alert" className="text-status-blocked">{error}</p>}
      <label className="block">Reason to {label(change.action)}
        <textarea className="input mt-1 w-full" value={reason} required minLength={3} maxLength={1000}
          onChange={event => setReason(event.target.value)} />
      </label>
      <button className="btn-primary mr-2" disabled={busy}>{busy ? "Applying…" : "Confirm action"}</button>
      <button className="btn-secondary" type="button" disabled={busy} onClick={() => { setChange(null); setReason(""); }}>Cancel</button>
    </form></ActionDialog>}
  </section>;
}

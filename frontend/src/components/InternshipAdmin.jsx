import { useCallback, useEffect, useState } from "react";
import { apiClient } from "../api/client";

const path = "/api/admin/internships-v2";
const label = value => (value || "").replaceAll("_", " ");

export default function InternshipAdmin() {
  const [result, setResult] = useState(null);
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("");
  const [offset, setOffset] = useState(0);
  const [change, setChange] = useState(null);
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const load = useCallback(async () => {
    try {
      const response = await apiClient.get(path, { params: { q: query, status: status || undefined, offset } });
      setResult(response.data);
    } catch (failure) {
      setError(failure.message);
    }
  }, [query, status, offset]);
  useEffect(() => {
    const timer = setTimeout(load, 200);
    return () => clearTimeout(timer);
  }, [load]);
  async function apply(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await apiClient.post(`${path}/${change.id}/actions`, {
        action: change.action, target_id: change.targetId, reason,
      }, { timeout: 215000 });
      setChange(null);
      setReason("");
      await load();
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }
  return <section className="card space-y-4 p-5">
    <h2 className="text-xl font-semibold">Versioned internship administration</h2>
    {error && <p role="alert">{error}</p>}
    <div className="flex flex-wrap gap-2">
      <input className="input" aria-label="Find internship student" placeholder="Search student" value={query}
        onChange={event => { setOffset(0); setQuery(event.target.value); }} />
      <select className="input" aria-label="Internship lifecycle" value={status}
        onChange={event => { setOffset(0); setStatus(event.target.value); }}>
        <option value="">All lifecycle states</option>
        {["active", "paused", "overdue", "sprint_review", "completed", "discontinued"].map(value =>
          <option key={value} value={value}>{label(value)}</option>)}
      </select>
    </div>
    {result && <>
      <p>{Object.entries(result.counts).map(([key, count]) => `${label(key)} ${count}`).join(" · ")}</p>
      <ul className="space-y-2">{result.items.map(row => <li key={row.id} className="rounded border border-current/20 p-3">
        <strong>{row.student} · {label(row.status)}{row.overdue && " · overdue"}{row.suspended && " · suspended"}</strong>
        {row.role && <p>{row.role} · {row.domain} · Theoretical baseline {row.baseline == null ? "unavailable" : `${row.baseline}%`}</p>}
        <p>{row.sprints.map(sprint => `Sprint ${sprint.number} ${sprint.status}`).join(" · ")}</p>
        <p>{row.task_counts.accepted || 0} approved core tasks · {row.report_available ? "Report available" : "Report unavailable"}</p>
        {row.coverage_blockers.length > 0 && <p>{row.coverage_blockers.map(item => label(item.competency || item.code)).join(", ")}</p>}
        {row.final_failure && <p>{label(row.final_failure)}</p>}
        <button className="btn-secondary mr-2" onClick={() => setChange({ id: row.id, action: row.suspended ? "restore" : "suspend" })}>
          {row.suspended ? "Restore access" : "Suspend access"}
        </button>
        {["failed", "pending"].includes(row.final_status) && <button className="btn-secondary"
          onClick={() => setChange({ id: row.id, action: "recover_final" })}>Recover final report</button>}
        {row.recoverable.map(item => <button className="btn-secondary mr-2" key={item.id}
          onClick={() => setChange({ id: row.id, action: item.action, targetId: item.id })}>
          {label(item.action)} · {label(item.failure) || "expired lease"}
        </button>)}
        <button className="btn-secondary" onClick={() => setChange({ id: row.id, action: "reconcile_timing" })}>
          Reconcile timing
        </button>
      </li>)}</ul>
      <div className="flex gap-2">
        <button className="btn-secondary" disabled={offset === 0} onClick={() => setOffset(offset - 25)}>Previous page</button>
        <button className="btn-secondary" disabled={result.items.length < 25} onClick={() => setOffset(offset + 25)}>Next page</button>
      </div>
      <h3 className="font-semibold">Gemini operations</h3>
      {result.operations.map(item => <p key={item.operation}>{label(item.operation)} · {item.requests} requests ·
        {" "}{item.retries} retries · {item.unvalidated} unvalidated · {item.tokens ?? "Unavailable"} tokens ·
        {" "}{Math.round(item.average_ms)} ms average</p>)}
      <h3 className="font-semibold">Administrative action history</h3>
      {result.audit.map(item => <p key={item.id}>{new Date(item.occurred_at).toLocaleString()} ·
        {" "}{label(item.action)} · {item.outcome} · {item.reason}</p>)}
    </>}
    {change && <form onSubmit={apply} className="space-y-2">
      <label className="block">Reason to {label(change.action)}
        <textarea className="input mt-1 w-full" value={reason} required minLength={3} maxLength={1000}
          onChange={event => setReason(event.target.value)} />
      </label>
      <button className="btn-primary mr-2" disabled={busy}>Confirm action</button>
      <button className="btn-secondary" type="button" onClick={() => setChange(null)}>Cancel</button>
    </form>}
  </section>;
}

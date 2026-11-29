import { useCallback, useEffect, useState } from "react";
import { apiClient } from "../api/client";

const hours = seconds => seconds == null ? "Unavailable" : `${(seconds / 3600).toFixed(1)} hours`;

export default function InternshipTiming({ workspace, refresh }) {
  const [timing, setTiming] = useState(null);
  const [pending, setPending] = useState(false);
  const [form, setForm] = useState(null);
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const base = `/api/internships-v2/workspaces/${workspace.id}/timing`;
  const load = useCallback(() => apiClient.get(base).then(({ data }) => setTiming(data))
    .catch(failure => setError(failure.code === "ACCOUNT_SUSPENDED" ? "Account suspended" : failure.message)), [base]);
  useEffect(() => {
    load();
    const timer = setInterval(load, 15000);
    return () => clearInterval(timer);
  }, [load, workspace.status]);
  async function apply(action) {
    setPending(true);
    setError("");
    try {
      const { data } = await apiClient.post(base, { action, reason, request_id: crypto.randomUUID() });
      setTiming(data);
      setForm(null);
      setReason("");
      await refresh();
    } catch (failure) {
      setError(failure.code === "ACTIVE_DEFENCE_CANNOT_PAUSE" ? "Finish your active technical defence before pausing." : failure.message);
    } finally {
      setPending(false);
    }
  }
  const active = ["active", "paused", "sprint_review"].includes(workspace.status);
  const overdue = timing?.sprints.some(sprint => sprint.overdue);
  return <section className="card space-y-3 p-5">
    <h2 className="text-xl font-semibold">Internship timing</h2>
    {error && <p role="alert">{error}</p>}
    {timing && <>
      <p>28 planned days · {hours(timing.elapsed_seconds)} actionable elapsed · {timing.pause_count} pauses</p>
      <p className="text-sm">Actual work hours are unobservable. Closing this page leaves the clock running.</p>
      <ul className="grid gap-2 sm:grid-cols-2">
        {timing.sprints.map(sprint => <li key={sprint.number} className="rounded border border-current/20 p-2">
          <strong>Sprint {sprint.number}{sprint.overdue && " · Overdue"}</strong>
          <p>{hours(sprint.elapsed_seconds)} elapsed · {hours(sprint.remaining_seconds)} remaining</p>
        </li>)}
      </ul>
    </>}
    {active && <div className="flex flex-wrap gap-2">
      <button className="btn-secondary" disabled={pending} onClick={() => apply(workspace.status === "paused" ? "resume" : "pause")}>
        {workspace.status === "paused" ? "Resume internship" : "Pause internship"}
      </button>
      {overdue && <button className="btn-primary" onClick={() => setForm("extension")}>Request extension</button>}
      <button className="btn-secondary" onClick={() => setForm("discontinue")}>Discontinue internship</button>
    </div>}
    {workspace.status === "paused" && <p role="status">Paused. Accepted work and history are read-only.</p>}
    {form && <form className="space-y-2" onSubmit={event => { event.preventDefault(); apply(form); }}>
      <label className="block">
        {form === "extension" ? "Reason and recovery plan" : "Reason for discontinuing"}
        <textarea className="input mt-1 w-full" required maxLength={1000} value={reason}
          onChange={event => setReason(event.target.value)} />
      </label>
      {form === "discontinue" && <p>This ends the internship permanently and preserves completed work.</p>}
      <button className="btn-primary mr-2" disabled={pending}>
        {form === "extension" ? "Submit recovery plan" : "Confirm discontinuation"}
      </button>
      <button className="btn-secondary" type="button" onClick={() => setForm(null)}>Cancel</button>
    </form>}
  </section>;
}

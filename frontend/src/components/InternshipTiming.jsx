import { useState } from "react";

const hours = seconds => seconds == null ? "Unavailable" : `${(seconds / 3600).toFixed(1)} hours`;

export default function InternshipTiming({ workspace, timing, statusCheck, transition, busy, defenceRunning }) {
  const [form, setForm] = useState(null);
  const [reason, setReason] = useState("");
  const pending = Boolean(statusCheck || busy);
  function apply(action) {
    if (pending) return;
    setForm(null);
    setReason("");
    transition({ action, reason, request_id: crypto.randomUUID() });
  }
  const active = ["active", "paused", "sprint_review"].includes(workspace.status);
  const overdue = timing?.sprints.some(sprint => sprint.overdue);
  return <section className="card space-y-3 p-5">
    <h2 className="text-xl font-semibold">Internship timing</h2>
    {statusCheck === "checking" && <p role="status">Checking saved internship status…</p>}
    {statusCheck === "unresolved" && <div role="alert">
      <p>The saved internship status could not be verified.</p>
      <button className="btn-secondary" type="button" onClick={() => transition()}>Retry status check</button>
    </div>}
    {timing && <>
      <p>{timing.planned_seconds / 86400} planned days · {hours(timing.elapsed_seconds)} actionable elapsed · {timing.pause_count} pauses</p>
      <p className="text-sm">Actual work hours are unobservable. Actionable time excludes pauses and other recorded interruptions.</p>
      <ul className="grid gap-2 sm:grid-cols-2">
        {timing.sprints.map(sprint => <li key={sprint.number} className="rounded border border-current/20 p-2">
          <strong>Sprint {sprint.number}{sprint.overdue && " · Overdue"}</strong>
          <p>{hours(sprint.elapsed_seconds)} elapsed · {hours(sprint.remaining_seconds)} remaining</p>
        </li>)}
      </ul>
    </>}
    {active && <div className="flex flex-wrap gap-2">
      <button className="btn-secondary" disabled={pending || (workspace.status !== "paused" && defenceRunning)} onClick={() => apply(workspace.status === "paused" ? "resume" : "pause")}>
        {workspace.status === "paused" ? "Resume internship" : "Pause internship"}
      </button>
      {overdue && <button className="btn-primary" disabled={pending} onClick={() => setForm("extension")}>Request extension</button>}
      <button className="btn-secondary" disabled={pending} onClick={() => setForm("discontinue")}>Discontinue internship</button>
    </div>}
    {workspace.status === "paused" && <p role="status">Paused. Accepted work and history are read-only.</p>}
    {active && form && <form className="space-y-2" onSubmit={event => { event.preventDefault(); apply(form); }}>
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

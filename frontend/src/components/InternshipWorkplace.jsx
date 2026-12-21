import { useCallback, useEffect, useRef, useState } from "react";
import { apiClient } from "../api/client";

const timeout = { timeout: 220_000 };
const label = value => value?.replaceAll("_", " ");

function EventResponse({ path, event, active, busy, run }) {
  const [versions, setVersions] = useState([]);
  const [text, setText] = useState("");
  const [archive, setArchive] = useState(null);
  const [error, setError] = useState(null);
  const reload = useCallback(async () => {
    const response = await apiClient.get(path + "/responses");
    setVersions(response.data);
  }, [path]);

  useEffect(() => {
    reload().catch(failure => setError(failure.message));
  }, [reload, event.status]);

  const top = versions[0];
  useEffect(() => {
    if (top?.status !== "pending" || busy) return undefined;
    const interval = setInterval(() => reload().catch(failure => setError(failure.message)), 2500);
    return () => clearInterval(interval);
  }, [top?.status, busy, reload]);

  const format = event.specification.change?.format;
  const zip = format === "zip";
  const canRespond = active && event.status === "delivered"
    && ["written", "decision", "technical_change"].includes(event.specification.mode)
    && (event.category === "light" || event.acknowledged_at);
  const canSubmit = canRespond && (!top || top.status === "completed");
  const evaluate = (responseId, retry = false) => apiClient.post(
    path + "/responses/" + responseId + "/evaluate", {}, { ...timeout, params: { retry } },
  );

  function submit() {
    return run(async () => {
      const id = crypto.randomUUID();
      const saved = zip
        ? await apiClient.post(path + "/responses/zip", archive, {
          headers: { "Content-Type": "application/zip" }, params: { request_id: id },
        })
        : await apiClient.post(path + "/responses/text", { request_id: id, text });
      setText("");
      setArchive(null);
      await reload();
      await evaluate(saved.data.id);
      await reload();
    });
  }

  return <div className="space-y-3">
    {error && <p role="alert">{error}</p>}
    {active && event.status === "delivered" && event.specification.acknowledgement_hours && !event.acknowledged_at &&
      <button className="btn-secondary" disabled={busy} onClick={() => run(() => apiClient.post(path + "/acknowledge"))}>
        Acknowledge event
      </button>}
    {canSubmit && <div className="space-y-2">
      {zip
        ? <label className="block">Updated artifact ZIP
          <input key={top?.id ?? "new"} className="block" type="file" accept=".zip,application/zip"
            onChange={input => setArchive(input.target.files[0] ?? null)} />
        </label>
        : <label className="block">{format === "document" ? "Updated document" : "Your workplace response"}
          <textarea className="block w-full rounded border border-current/20 p-2" value={text} rows={4}
            maxLength={format ? 100000 : 6000} onChange={input => setText(input.target.value)} />
        </label>}
      <button className="btn-primary" disabled={busy || (zip ? !archive : !text.trim())} onClick={submit}>
        {top ? "Submit workplace revision" : "Submit workplace response"}
      </button>
    </div>}
    {top?.status === "pending" && <p role="status">Evaluating workplace response…</p>}
    {canRespond && ["submitted", "failed"].includes(top?.status) && <button className="btn-secondary" disabled={busy}
      onClick={() => run(async () => { await evaluate(top.id, top.status === "failed"); await reload(); })}>
      {top.status === "failed" ? "Retry workplace evaluation" : "Evaluate saved workplace response"}
    </button>}
    {versions.map(row => <div className="rounded border border-current/15 p-2" key={row.id}>
      <p><strong>Response {row.version}</strong> · {label(row.evaluation?.verdict ?? row.status)}</p>
      {row.failure_code && <p role="alert">{label(row.failure_code)}</p>}
      {row.evaluation && <p>{row.evaluation.feedback}</p>}
    </div>)}
  </div>;
}

export default function InternshipWorkplace({ workspace, task, refresh, mutable, lifecycleRevision, currentSprint }) {
  const base = `/api/internships-v2/workspaces/${workspace.id}/workplace`;
  const [chat, setChat] = useState(null);
  const [inbox, setInbox] = useState(null);
  const [agent, setAgent] = useState("manager");
  const [chatSlot, setChatSlot] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const request = useRef(null);

  const reload = useCallback(async () => {
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    const options = { signal: controller.signal };
    try {
      const [chatResult, inboxResult] = await Promise.all([
        apiClient.get(base + "/chat", { ...options, params: { slot_id: chatSlot || undefined } }),
        apiClient.get(base + "/events", options),
      ]);
      if (controller.signal.aborted) return;
      setChat(chatResult.data);
      setInbox(inboxResult.data);
    } catch (failure) {
      if (!controller.signal.aborted) throw failure;
    } finally {
      if (request.current === controller) request.current = null;
    }
  }, [base, chatSlot]);

  useEffect(() => {
    reload().catch(failure => setError(failure.message));
    return () => request.current?.abort();
  }, [reload, task?.task_id, task?.status, workspace.status, lifecycleRevision]);

  const pending = chat?.messages.some(item => item.status === "pending") || inbox?.events.some(item => item.status === "pending");
  useEffect(() => {
    if (!pending || busy) return undefined;
    const id = setInterval(() => {
      if (!request.current) reload().catch(failure => setError(failure.message));
    }, 3000);
    return () => clearInterval(id);
  }, [pending, busy, reload]);

  async function run(operation) {
    setBusy(true);
    setError(null);
    try {
      await operation();
      await reload();
      await refresh?.();
    } catch (failure) {
      setError(failure.message);
      await reload().catch(() => {});
      await refresh?.().catch(() => {});
    } finally {
      setBusy(false);
    }
  }

  const send = () => run(async () => {
    await apiClient.post(base + "/chat", {
      task_id: chat.task_id, agent_id: agent, request_id: crypto.randomUUID(), message,
    }, timeout);
    setMessage("");
  });
  const active = mutable && workspace.status === "active";
  const responsibilities = inbox?.events.filter(event => event.sprint_number === currentSprint
    && event.specification && ["delivered", "deferred"].includes(event.status)
    && event.specification.mode !== "informational").length ?? 0;

  return <section className="card space-y-5 p-5 sm:p-7">
    <h2 className="text-xl font-bold">Virtual workplace</h2>
    {error && <p role="alert">{error}</p>}
    <section className="space-y-3">
      <h3 className="font-semibold">Team chat</h3>
      {chat && <>
        <p>{chat.remaining} of 10 messages remaining for this core task.</p>
        {chat.history_slots?.length > 0 && <label className="block">Conversation history
          <select className="ml-2 rounded border border-current/20 p-1" value={chatSlot}
            onChange={event => setChatSlot(event.target.value)}>
            <option value="">Current task</option>
            {chat.history_slots.map(item => <option value={item.id} key={item.id}>Task {item.sequence}</option>)}
          </select>
        </label>}
        <label className="block">Workplace colleague
          <select className="ml-2 rounded border border-current/20 p-1" value={agent} onChange={event => setAgent(event.target.value)}>
            {chat.agents.map(item => <option value={item.id} key={item.id}>{item.name}</option>)}
          </select>
        </label>
        <p>{chat.agents.find(item => item.id === agent)?.responsibility}</p>
        {active && chat.can_send && <div className="space-y-2">
          <label className="block">Message to colleague
            <textarea className="block w-full rounded border border-current/20 p-2" rows={3} maxLength={2000}
              value={message} onChange={event => setMessage(event.target.value)} />
          </label>
          <button className="btn-primary" disabled={busy || pending || !chat.remaining || !message.trim()} onClick={send}>Send workplace message</button>
        </div>}
        {chat.messages.map(item => <div className="rounded border border-current/20 p-3" key={item.id}>
          <p><strong>You</strong> · {item.message}</p>
          {item.reply && <p><strong>{chat.agents.find(entry => entry.id === item.agent_id)?.name}</strong> · {item.reply}</p>}
          {item.status === "pending" && <p role="status">Waiting for the colleague…</p>}
          {item.status === "failed" && <>
            <p role="alert">{label(item.failure_code)}</p>
            <button className="btn-secondary" disabled={!active || busy || pending || !chat.can_send || !chat.remaining}
              onClick={() => run(() => apiClient.post(base + "/chat", {
                task_id: chat.task_id, agent_id: item.agent_id, request_id: item.request_id, message: item.message,
              }, { ...timeout, params: { retry: true } }))}>Retry message</button>
          </>}
        </div>)}
      </>}
    </section>
    <section className="space-y-3">
      <h3 className="font-semibold">Workplace inbox</h3>
      {active && inbox?.eligible && <button className="btn-secondary" disabled={busy}
        onClick={() => run(() => apiClient.post(base + "/events/prepare", {}, timeout))}>Check for a workplace event</button>}
      {responsibilities > 0 && <p role="status">{responsibilities} outstanding workplace action{responsibilities === 1 ? "" : "s"} must be resolved before sprint review.</p>}
      {inbox?.events.map(event => {
        const spec = event.specification;
        const path = base + "/events/" + event.id;
        return <article className="space-y-2 rounded border border-current/20 p-3" key={event.id}>
          <h4 className="font-semibold">{spec ? label(spec.event_type) : "Workplace event"} · {label(event.status)}</h4>
          {spec && <><p>{spec.description}</p>{spec.action && <p><strong>Required action</strong> · {spec.action}</p>}
            {spec.acknowledgement_hours && <p>Action window · 24 active hours{spec.resolution_policy === "before_sprint_review" ? "; resolve before sprint review" : ""}.
              {event.active_seconds == null ? " Active-time tracking is unavailable." :
                ` ${(event.active_seconds / 3600).toFixed(1)} actionable hours elapsed.`}
              {(event.acknowledgement_late || event.resolution_late) && " Recorded as late."}</p>}
            {spec.change && <ul className="list-disc pl-5">{spec.change.criteria.map(item => <li key={item.id}>{item.description}</li>)}</ul>}
            {spec.mode !== "informational" && <EventResponse path={path} event={event}
              active={active && event.sprint_number === currentSprint} busy={busy} run={run} />}
          </>}
          {event.status === "failed" && <button className="btn-secondary" disabled={busy || !active || event.sprint_number !== currentSprint}
            onClick={() => run(() => apiClient.post(path + "/retry", {}, timeout))}>Retry workplace event</button>}
        </article>;
      })}
    </section>
  </section>;
}

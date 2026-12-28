import Markdown from "react-markdown";
import { Link } from "react-router-dom";
import { workspaceUrl } from "../lib/internshipWorkspaceRoutes";
import { presentBehaviouralNarrative } from "../lib/behaviouralEvidencePresentation";
import { useCallback, useEffect, useRef, useState } from "react";
import { apiClient } from "../api/client";
import WorkplaceCompetencyResults from "./WorkplaceCompetencyResults";

const timeout = { timeout: 220_000 };
const label = value => value?.replaceAll("_", " ");
const team = { manager: "Manager", technical_lead: "Technical Lead", quality_reviewer: "QA Engineer", peer: "Teammates" };
const disabledReasons = {
  paused: "Team chat is unavailable while the internship is paused.",
  sprint_review: "Team chat is unavailable during sprint review.",
  technical_defence: "Team chat is unavailable during Technical Defence.",
  history: "This conversation is read-only. Select the current task to send a message.",
  no_current_task: "Team chat opens when a core task is available.",
  allowance_exhausted: "You have used all ten messages for this task.",
  completed: "The internship is complete. Conversation history is read-only.",
  discontinued: "The internship is closed. Conversation history is read-only.",
};
const eventReasons = {
  event_references_invalid: "The generated event cited invalid project evidence.",
  event_action_invalid: "The generated event did not meet the action requirements.",
  no_suitable_event: "No suitable event was generated for this workload.",
  workload_window_closed: "The sprint workload window closed before the event could be delivered.",
  event_context_changed: "The event no longer matched the current task or sprint context.",
  workplace_context_changed: "Workplace context changed before the event could be delivered.",
  workplace_artifact_superseded: "The artifact this event referred to was superseded.",
};

function Timestamp({ value }) {
  if (!value) return null;
  return <time dateTime={value} className="text-xs text-[var(--color-text-faint)]">
    {new Date(value).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}
  </time>;
}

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
        {format ? (top ? "Submit revised change" : "Submit revised deliverable") : top ? "Submit workplace revision" : "Submit workplace response"}
      </button>
    </div>}
    {top?.status === "pending" && <p role="status">Evaluating workplace responseâ€¦</p>}
    {canRespond && ["submitted", "failed"].includes(top?.status) && <button className="btn-secondary" disabled={busy}
      onClick={() => run(async () => { await evaluate(top.id, top.status === "failed"); await reload(); })}>
      {top.status === "failed" ? "Retry workplace evaluation" : "Evaluate saved workplace response"}
    </button>}
    {versions.map(row => <div className="rounded border border-current/15 p-2" key={row.id}>
      <p><strong>Response {row.version}</strong> Â· {label(row.evaluation?.verdict ?? row.status)}</p>
      <Timestamp value={row.created_at} />
      {row.text && <p className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap [overflow-wrap:anywhere]">{row.text}</p>}
      {row.format === "zip" && row.manifest?.length > 0 && <ul className="mt-2 list-disc pl-5 text-sm [overflow-wrap:anywhere]">
        {row.manifest.map(file => <li key={file.path}>{file.path}</li>)}
      </ul>}
      {row.failure_code && <p role="alert">{row.failure_code.startsWith("provider_") ? "The AI service is unavailable. Your response is saved." : label(row.failure_code)}</p>}
      {row.evaluation && <p>{row.evaluation.feedback}</p>}
      {row.evaluation?.findings?.length > 0 && <details><summary>Change criterion outcomes</summary>
        <ul className="space-y-2">{row.evaluation.findings.map(finding => <li key={finding.criterion_id}>
          <strong>{finding.passed ? "Met" : "Unmet"} · {finding.criterion_id}</strong>
          <p>{(event.specification?.change?.canonical?.evaluation_criteria ?? event.specification?.change?.criteria ?? []).find(item => item.id === finding.criterion_id)?.description}</p>
          <p>{finding.explanation}</p>{finding.excerpt && <blockquote className="border-l pl-2 text-sm break-words">{finding.excerpt}</blockquote>}
        </li>)}</ul></details>}
      {row.evaluation?.observations?.length > 0 && <details><summary>Behavioural observations</summary>
        <ul className="space-y-2">{row.evaluation.observations.map((observation, index) => <li key={index}>
          <strong>{label(observation.dimension)}</strong> · {label(observation.basis) || "Recorded observation"}
          <p>{presentBehaviouralNarrative(observation.explanation)}</p>{observation.excerpt && <blockquote className="border-l pl-2 text-sm">{observation.excerpt}</blockquote>}
        </li>)}</ul><p className="text-sm">Competency proficiency is assessed in the canonical sprint review.</p></details>}
    </div>)}
  </div>;
}

export function TaskChangeDetails({ workspace, taskId, active, busy, revision, refresh }) {
  const [events, setEvents] = useState([]);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState(null);
  const base = `/api/internships-v2/workspaces/${workspace.id}/workplace`;
  useEffect(() => {
    let current = true;
    apiClient.get(base + "/events").then(({ data }) => {
      if (current) { setEvents(data.events ?? []); setError(null); }
    }).catch(() => { if (current) setError("Revised task details could not be loaded. Refresh to retry."); });
    return () => { current = false; };
  }, [base, taskId, revision]);
  async function run(operation) {
    setWorking(true);
    setError(null);
    try {
      await operation();
      const { data } = await apiClient.get(base + "/events");
      setEvents(data.events ?? []);
      await refresh();
    } catch (failure) {
      setError(failure.message);
    } finally {
      setWorking(false);
    }
  }
  return <>{error && <p role="alert">{error}</p>}{events.filter(event => event.specification?.change?.canonical?.target_task_id === taskId).map(event => {
    const change = event.specification.change.canonical;
    return <section className="card space-y-3 p-5" key={event.id}>
      <h2 className="text-xl font-bold">Revised task specification · {label(event.status)}</h2>
      <p>Core acceptance is preserved. Acknowledge within 24 active hours and resolve before sprint review.</p>
      <h3 className="font-semibold">{change.effective.title}</h3>
      <p>{change.effective.objective}</p>
      <p>{change.effective.deliverable}</p>
      {change.target_path && <p>Change target · {change.target_path}. Additional files may accompany the ZIP only if unchanged.</p>}
      <h3 className="font-semibold">Requirement changes</h3>
      <ul className="list-disc pl-5">{change.delta.map(item => <li key={item.id}>
        {label(item.operation)} · {item.previous && <span className="line-through">{item.previous} </span>}{item.description}
      </li>)}</ul>
      <h3 className="font-semibold">Effective requirements</h3>
      <ul className="list-disc pl-5">{change.effective.requirements.map(item => <li key={item.id}>{item.description}</li>)}</ul>
      {(change.effective.constraints ?? []).length > 0 && <>
        <h3 className="font-semibold">Retained constraints</h3>
        <ul className="list-disc pl-5">{change.effective.constraints.map(item => <li key={item}>{item}</li>)}</ul>
      </>}
      <h3 className="font-semibold">Revised acceptance and regression criteria</h3>
      <ul className="list-disc pl-5">{change.evaluation_criteria.map(item => <li key={item.id}>{item.description}</li>)}</ul>
      <details><summary>Original accepted specification</summary>
        <p>{change.original.objective}</p><p>{change.original.deliverable}</p>
        <ul className="list-disc pl-5">{change.original.requirements.map(item => <li key={item.id}>{item.description}</li>)}</ul>
        <ul className="list-disc pl-5">{change.original.criteria.map(item => <li key={item.id}>{item.description}</li>)}</ul>
      </details>
      <EventResponse path={base + "/events/" + event.id} event={event} active={active} busy={busy || working} run={run} />
    </section>;
  })}</>;
}

export default function InternshipWorkplace({ workspace, task, refresh, mutable, lifecycleRevision, currentSprint, defenceRunning, reviews = {}, view, visible, eventId, notificationCount = 0 }) {
  const base = `/api/internships-v2/workspaces/${workspace.id}/workplace`;
  const [chat, setChat] = useState(null);
  const [inbox, setInbox] = useState(null);
  const [agent, setAgent] = useState("manager");
  const [chatSlot, setChatSlot] = useState("");
  const [sprintFilter, setSprintFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [loadError, setLoadError] = useState(null);
  const request = useRef(null);
  const messagesRef = useRef(null);
  const nearBottom = useRef(true);
  const shownConversation = useRef("");
  const tab = view === "inbox" ? "inbox" : "chat";
  const followedEvent = useRef(null);
  const eventElements = useRef(new Map());
  const targetExists = inbox?.events.some(event => event.id === eventId);
  useEffect(() => {
    if (!visible || tab !== "inbox" || !eventId) {
      followedEvent.current = null;
      return;
    }
    setSprintFilter("");
    setStatusFilter("");
  }, [visible, tab, eventId]);
  useEffect(() => {
    if (!visible || tab !== "inbox" || !targetExists || sprintFilter || statusFilter || followedEvent.current === eventId) return;
    const target = eventElements.current.get(eventId);
    if (!target) return;
    followedEvent.current = eventId;
    target.open = true;
    target.querySelector("summary")?.focus({ preventScroll: true });
    target.scrollIntoView({ block: "start" });
  }, [visible, tab, targetExists, eventId, sprintFilter, statusFilter]);

  const reload = useCallback(async () => {
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    const options = { signal: controller.signal };
    try {
      const [chatResult, inboxResult] = await Promise.allSettled([
        apiClient.get(base + "/chat", { ...options, params: { slot_id: chatSlot || undefined } }),
        apiClient.get(base + "/events", options),
      ]);
      if (controller.signal.aborted) return;
      if (chatResult.status === "fulfilled") setChat(chatResult.value.data);
      if (inboxResult.status === "fulfilled") setInbox(inboxResult.value.data);
      setLoadError(inboxResult.status === "rejected" ? "Workplace inbox could not be loaded."
        : chatResult.status === "rejected" ? "Team chat could not be loaded. Workplace actions are still available." : null);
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

  useEffect(() => {
    if (visible && tab === "inbox" && eventId) reload().catch(failure => setError(failure.message));
  }, [visible, tab, eventId, notificationCount, reload]);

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

  const selected = chat?.agents.find(item => item.id === agent);
  const conversation = chat?.messages.filter(item => item.agent_id === agent) ?? [];
  const conversationKey = `${chatSlot}:${agent}`;
  const newest = conversation.at(-1);
  useEffect(() => {
    const panel = messagesRef.current;
    if (!panel || !visible || tab !== "chat") return;
    if (shownConversation.current !== conversationKey || nearBottom.current) {
      panel.scrollTop = panel.scrollHeight;
      nearBottom.current = true;
    }
    shownConversation.current = conversationKey;
  }, [conversationKey, newest?.id, newest?.reply, visible, tab]);
  const canCompose = active && !defenceRunning && chat?.can_send && chat.unavailable_reason !== "allowance_exhausted";
  const allowance = active && chat?.can_send && chat.remaining != null;
  const unavailable = defenceRunning || chat?.unavailable_reason === "technical_defence" ? disabledReasons.technical_defence
    : disabledReasons[workspace.status] || disabledReasons[chat?.unavailable_reason]
      || (!mutable ? "Team chat is unavailable while workspace access is restricted."
        : !chat?.can_send ? disabledReasons.no_current_task : null);
  const events = inbox?.events.filter(event => (!sprintFilter || String(event.sprint_number) === sprintFilter)
    && (!statusFilter || (statusFilter === "acknowledged"
      ? event.status === "delivered" && event.acknowledged_at : event.status === statusFilter))) ?? [];
  const sortedEvents = [...events].sort((a, b) => Number(b.status === "delivered") - Number(a.status === "delivered"));
  const fieldClass = "rounded-lg border border-[var(--color-border)] bg-[var(--color-surface)] px-3 py-2";

  return <section className="min-w-0 space-y-6" aria-label="Virtual workplace">
    <nav className="sw-tabs" aria-label="Workplace views">
      <Link aria-current={tab === "chat" ? "page" : undefined} to={workspaceUrl(workspace.id, "workplace", "chat")}>Team Chat</Link>
      <Link aria-current={tab === "inbox" ? "page" : undefined} to={workspaceUrl(workspace.id, "workplace", "inbox")}>
        Workplace Inbox{notificationCount > 0 && <span className="sw-count" aria-label={`${notificationCount} pending actions`}>{notificationCount}</span>}
      </Link>
    </nav>
    {error && <p role="alert">{error}</p>}
    {loadError && <div className="card space-y-2 p-4" role="alert"><p>{loadError}</p>
      <button className="btn-secondary" disabled={busy} onClick={() => reload().catch(failure => setError(failure.message))}>Reload workplace</button>
    </div>}
    <section className="sw-chat" aria-label="Team chat" hidden={tab !== "chat"}>
      <div className="border-b border-[var(--color-border)] px-4 py-4 sm:px-6">
        <h3 className="font-semibold">Team chat</h3>
        {chat?.task_title && <p className="text-sm">Task {chat.task_sequence} · {chat.task_title}</p>}
        {!chat?.task_title && chat?.task_sequence && <p className="text-sm">Task {chat.task_sequence} conversation</p>}
      </div>
      {!chat && !loadError && <p className="p-4" role="status">Loading team chat…</p>}
      {chat && <div className="sw-messenger">
        <aside className="sw-colleagues"
          aria-label="Team members">
          <div className="grid grid-cols-2 gap-2 md:grid-cols-1">
            {chat.agents.map(item => <button type="button" key={item.id} aria-pressed={agent === item.id}
              className={`rounded-lg border px-3 py-2 text-left text-sm font-medium ${agent === item.id
                ? "border-[var(--color-brand-400)] bg-[var(--color-brand-200)] text-slate-900"
                : "border-transparent hover:border-[var(--color-border)]"}`}
              onClick={() => setAgent(item.id)}>{team[item.id] || item.name}</button>)}
          </div>
          {chat.history_slots?.length > 0 && <label className="block space-y-1 text-sm">Conversation history
            <select className={`${fieldClass} block w-full`} value={chatSlot} onChange={event => {
              setChat(null);
              setChatSlot(event.target.value);
            }}>
              <option value="">Current task</option>
              {chat.history_slots.map(item => <option value={item.id} key={item.id}>Task {item.sequence}</option>)}
            </select>
          </label>}
        </aside>
        <div className="sw-active-conversation">
          <header className="border-b border-[var(--color-border)] px-4 py-3">
            <h4 className="font-semibold">{team[agent] || selected?.name || "Conversation"}</h4>
            {selected && <p className="text-sm text-[var(--color-text-muted)]">{selected.responsibility}</p>}
          </header>
          <div ref={messagesRef} className="sw-messages" aria-label="Conversation messages" tabIndex={0}
            onScroll={event => {
              const panel = event.currentTarget;
              nearBottom.current = panel.scrollHeight - panel.scrollTop - panel.clientHeight < 80;
            }}>
            {conversation.length === 0 && <p className="text-sm text-[var(--color-text-muted)]">No messages in this conversation.</p>}
            {conversation.map(item => <div className="space-y-2" key={item.id}>
              <div className="sw-bubble sw-you">
                <p className="text-xs font-semibold">You</p>
                <p className="whitespace-pre-wrap break-words [overflow-wrap:anywhere]">{item.message}</p>
                <Timestamp value={item.created_at} />
              </div>
              {item.reply && <div className="sw-bubble sw-colleague">
                <p className="text-xs font-semibold">{team[item.agent_id] || selected?.name}</p>
                <div className="sw-markdown"><Markdown skipHtml disallowedElements={["img"]}>{item.reply}</Markdown></div>
                <Timestamp value={item.finished_at} />
              </div>}
              {item.status === "pending" && <p role="status" className="text-sm">Waiting for a reply…</p>}
              {item.status === "failed" && <div className="space-y-2 text-sm">
                <p role="alert">The reply could not be processed. This message did not use your allowance.</p>
                {canCompose && <button className="btn-secondary" disabled={busy || pending || !chat.remaining}
                  onClick={() => run(() => apiClient.post(base + "/chat", {
                    task_id: chat.task_id, agent_id: item.agent_id, request_id: item.request_id, message: item.message,
                  }, { ...timeout, params: { retry: true } }))}>Retry message</button>}
              </div>}
            </div>)}
          </div>
          <div className="sw-composer">
            {allowance && <p className="text-sm">{chat.remaining} of {chat.message_limit ?? 10} messages remaining for this core task.</p>}
            {unavailable && <p role="status" className="text-sm text-[var(--color-text-muted)]">{unavailable}</p>}
            {canCompose && <div className="sw-send-row">
              <label className="block text-sm">Message to colleague
                <textarea className={`${fieldClass} mt-1 block w-full`} rows={2} maxLength={2000}
                  value={message} onChange={event => setMessage(event.target.value)} />
              </label>
              <button className="btn-primary" disabled={busy || pending || !chat.remaining || !message.trim()} onClick={send}>
                Send workplace message
              </button>
            </div>}
          </div>
        </div>
      </div>}
    </section>
    <section className="sw-inbox space-y-4" hidden={tab !== "inbox"}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 className="font-semibold">Workplace inbox</h3>
        {active && inbox?.eligible && <button className="btn-secondary" disabled={busy}
          onClick={() => run(() => apiClient.post(base + "/events/prepare", {}, timeout))}>{inbox.recovery?.eligible ? "Prepare replacement assessment" : "Check for a workplace event"}</button>}
      </div>
      <div className="flex flex-wrap gap-3">
        <label className="grid gap-1 text-sm">Sprint
          <select aria-label="Sprint" className={fieldClass} value={sprintFilter} onChange={event => setSprintFilter(event.target.value)}>
            <option value="">All sprints</option>
            {(workspace.sprints ?? []).map(sprint => <option key={sprint.number} value={sprint.number}>Sprint {sprint.number}</option>)}
          </select>
        </label>
        <label className="grid gap-1 text-sm">Event status
          <select aria-label="Event status" className={fieldClass} value={statusFilter} onChange={event => setStatusFilter(event.target.value)}>
            <option value="">All statuses</option>
            {["reserved", "pending", "deferred", "delivered", "acknowledged", "resolved", "failed", "cancelled", "skipped"].map(status =>
              <option key={status} value={status}>{label(status)}</option>)}
          </select>
        </label>
      </div>
      {(inbox?.recovery?.unavailable > 0 || inbox?.recovery?.required || inbox?.recovery?.completed > 0) && <div className="rounded-lg border border-[var(--color-border)] p-3 text-sm" role="status">
        {inbox.recovery.unavailable > 0 && <p>{inbox.recovery.unavailable} workplace assessment opportunities were unavailable due to system processing.</p>}
        {inbox.recovery.completed > 0 && <p>{inbox.recovery.completed} replacement assessment opportunities completed.</p>}
        <p>{inbox.recovery.required ? "Replacement assessment opportunities are required before the final sprint review."
          : inbox.recovery.completed > 0 ? "The replacement evidence has been recorded."
          : "Remaining scheduled workplace events can provide the required evidence. Any remaining gaps will be checked before the final sprint review."}</p>
        {inbox.recovery.missing?.length > 0 && <p>Evidence still needed: {inbox.recovery.missing.map(label).join(", ")}.</p>}
        {inbox.recovery.required && !inbox.recovery.eligible && <p>Resolve the outstanding action or retry the failed replacement event before another opportunity can be prepared.</p>}
      </div>}
      {responsibilities > 0 && <p role="status">{responsibilities} outstanding workplace action{responsibilities === 1 ? "" : "s"} must be resolved before sprint review.</p>}
      {!inbox && !loadError && <p role="status">Loading workplace inbox…</p>}
      {inbox && events.length === 0 && <p className="text-sm">{inbox.events.length ? "No events match these filters." : "No workplace events have been recorded."}</p>}
      {sortedEvents.map(event => {
        const spec = event.specification;
        const informational = spec?.mode === "informational";
        const notice = informational && ["delivered", "resolved"].includes(event.status);
        const path = base + "/events/" + event.id;
        const reason = eventReasons[event.failure_code] || label(event.failure_code);
        return <details className="sw-event" key={event.id} ref={element => {
          if (element) eventElements.current.set(event.id, element);
          else eventElements.current.delete(event.id);
        }} open={event.status === "delivered" || undefined}>
          <summary className="cursor-pointer rounded-xl px-4 py-3">
            <span className="font-semibold capitalize">{event.recovery_target ? `Replacement assessment: ${label(event.recovery_target)}` : spec ? label(spec.event_type) : `${event.category} workplace event`}</span>
            <span className="sw-status capitalize" data-status={event.status}>{notice ? "Informational" : event.status === "delivered" ? event.acknowledged_at ? "Acknowledged" : "Action pending" : label(event.status)}</span>
            <span className="sw-event-meta">Sprint {event.sprint_number}{spec?.agent_id && ` · ${team[spec.agent_id] || label(spec.agent_id)}`}</span>
          </summary>
          <div className="space-y-3 border-t border-[var(--color-border)] p-4">
            {event.opportunity_plan && !informational && <p className="text-sm">Planned competency opportunities · {event.opportunity_plan.assigned_dimensions.map(label).join(", ")}. Assessment depends on demonstrated evidence.</p>}
            {spec?.agent_id && <p className="text-sm">From <strong>{team[spec.agent_id] || label(spec.agent_id)}</strong></p>}
            {event.delivered_at && <p className="text-sm">Delivered <Timestamp value={event.delivered_at} /></p>}
            {event.acknowledged_at && <p className="text-sm">Acknowledged <Timestamp value={event.acknowledged_at} /></p>}
            {event.resolved_at && !notice && <p className="text-sm">Resolved <Timestamp value={event.resolved_at} /></p>}
            {notice && <p className="text-sm">No acknowledgement or response required.</p>}
            {event.system_unavailable && <p className="text-sm">System unavailable. No student response was required.</p>}
            {reason && <p className="text-sm">{reason}</p>}
            {spec && <><p>{spec.description}</p>{spec.action && <p><strong>Required action</strong> · {spec.action}</p>}
              {spec.acknowledgement_hours && <p className="text-sm">
                Acknowledge within {spec.acknowledgement_hours} active hours.
                {spec.resolution_policy === "before_sprint_review" && " Resolve before sprint review."}
                {spec.resolution_policy === "within_24_active_hours" && " Resolve within 24 active hours."}
                {event.active_seconds == null ? " Active-time tracking is unavailable."
                  : ` ${(event.active_seconds / 3600).toFixed(1)} actionable hours elapsed.`}
                {(event.acknowledgement_late || event.resolution_late) && " Recorded as late."}
              </p>}
              {spec.change && <ul className="list-disc pl-5">{spec.change.criteria.map(item => <li key={item.id}>{item.description}</li>)}</ul>}
              {!informational && <EventResponse path={path} event={event}
                active={active && event.sprint_number === currentSprint} busy={busy} run={run} />}
            </>}
            {event.status === "failed" && active && event.sprint_number === currentSprint &&
              <button className="btn-secondary" disabled={busy}
                onClick={() => run(() => apiClient.post(path + "/retry", {}, timeout))}>Retry workplace event</button>}
          </div>
        </details>;
      })}
    </section>
    <section className="sw-assessment" hidden={tab !== "inbox"}>
      <WorkplaceCompetencyResults assessment={Object.entries(reviews).sort(([a], [b]) => Number(b) - Number(a))[0]?.[1]?.assessment}
        labels={Object.entries(reviews).sort(([a], [b]) => Number(b) - Number(a))[0]?.[1]?.labels} title="Latest cumulative workplace assessment" />
    </section>
  </section>;
}

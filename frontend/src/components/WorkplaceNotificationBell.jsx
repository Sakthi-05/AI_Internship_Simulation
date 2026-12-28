import { useEffect, useId, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { workspaceUrl } from "../lib/internshipWorkspaceRoutes";

const sender = { manager: "Manager", technical_lead: "Technical Lead", quality_reviewer: "QA Engineer", peer: "Teammates" };
const label = value => String(value ?? "").replaceAll("_", " ");

function deadline(item) {
  const rules = [];
  if (!item.acknowledged && item.acknowledgement_hours != null) {
    rules.push(`Acknowledge within ${item.acknowledgement_hours} active hours`);
  }
  if (item.resolution_policy === "before_sprint_review") rules.push("Resolve before sprint review");
  if (item.resolution_policy === "within_24_active_hours") rules.push("Resolve within 24 active hours");
  return rules.join(" · ") || "No deadline recorded";
}

export default function WorkplaceNotificationBell({ workspaceId, notifications, unavailable, refresh }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const root = useRef(null);
  const button = useRef(null);
  const count = notifications.length;
  useEffect(() => {
    if (!open) return undefined;
    function dismiss(event) {
      if (!root.current?.contains(event.target)) setOpen(false);
    }
    document.addEventListener("pointerdown", dismiss);
    return () => document.removeEventListener("pointerdown", dismiss);
  }, [open]);
  return <div className="iw-notifications" ref={root} onKeyDown={event => {
    if (event.key === "Escape" && open) {
      event.stopPropagation();
      setOpen(false);
      button.current?.focus();
    }
  }}>
    <button type="button" ref={button} className="iw-notification-toggle" aria-controls={id} aria-expanded={open}
      aria-label={`Workplace notifications, ${count} pending ${count === 1 ? "action" : "actions"}`}
      onClick={() => { if (!open) refresh(); setOpen(value => !value); }}>
      <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" aria-hidden="true">
        <path strokeLinecap="round" strokeLinejoin="round" d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9m-8 12a2 2 0 0 0 4 0" />
      </svg>
      {count > 0 && <span className="iw-notification-count" aria-hidden="true">{count}</span>}
    </button>
    <section id={id} className="iw-notification-panel" aria-label="Pending workplace actions" hidden={!open}>
      <h2>Workplace notifications</h2>
      {unavailable && <p role="status">Notifications could not be refreshed.</p>}
      {!count && !unavailable && <p>No pending workplace actions.</p>}
      {count > 0 && <ul>{notifications.map(item => {
        const skills = item.recovery_target ? [item.recovery_target] : item.competencies;
        return <li key={item.id}><Link to={workspaceUrl(workspaceId, "workplace", "inbox", item.id)} onClick={() => setOpen(false)}>
          <strong className="capitalize">{item.recovery_target ? `Replacement assessment: ${label(item.recovery_target)}`
            : label(item.event_type) || "Workplace action"}</strong>
          <span>Sprint {item.sprint_number} · {sender[item.agent_id] || label(item.agent_id) || "Workplace team"}</span>
          <span>Competency: {skills?.length ? skills.map(label).join(", ") : "Not specified"}</span>
          <span>{deadline(item)}</span>
          <span><b>Required action:</b> {item.action || (!item.acknowledged ? "Acknowledge this event." : "Open the event to review the next step.")}</span>
        </Link></li>;
      })}</ul>}
    </section>
  </div>;
}

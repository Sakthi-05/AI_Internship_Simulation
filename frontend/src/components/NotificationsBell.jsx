import { useCallback, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { AnimatePresence, motion } from "framer-motion";
import { useNotifications } from "../hooks/useApi";

function NotificationPopup({ item, onDismiss, onOpen }) {
  const [hovered, setHovered] = useState(false);
  const [focused, setFocused] = useState(false);
  const paused = hovered || focused;
  useEffect(() => {
    if (paused) return;
    const timer = window.setTimeout(() => onDismiss(item.id), 7000);
    return () => window.clearTimeout(timer);
  }, [item.id, paused, onDismiss]);

  return (
    <motion.div
      layout="position"
      initial={{ opacity: 0, y: -10 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0 }}
      className="notification-popup"
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      onFocus={() => setFocused(true)}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setFocused(false);
      }}
    >
      <button type="button" className="min-w-0 flex-1 cursor-pointer p-4 text-left" onClick={() => onOpen(item)}>
        <span className="block text-xs font-semibold capitalize text-brand-500">
          {item.notification_type.replaceAll("_", " ")}
        </span>
        <span className="mt-1 line-clamp-3 text-sm text-text">{item.message}</span>
      </button>
      <button type="button" className="m-1 grid size-9 cursor-pointer place-items-center rounded-md text-xl text-text-muted hover:bg-surface-3"
        aria-label="Dismiss notification" onClick={() => onDismiss(item.id)}>×</button>
    </motion.div>
  );
}

export default function NotificationsBell({ companyId }) {
  const [open, setOpen] = useState(false);
  const { data: notifications, markRead } = useNotifications(companyId);
  const storageKey = `aiwse:notification-ids:${companyId}`;
  const known = useRef(null);
  const [startedAt] = useState(Date.now);
  const [visible, setVisible] = useState(!document.hidden);
  useEffect(() => {
    const update = () => setVisible(!document.hidden);
    document.addEventListener("visibilitychange", update);
    return () => document.removeEventListener("visibilitychange", update);
  }, []);
  const [pending, setPending] = useState([]);
  const dismiss = useCallback((id) => {
    setPending((items) => items.filter((item) => item.id !== id));
  }, []);

  useEffect(() => {
    // Wait for a visible tab so popups never expire in the background.
    if (!notifications || !visible) return;
    if (!known.current) {
      try {
        const saved = JSON.parse(sessionStorage.getItem(storageKey));
        if (Array.isArray(saved)) known.current = new Set(saved);
      } catch {
        // In-memory tracking still works when storage is unavailable.
      }
    }
    const unread = notifications.filter((item) => !item.is_read);
    const unreadIds = new Set(unread.map((item) => item.id));
    const arrivals = unread.filter((item) => known.current
      ? !known.current.has(item.id)
      : Date.parse(item.created_at) >= startedAt
    ).reverse();
    setPending((items) => [...items.filter((item) => unreadIds.has(item.id)), ...arrivals]);
    const ids = notifications.map((item) => item.id);
    known.current = new Set(ids);
    try {
      sessionStorage.setItem(storageKey, JSON.stringify(ids));
    } catch {
      // Storage may be disabled or full.
    }
  }, [notifications, visible, startedAt, storageKey]);

  const openNotification = (item) => {
    dismiss(item.id);
    setOpen(true);
    markRead.mutate(item.id);
  };

  const unread = (notifications || []).filter((n) => !n.is_read);

  return (
    <div className="relative">
      {createPortal(
        <div className="notification-stack" data-inbox-open={open} role="region" aria-label="New notifications" aria-live="polite" aria-relevant="additions">
          <AnimatePresence>
            {visible && pending.slice(0, 3).map((item) => (
              <NotificationPopup key={item.id} item={item} onDismiss={dismiss} onOpen={openNotification} />
            ))}
          </AnimatePresence>
        </div>,
        document.body
      )}
      <motion.button
        whileHover={{ y: -1 }}
        whileTap={{ scale: 0.96 }}
        onClick={() => setOpen((v) => !v)}
        aria-label={unread.length ? `Notifications, ${unread.length} unread` : "Notifications"}
        aria-expanded={open}
        className="relative grid size-10 cursor-pointer place-items-center rounded-lg border border-border text-brand-500 transition-colors hover:bg-surface-3"
      >
        <svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <path d="M18 9a6 6 0 1 0-12 0c0 6-3 6-3 8h18c0-2-3-2-3-8M10 21h4" />
        </svg>
        {unread.length > 0 && (
          <span className="absolute -right-1.5 -top-1.5 flex h-4 min-w-4 animate-pulse-soft items-center justify-center rounded-full bg-status-blocked px-1 text-[11px] font-bold text-white">
            {unread.length}
          </span>
        )}
      </motion.button>

      <AnimatePresence>
        {open && (
          <>
            <div className="fixed inset-0 z-40" onClick={() => setOpen(false)} />
            <motion.div
              initial={{ opacity: 0, y: -8, scale: 0.98 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: -8, scale: 0.98 }}
              transition={{ type: "spring", stiffness: 400, damping: 30 }}
              className="popover fixed right-3 top-14 z-50 mt-2 max-h-96 w-[min(20rem,92vw)] md:absolute md:right-0 md:top-full overflow-y-auto p-2"
            >
              <p className="eyebrow px-2 pb-1 pt-2">Inbox</p>
              {(notifications || []).length === 0 && (
                <div className="flex flex-col items-center px-3 py-6 text-center">
                  <span className="mb-2 text-2xl opacity-60">📭</span>
                  <p className="text-xs font-medium text-text-muted">All caught up</p>
                  <p className="mt-0.5 text-[11px] text-text-faint">No notifications yet.</p>
                </div>
              )}
              {(notifications || []).map((n) => (
                <motion.button
                  key={n.id}
                  whileHover={{ x: 2 }}
                  onClick={() => !n.is_read && markRead.mutate(n.id)}
                  className={`mb-1 block w-full rounded-xl border p-2.5 text-left text-xs transition-all ${
                    n.is_read
                      ? "border-transparent text-text-faint"
                      : "border-brand-400/25 bg-surface-3 text-text"
                  }`}
                >
                  <p className="flex items-center gap-1.5 font-semibold">
                    {!n.is_read && <span className="h-1.5 w-1.5 rounded-full bg-brand-300" />}
                    {n.notification_type.replace(/_/g, " ")}
                  </p>
                  <p className="mt-0.5 leading-relaxed text-text-muted">{n.message}</p>
                </motion.button>
              ))}
            </motion.div>
          </>
        )}
      </AnimatePresence>
    </div>
  );
}

import { useCallback, useEffect, useRef, useState } from "react";
import { apiClient } from "../api/client";

export default function useWorkplaceNotifications(workspaceId, status, taskStatus, revision) {
  const [snapshot, setSnapshot] = useState({ workspaceId: null, items: [], unavailable: false });
  const request = useRef(null);
  const refresh = useCallback(async () => {
    if (!workspaceId) return;
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    try {
      const { data } = await apiClient.get(`/api/internships-v2/workspaces/${encodeURIComponent(workspaceId)}/workplace/notifications`, {
        signal: controller.signal,
      });
      if (!controller.signal.aborted) setSnapshot({ workspaceId, items: Array.isArray(data) ? data : [], unavailable: false });
    } catch (failure) {
      if (controller.signal.aborted) return;
      setSnapshot(previous => ({
        workspaceId,
        items: previous.workspaceId === workspaceId && ![401, 403, 404].includes(failure.status) ? previous.items : [],
        unavailable: true,
      }));
    } finally {
      if (request.current === controller) request.current = null;
    }
  }, [workspaceId]);

  useEffect(() => {
    if (!workspaceId) return undefined;
    refresh();
    function refreshVisible() {
      if (document.visibilityState === "visible" && !request.current) refresh();
    }
    window.addEventListener("focus", refreshVisible);
    document.addEventListener("visibilitychange", refreshVisible);
    const timer = ["active", "paused", "sprint_review"].includes(status) ? setInterval(refreshVisible, 30_000) : null;
    return () => {
      request.current?.abort();
      request.current = null;
      window.removeEventListener("focus", refreshVisible);
      document.removeEventListener("visibilitychange", refreshVisible);
      clearInterval(timer);
    };
  }, [workspaceId, status, taskStatus, revision, refresh]);

  return { items: snapshot.workspaceId === workspaceId ? snapshot.items : [],
    unavailable: snapshot.workspaceId === workspaceId && snapshot.unavailable, refresh };
}

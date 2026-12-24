import { useCallback, useEffect, useRef, useState } from "react";
import { apiClient } from "../api/client";

export default function useVersionedWorkspace(workspaceId) {
  const path = `/api/internships-v2/workspaces/${workspaceId}`;
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [statusCheck, setStatusCheck] = useState(null);
  const [pollError, setPollError] = useState(false);
  const [busy, setBusy] = useState(false);
  const [lifecycleRevision, setLifecycleRevision] = useState(0);
  const snapshot = useRef(null);
  const request = useRef(null);
  const operation = useRef(false);
  const interruptedTransition = useRef(null);
  const pollNeedsRecovery = useRef(false);
  const mounted = useRef(false);

  const load = useCallback(async (scope) => {
    if (!mounted.current) return false;
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    const options = { signal: controller.signal };
    const get = async suffix => (await apiClient.get(path + suffix, options)).data;
    try {
      const previous = snapshot.current;
      let next;
      if (scope === "task" && previous) {
        const task = await get("/task");
        next = { ...previous, task };
        if (task?.status !== "generating") {
          const workspace = await get("");
          next = workspace.status === previous.workspace.status ? { ...next, workspace } : null;
        }
      } else if (scope === "timing" && previous) {
        const timing = await get("/timing");
        if (!timing.status || timing.status === previous.workspace.status) {
          next = { ...previous, timing };
        }
      }
      if (!next) {
        // Check timing first, then verify its lifecycle against the owner-scoped workspace.
        let timing = await get("/timing");
        const workspace = await get("");
        if (timing.status && timing.status !== workspace.status) {
          timing = await get("/timing");
          if (timing.status && timing.status !== workspace.status) throw new Error("Workspace status changed during the check.");
        }
        const task = await get("/task");
        next = { ...previous, workspace, task, timing };
        if (!previous || scope === "evidence" || scope === "reconcile" || previous.workspace.status !== workspace.status) {
          [next.artifacts, next.submittedTasks] = await Promise.all([get("/artifacts"), get("/submitted-tasks")]);
        }
      }
      if (controller.signal.aborted) return false;
      snapshot.current = next;
      setData(next);
      if (previous && (scope === "reconcile" || previous.workspace.status !== next.workspace.status)) {
        setLifecycleRevision(value => value + 1);
      }
      setError("");
      pollNeedsRecovery.current = false;
      setPollError(false);
      return true;
    } catch (failure) {
      if (controller.signal.aborted) return false;
      throw failure;
    } finally {
      if (request.current === controller) request.current = null;
    }
  }, [path]);

  useEffect(() => {
    mounted.current = true;
    load("evidence").catch(failure => setError(failure.message));
    return () => {
      mounted.current = false;
      request.current?.abort();
    };
  }, [load]);

  const refresh = useCallback(() => operation.current ? Promise.resolve(false) : load("evidence"), [load]);
  const generating = data?.task?.status === "generating";
  const hydrated = Boolean(data);
  useEffect(() => {
    if (!hydrated || statusCheck || busy) return undefined;
    let stopped = false;
    let timer;
    async function poll() {
      if (!request.current && !operation.current) {
        try {
          await load(pollNeedsRecovery.current ? "evidence" : generating ? "task" : "timing");
        } catch {
          if (!stopped) {
            pollNeedsRecovery.current = true;
            setPollError(true);
          }
        }
      }
      if (!stopped) timer = setTimeout(poll, pollNeedsRecovery.current ? 5000 : generating ? 2500 : 15000);
    }
    timer = setTimeout(poll, generating ? 2500 : 15000);
    return () => { stopped = true; clearTimeout(timer); };
  // Only restart the timer when hydration or the operation type changes.
  }, [hydrated, generating, statusCheck, busy, load]);

  async function transition(payload) {
    if (operation.current) return;
    operation.current = true;
    request.current?.abort();
    setStatusCheck("checking");
    setError("");
    setNotice("");
    let failure;
    try {
      if (payload) {
        try {
          await apiClient.post(path + "/timing", payload);
        } catch (reason) {
          failure = reason;
          if (!reason.status || reason.status >= 500) interruptedTransition.current = payload;
        }
      }
      if (!await load("reconcile")) return;
      setStatusCheck(null);
      if (failure?.status && failure.status < 500) {
        setError(failure.code === "ACTIVE_DEFENCE_CANNOT_PAUSE"
          ? "Finish your active technical defence before pausing." : failure.message);
      }
      const attempted = interruptedTransition.current;
      interruptedTransition.current = null;
      if (attempted) {
        const { workspace, timing } = snapshot.current;
        const committed = attempted.action === "extension"
          ? timing.sprints.some(sprint => sprint.extensions?.some(extension => extension.request_id === attempted.request_id))
          : attempted.action === "pause" ? workspace.status === "paused"
            : attempted.action === "resume" ? ["active", "sprint_review"].includes(workspace.status)
              : workspace.status === "discontinued";
        if (!committed) setNotice("The requested change is not reflected in the saved internship status.");
      }
    } catch {
      setStatusCheck("unresolved");
    } finally {
      operation.current = false;
    }
  }

  async function runTask(suffix) {
    if (operation.current || statusCheck) return;
    operation.current = true;
    request.current?.abort();
    setBusy(true);
    let failure;
    try {
      try {
        await apiClient.post(path + suffix, {}, { timeout: 215_000 });
      } catch (reason) {
        failure = reason;
      }
      await load("evidence");
      if (failure?.status && failure.status < 500) setError(failure.message);
    } catch {
      setStatusCheck("unresolved");
    } finally {
      operation.current = false;
      setBusy(false);
    }
  }

  return { data, error, notice, busy, statusCheck, pollError, lifecycleRevision, refresh, transition, runTask };
}

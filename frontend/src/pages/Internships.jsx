import { useCallback, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { apiClient } from "../api/client";
import InternshipSubmission from "../components/InternshipSubmission";
import InternshipWorkplace from "../components/InternshipWorkplace";
import InternshipDefence from "../components/InternshipDefence";
import InternshipFinal from "../components/InternshipFinal";
import InternshipTiming from "../components/InternshipTiming";
import { useAuth } from "../context/AuthContext";

const base = "/api/internships-v2";
const operationTimeout = { timeout: 215_000 };
const humanize = value => value?.replaceAll("_", " ").toLowerCase();
const failureText = code => code === "provider_authentication_failed"
  ? "The AI provider rejected the configured credentials. Your progress is saved."
  : "Generation could not finish. Your progress is saved.";

function Outline({ blueprint }) {
  return <>
    <p>{blueprint.workplace_context}</p>
    <p>{blueprint.scenario}</p>
    <div className="grid gap-4 md:grid-cols-2">
      <div><h3 className="font-semibold">Objectives</h3>
        <ul className="list-disc pl-5">{blueprint.objectives.map((item, index) => <li key={index}>{item}</li>)}</ul>
      </div>
      <div><h3 className="font-semibold">Scope</h3>
        <ul className="list-disc pl-5">{blueprint.scope_boundaries.map((item, index) => <li key={index}>{item}</li>)}</ul>
        <p className="mt-2">Out of scope · {blueprint.out_of_scope.join(", ")}</p>
      </div>
    </div>
    <ol className="grid gap-3 sm:grid-cols-2">
      {blueprint.milestones.map(milestone => <li className="rounded border border-current/20 p-3" key={milestone.sprint_number}>
        <strong>Sprint {milestone.sprint_number}</strong><p>{milestone.description}</p>
      </li>)}
    </ol>
    <p>Deliverables · {[...new Set(blueprint.slots.flatMap(slot => slot.artifact_categories))].map(humanize).join(", ")}</p>
  </>;
}

function BlueprintReview({ candidates, eligibility, busy, run, onConfirm }) {
  const [selection, setSelection] = useState(null);
  const [confirmation, setConfirmation] = useState(null);
  const original = candidates[0];
  const alternative = candidates.find(item => item.original_id);
  const selected = candidates.find(item => item.id === selection && item.status === "verified")
    ?? candidates.find(item => item.status === "verified");
  const waiting = candidates.find(item => item.status === "generating");
  return <section className="card space-y-4 p-5 sm:p-7">
    <h2 className="text-xl font-bold">Project blueprint</h2>
    <p>{humanize(eligibility.role_id)} · {humanize(eligibility.initial_difficulty)} · 28 planned days</p>
    {!original && <button className="btn-primary" disabled={busy} onClick={() => run("/blueprints/prepare")}>Generate blueprint</button>}
    {(waiting || busy) && <p role="status">Checking blueprint and internship status…</p>}
    {candidates.filter(item => item.status === "failed").map(item => <div key={item.id}>
      <p role="alert">{failureText(item.failure_code)}</p>
      <button className="btn-secondary" disabled={busy} onClick={() => run(`/blueprints/${item.id}/retry`)}>
        Retry {item.original_id ? "alternative blueprint" : "blueprint"}
      </button>
    </div>)}
    {alternative?.status === "verified" && <fieldset className="flex flex-wrap gap-4">
      <legend className="font-semibold">Select a project</legend>
      {[original, alternative].map(item => <label key={item.id} className="flex items-center gap-2">
        <input type="radio" name="project" checked={selected?.id === item.id}
          onChange={() => { setSelection(item.id); setConfirmation(null); }} />{item.blueprint.title}
      </label>)}
    </fieldset>}
    {selected && <>
      <h3 className="text-2xl font-bold">{selected.blueprint.title}</h3>
      <p>Confirmed stack · {selected.blueprint.technology_ids.map(humanize).join(", ")}</p>
      <Outline blueprint={selected.blueprint} />
      {!alternative && <button className="btn-secondary mr-2" disabled={busy}
        onClick={() => run(`/blueprints/${original.id}/alternative`)}>Generate one alternative</button>}
      {confirmation !== selected.id
        ? <button className="btn-primary" disabled={busy} onClick={() => setConfirmation(selected.id)}>Review start</button>
        : <div className="space-y-2">
          <p>Starting locks this blueprint and technology stack for the internship.</p>
          <button className="btn-primary mr-2" disabled={busy} onClick={() => onConfirm(selected.id)}>Confirm and start internship</button>
          <button className="btn-secondary" disabled={busy} onClick={() => setConfirmation(null)}>Keep reviewing</button>
        </div>}
    </>}
  </section>;
}

function TaskPanel({ workspace, assigned, busy, run }) {
  const path = `/workspaces/${workspace.id}/task`;
  const task = assigned?.task;
  return <section className="card space-y-4 p-5 sm:p-7">
    <h2 className="text-xl font-bold">Current task</h2>
    {workspace.status === "sprint_review" && <p role="status">{workspace.sprints.every(sprint => sprint.status === "completed")
      ? "All sprint reviews are complete. The final internship report is pending."
      : "The next sprint stays locked until the sprint review is finalized."}</p>}
    {workspace.status === "paused" && <p role="status">This internship is paused.</p>}
    {assigned?.status === "generating" && <p role="status">Generating and independently verifying the task…</p>}
    {assigned?.status === "generation_failed" && <p role="alert">{failureText(assigned.failure_code)}</p>}
    {workspace.status === "active" && assigned?.status === "generation_failed" &&
      <button className="btn-primary" disabled={busy} onClick={() => run(path + "/retry")}>Retry task generation</button>}
    {workspace.status === "active" && assigned?.status === "eligible" &&
      <button className="btn-primary" disabled={busy} onClick={() => run(path + "/prepare")}>Prepare task</button>}
    {task && <>
      <div><h3 className="text-2xl font-bold">{task.title}</h3>
        <p>{humanize(task.difficulty)} · {task.expected_hours.join("–")} planned hours · {task.submission_format === "zip" ? "ZIP archive" : "Document"}</p>
      </div>
      <p>{task.workplace_context}</p><p>{task.objective}</p>
      <h4 className="font-semibold">Requirements</h4>
      <ul className="list-disc pl-5">{task.requirements.map(item => <li key={item.id}>{item.description}</li>)}</ul>
      <h4 className="font-semibold">Deliverable</h4><p>{task.deliverable}</p>
      <h4 className="font-semibold">Acceptance criteria</h4>
      <ul className="list-disc pl-5">{task.criteria.map(item => <li key={item.id}>
        {item.description} · {humanize(item.classification)}<p>{item.expected_evidence}</p>
      </li>)}</ul>
      {Object.keys(assigned.dependencies ?? {}).length > 0 && <div>
        <h4 className="font-semibold">Accepted dependencies</h4>
        <ul className="list-disc pl-5">{Object.values(assigned.dependencies).flat().map(item =>
          <li key={item.version_id}>{item.logical_path} · version {item.version}</li>)}</ul>
      </div>}
      {assigned.status === "available" && workspace.status === "active" && <button className="btn-primary" disabled={busy}
        onClick={() => run(`${path}/${assigned.task_id}/start`)}>Start task</button>}
      {assigned.adaptation && <p>{assigned.adaptation.reason}</p>}
      {assigned.status === "started" && <p role="status">Task in progress.</p>}
    </>}
  </section>;
}

function AcceptedArtifact({ workspaceId, artifact }) {
  const [opened, setOpened] = useState(false);
  const [result, setResult] = useState(null);
  async function toggle() {
    setOpened(!opened);
    if (!opened && !result) {
      try {
        const { data } = await apiClient.get(`${base}/workspaces/${workspaceId}/artifacts/${artifact.version_id}`);
        setResult(data);
      } catch (failure) {
        setResult({ error: failure.message });
      }
    }
  }
  return <li>
    <button className="underline" onClick={toggle} aria-expanded={opened}>
      {artifact.logical_path} · {humanize(artifact.category)} · version {artifact.version}
    </button>
    {opened && (result?.error ? <p role="alert">{result.error}</p> :
      <pre className="mt-2 max-h-96 overflow-auto whitespace-pre-wrap break-words rounded border border-current/20 p-3 text-sm">
        {result ? result.content ?? "Content unavailable" : "Loading accepted artifact…"}
      </pre>)}
  </li>;
}

function Workspace({ workspace, task, artifacts, submittedTasks, busy, run, refresh }) {
  const [selectedTask, setSelectedTask] = useState(null);
  const workingTask = ["started", "awaiting_evaluation", "revision_required"].includes(task?.status) ? task.task_id : null;
  const evidenceTask = selectedTask ?? workingTask;
  const evidencePath = base + `/workspaces/${workspace.id}/task/${evidenceTask}`;
  return <>
    <section className="card space-y-4 p-5 sm:p-7">
      <div><h2 className="text-2xl font-bold">{workspace.title}</h2>
        <p>{humanize(workspace.status)} · {workspace.sprints.reduce((sum, sprint) => sum + sprint.planned_days, 0)} planned days</p>
      </div>
      <p>Locked stack · {workspace.locked_stack.map(item => humanize(item.technology_id)).join(", ")}</p>
      <nav aria-label="Internship sprints" className="grid gap-3 md:grid-cols-2">
        {workspace.sprints.map(sprint => <details className="rounded border border-current/20 p-3" key={sprint.number}>
          <summary>{sprint.name} · {humanize(sprint.status)}</summary>
          <p className="mt-2">{sprint.milestone}</p>
          <ol className="mt-2 list-decimal pl-5">{sprint.slots.map(slot =>
            <li key={slot.id}>{slot.objective} · {humanize(slot.status)}
              {slot.pending_improvements?.length > 0 && <ul className="list-disc pl-5">{slot.pending_improvements.map(item =>
                <li key={item}>Pending improvement · {item}</li>)}</ul>}
            </li>)}</ol>
        </details>)}
      </nav>
    </section>
    <InternshipTiming workspace={workspace} refresh={refresh} />
    {workspace.status !== "completed" && <TaskPanel workspace={workspace} assigned={task} busy={busy} run={run} />}
    {["sprint_review", "completed"].includes(workspace.status) && workspace.sprints.every(sprint => sprint.status === "completed") &&
      <InternshipFinal workspace={workspace} refresh={refresh} />}
    {workspace.sprints.filter(sprint => sprint.status === "review" || sprint.status === "completed").map(sprint =>
      <InternshipDefence key={sprint.number} workspace={workspace} sprint={sprint} refresh={refresh} />)}
    <InternshipWorkplace workspace={workspace} task={task} refresh={refresh} />
    {evidenceTask && <InternshipSubmission key={evidenceTask} path={evidencePath} onEvaluated={() => {
      setSelectedTask(evidenceTask);
      refresh().catch(() => {});
    }} />}
    {submittedTasks.length > 0 && <section className="card space-y-3 p-5 sm:p-7">
      <h2 className="text-xl font-bold">Task submission history</h2>
      {workingTask && selectedTask && selectedTask !== workingTask &&
        <button className="btn-secondary" onClick={() => setSelectedTask(null)}>Return to current task</button>}
      <ul className="space-y-2">{submittedTasks.map(item => <li key={item.task_id}>
        <button className="underline" onClick={() => setSelectedTask(item.task_id)}>
          Task {item.sequence} · {item.title} · specification {item.specification_revision} · {humanize(item.status)}
        </button>
      </li>)}</ul>
    </section>}
    {artifacts.length > 0 && <section className="card space-y-3 p-5 sm:p-7">
      <h2 className="text-xl font-bold">Accepted project artifacts</h2>
      <ul className="list-disc pl-5">{artifacts.map(item =>
        <AcceptedArtifact key={item.version_id} workspaceId={workspace.id} artifact={item} />)}</ul>
    </section>}
  </>;
}

export default function Internships() {
  const { auth } = useAuth();
  const [params, setParams] = useSearchParams();
  const workspaceId = params.get("workspace");
  const [history, setHistory] = useState([]);
  const [eligibility, setEligibility] = useState(null);
  const [candidates, setCandidates] = useState([]);
  const [workspace, setWorkspace] = useState(null);
  const [task, setTask] = useState(null);
  const [artifacts, setArtifacts] = useState([]);
  const [submittedTasks, setSubmittedTasks] = useState([]);
  const [blocker, setBlocker] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const [loaded, setLoaded] = useState(false);

  const refresh = useCallback(async () => {
    if (!auth) return;
    const response = await apiClient.get(base + "/history");
    setHistory(response.data);
    if (workspaceId) {
      const path = base + "/workspaces/" + workspaceId;
      const [current, assigned, accepted, submitted] = await Promise.all([
        apiClient.get(path), apiClient.get(path + "/task"), apiClient.get(path + "/artifacts"),
        apiClient.get(path + "/submitted-tasks"),
      ]);
      setWorkspace(current.data);
      setTask(assigned.data);
      setArtifacts(accepted.data);
      setSubmittedTasks(submitted.data);
      return;
    }
    setWorkspace(null);
    setTask(null);
    try {
      const current = await apiClient.get(base + "/eligibility");
      setEligibility(current.data);
      setBlocker(null);
      setCandidates((await apiClient.get(base + "/blueprints")).data);
    } catch (failure) {
      if (failure.status !== 409) throw failure;
      setEligibility(null);
      setBlocker(failure.code);
    }
  }, [auth, workspaceId]);

  useEffect(() => {
    refresh().catch(failure => setError(failure.message)).finally(() => setLoaded(true));
  }, [refresh]);

  const watching = task?.status === "generating" || candidates.some(item => item.status === "generating");
  useEffect(() => {
    if (!watching || busy) return undefined;
    const interval = setInterval(() => refresh().catch(failure => setError(failure.message)), 2500);
    return () => clearInterval(interval);
  }, [watching, busy, refresh]);

  async function run(path, open = false) {
    setBusy(true);
    setError(null);
    try {
      const response = await apiClient.post(base + path, {}, operationTimeout);
      if (open) setParams({ workspace: response.data.id });
      else await refresh();
    } catch (failure) {
      setError(failure.code === "STALE_BLUEPRINT" ? "Your profile changed. Generate a blueprint for your current profile." : failure.message);
      await refresh().catch(() => {});
    } finally {
      setBusy(false);
    }
  }

  return <main className="mx-auto max-w-5xl space-y-5 p-4 text-text sm:p-8">
    <header className="flex flex-wrap items-center justify-between gap-3">
      <h1 className="text-3xl font-bold">Your internships</h1><Link className="btn-secondary" to="/">Student onboarding</Link>
    </header>
    {!auth && <p>Sign in from student onboarding to continue.</p>}
    {error && <p role="alert">{error}</p>}
    {auth && !loaded && <p role="status">Loading internships…</p>}
    {auth && !workspaceId && blocker && <p role="status">{blocker === "ACTIVE_INTERNSHIP"
      ? "Resume your active internship from your history."
      : "Finalize your current profile and baseline assessment to generate a blueprint."}</p>}
    {auth && !workspaceId && eligibility && <BlueprintReview candidates={candidates} eligibility={eligibility}
      busy={busy} run={run} onConfirm={id => run(`/blueprints/${id}/confirm`, true)} />}
    {auth && workspaceId === workspace?.id && <Workspace key={workspaceId} workspace={workspace} task={task} artifacts={artifacts}
      submittedTasks={submittedTasks} busy={busy} run={run} refresh={refresh} />}
    {auth && history.length > 0 && <section className="card space-y-3 p-5">
      <h2 className="text-xl font-bold">Internship history</h2>
      <ul className="space-y-2">{history.map(item => <li key={item.id}>
        <Link className="underline" aria-current={workspaceId === item.id ? "page" : undefined}
          to={`/internships?workspace=${item.id}`}>{item.title}</Link> · {humanize(item.status)}
      </li>)}</ul>
    </section>}
  </main>;
}

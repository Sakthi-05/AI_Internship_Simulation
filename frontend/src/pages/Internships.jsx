import useWorkplaceNotifications from "../hooks/useWorkplaceNotifications";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link, Navigate, useSearchParams } from "react-router-dom";
import { apiClient } from "../api/client";
import InternshipSubmission from "../components/InternshipSubmission";
import SavedBaselineResults from "../components/BaselineResults";
import InternshipWorkplace, { TaskChangeDetails } from "../components/InternshipWorkplace";
import InternshipDefence from "../components/InternshipDefence";
import InternshipFinal from "../components/InternshipFinal";
import InternshipTiming from "../components/InternshipTiming";
import ProjectBriefing, { BriefingContent } from "../components/ProjectBriefing";
import InternshipWorkspaceShell from "../components/InternshipWorkspaceShell";
import InternshipWorkspacePerformance from "../components/InternshipWorkspacePerformance";
import { workspaceSection, workspaceUrl } from "../lib/internshipWorkspaceRoutes";
import { baselinePath, profilePath, studentPath } from "../lib/phaseOne";
import InternshipPreparation from "../components/InternshipPreparation";
import useVersionedWorkspace from "../hooks/useVersionedWorkspace";
import { useAuth } from "../context/AuthContext";
import "../components/student-experience.css";
import { displayStudentTitle } from "../lib/demoPresentation";

const base = "/api/internships-v2";
const operationTimeout = { timeout: 215_000 };
const humanize = value => value?.replaceAll("_", " ").toLowerCase();
const failureText = code => code === "provider_authentication_failed"
  ? "The AI provider rejected the configured credentials. Your progress is saved."
  : ["provider_unavailable", "provider_timeout", "provider_network_error", "provider_rate_limited", "provider_quota_exhausted"].includes(code)
    ? "Assignment preparation is temporarily unavailable."
    : null;

function AssignmentRecovery({ assigned, preparing, blocked, run, workspaceId }) {
  if (preparing || assigned?.status === "generating") return <div role="status" className="flex items-center gap-3">
    <span aria-hidden="true" className="size-4 motion-safe:animate-spin rounded-full border-2 border-current border-r-transparent" />
    Generating and independently verifying the task…
  </div>;
  if (assigned?.status !== "generation_failed") return null;
  const detail = failureText(assigned.failure_code);
  return <div className="space-y-3">
    <div role="alert">
      <h3 className="font-semibold">Unable to prepare your assignment</h3>
      {detail && <p>{detail}</p>}
      <p>{blocked ?? "Your internship and progress are saved. Retry assignment preparation to continue."}</p>
    </div>
    {!blocked && <button className="btn-primary" onClick={() => run("/task/retry")}>Retry task generation</button>}
    {blocked && workspaceId && <Link className="underline" to={workspaceUrl(workspaceId, "overview")}>Open internship overview</Link>}
  </div>;
}

function TaskPanel({ workspace, assigned, busy, run, canWork, recovery }) {
  const path = "/task";
  const task = assigned?.task;
  return <section className="card space-y-4 p-5 sm:p-7">
    <h2 className="text-xl font-bold">Current task</h2>
    {workspace.status === "sprint_review" && <p role="status">{workspace.sprints.every(sprint => sprint.status === "completed")
      ? "All sprint reviews are complete. The final internship report is pending."
      : "The next sprint stays locked until the sprint review is finalized."}</p>}
    {workspace.status === "paused" && <p role="status">This internship is paused.</p>}
    {recovery}
    {canWork && assigned?.status === "eligible" &&
      <button className="btn-primary" disabled={busy} onClick={() => run(path + "/prepare")}>Prepare task</button>}
    {task && <>
      <div><h3 className="text-2xl font-bold">{task.title}</h3>
        <p>Current task difficulty · {humanize(task.difficulty)} · {task.expected_hours.join("–")} planned hours · {task.submission_format === "zip" ? "ZIP archive" : "Document"}</p>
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
      {assigned.status === "available" && canWork && <button className="btn-primary" disabled={busy}
        onClick={() => run(`${path}/${assigned.task_id}/start`)}>Start task</button>}
      {assigned.adaptation && <p>{assigned.adaptation.reason}</p>}
      {workspace.status === "active" && assigned.status === "started" && <p role="status">Task in progress.</p>}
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

const slotLabels = { accepted: "fully approved", conditional_pass: "conditionally approved",
  awaiting_evaluation: "awaiting evaluation", revision_required: "revision required" };

function SprintCompletion({ workspace, sprint, timing, section, refresh, mutable }) {
  if (!sprint) return null;
  const accepted = sprint.accepted_tasks ?? sprint.slots.filter(slot => slot.status === "accepted").length;
  const complete = sprint.slots.length > 0 && accepted === sprint.slots.length;
  const blockers = sprint.outstanding_workplace_actions ?? [];
  const clock = timing?.sprints.find(item => item.number === sprint.number);
  const ready = sprint.review_ready ?? (workspace.status === "sprint_review" && sprint.status === "review");
  if (!complete && !ready && section !== "reviews") return null;
  const link = destination => workspaceUrl(workspace.id, destination);
  return <section className="card space-y-3 p-5">
    <h2 className="text-lg font-semibold">Sprint {sprint.number} completion</h2>
    <p>{accepted} of {sprint.slots.length} core tasks fully approved.</p>
    {!complete && !ready && <>
      <p>Finish all remaining core tasks and resolve any required workplace actions to open Technical Defence.</p>
      <Link className="underline" to={link("tasks")}>Open tasks</Link>
    </>}
    {blockers.length > 0 ? <>
      <p role="status">Complete the {blockers.length === 1 ? "required workplace action" : blockers.length + " required workplace actions"} before Technical Defence can open.</p>
      <ul className="space-y-2">{blockers.map(item => <li key={item.id} className="rounded border border-current/20 p-3">
        <strong>{item.status === "deferred" ? "Workplace action awaiting delivery" :
          item.mode === "acknowledgement" ? "Acknowledgement required" : "Workplace response required"}</strong>
        {item.description && <p>{item.description}</p>}
        {item.action && <p>{item.action}</p>}
      </li>)}</ul>
      <Link className="btn-primary inline-block" to={workspaceUrl(workspace.id, "workplace", "inbox")}>Open workplace inbox</Link>
      {workspace.status === "paused" && <p>Resume the internship from Overview to resolve the outstanding action.</p>}
    </> : sprint.workplace_recovery_required ? <>
      <p role="status">Workplace assessment opportunities must be completed before final Sprint Defence.</p>
      <Link className="btn-primary inline-block" to={workspaceUrl(workspace.id, "workplace", "inbox")}>Open workplace inbox</Link>
    </> : ready ? <>
      <p role="status">Technical Defence is ready. Complete the review to unlock {sprint.number === workspace.sprints.length ? "the final internship report" : "Sprint " + (sprint.number + 1)}.</p>
      {section !== "reviews" && <Link className="btn-primary inline-block" to={link("reviews")}>Open sprint review</Link>}
    </> : workspace.status === "paused" ? <>
      <p role="status">Resume the internship to continue sprint completion.</p>
      {section !== "overview" && <Link className="underline" to={link("overview")}>Open internship overview</Link>}
    </> : complete ? <>
      <p role="status">All required tasks are approved. Checking saved sprint progression.</p>
      <button className="btn-secondary" disabled={!mutable} onClick={() => refresh().catch(() => {})}>Refresh sprint progression</button>
    </> : null}
    {clock?.overdue && <div role="alert">
      <p>The sprint time budget is overdue. Request an extension before starting or evaluating Technical Defence.</p>
      {section !== "overview" && <Link className="underline" to={link("overview")}>Open timing and extension controls</Link>}
    </div>}
  </section>;
}

function Workspace({ workspace, task, artifacts, submittedTasks, timing, busy, statusCheck, lifecycleRevision,
  run, refresh, transition, section, history, profile, workplaceView, workplaceEvent, notificationCount }) {
  const [selectedTask, setSelectedTask] = useState(null);
  const [reviews, setReviews] = useState({});
  const saveAssessment = useCallback((number, assessment, labels) => {
    setReviews(current => ({ ...current, [number]: { assessment, labels } }));
  }, []);
  const [performance, setPerformance] = useState({ scores: [] });
  const submittedKey = JSON.stringify(submittedTasks.map(({ task_id, sequence }) => [task_id, sequence]));
  const isTerminalReview = workspace.sprints.every(sprint => sprint.status === "completed");
  useEffect(() => {
    if (section !== "performance") return undefined;
    const controller = new AbortController();
    const root = base + "/workspaces/" + workspace.id;
    const read = async path => (await apiClient.get(path, { signal: controller.signal })).data;
    const optional = promise => promise.catch(() => null);
    async function load() {
      const [baseline, final, inbox] = await Promise.all([
        workspace.baseline_attempt_id ? optional(read(`${baselinePath}/${workspace.baseline_attempt_id}/result`)) : null,
        isTerminalReview ? optional(read(root + "/final")) : null,
        optional(read(root + "/workplace/events")),
      ]);
      const latest = new Map();
      for (const [id, sequence] of JSON.parse(submittedKey)) if (!latest.has(sequence)) latest.set(sequence, id);
      const scores = final?.data ? [] : await Promise.all([...latest].map(async ([sequence, id]) => {
        const history = await optional(read(root + "/task/" + id + "/submissions"));
        return { name: "Task " + sequence, initial: history?.scores?.initial, accepted: history?.scores?.final_accepted };
      }));
      if (!controller.signal.aborted) setPerformance({ baseline, report: final?.data, events: inbox?.events, scores });
    }
    load();
    return () => controller.abort();
  }, [section, workspace.id, workspace.baseline_attempt_id, isTerminalReview, submittedKey, lifecycleRevision]);
  const workingTask = ["started", "awaiting_evaluation", "revision_required"].includes(task?.status) ? task.task_id : null;
  const evidenceTask = selectedTask ?? workingTask;
  const [defenceRunning, setDefenceRunning] = useState(false);
  const terminal = ["completed", "discontinued"].includes(workspace.status);
  const currentSprint = workspace.sprints.find(sprint => ["active", "review"].includes(sprint.status));
  const overdue = timing?.sprints.some(sprint => sprint.overdue);
  const currentSprintOverdue = timing?.sprints.some(sprint => sprint.number === currentSprint?.number && sprint.overdue);
  const mutable = !statusCheck && !busy;
  const canWork = workspace.status === "active" && mutable && !overdue;
  const preparing = busy && ["eligible", "generation_failed"].includes(task?.status);
  const retryBlock = statusCheck ? "Check your saved internship status before retrying."
    : workspace.status === "paused" ? "Resume the internship from Overview to retry assignment preparation."
      : workspace.status !== "active" ? "Assignment preparation is unavailable at this internship stage."
        : currentSprintOverdue ? "Resolve the overdue sprint from Overview before retrying assignment preparation." : null;
  const recovering = preparing || ["generating", "generation_failed"].includes(task?.status);
  const slots = workspace.sprints.flatMap(sprint => sprint.slots);
  const evidenceSlot = slots.find(slot => slot.id === submittedTasks.find(item => item.task_id === evidenceTask)?.slot_id);
  const evidencePath = base + `/workspaces/${workspace.id}/task/${evidenceTask}`;
  const finalAvailable = ["sprint_review", "completed"].includes(workspace.status)
    && workspace.sprints.length > 0 && workspace.sprints.every(sprint => sprint.status === "completed");
  const technologies = workspace.locked_stack.map(item => item.technology_label ?? humanize(item.technology_id));
  return <>
    <div className="iw-panel" hidden={section !== "overview"} data-layout="overview">
      <section className="card space-y-3 p-5">
        <h2 className="text-2xl font-bold">{displayStudentTitle(workspace.title)}</h2>
        <p>{humanize(workspace.status)} · {workspace.sprints.reduce((sum, sprint) => sum + sprint.planned_days, 0)} planned days</p>
        {workspace.initial_difficulty && <p>Initial baseline difficulty · {humanize(workspace.initial_difficulty)}</p>}
        <p>{slots.filter(slot => slot.status === "accepted").length} of {slots.length} core tasks fully approved
          · {slots.filter(slot => slot.status === "conditional_pass").length} conditionally approved</p>
        <p>Locked stack · {technologies.join(", ")}</p>
        {currentSprint && !terminal && <p>Current sprint · {currentSprint.name}</p>}
        <Link className="underline" to={workspaceUrl(workspace.id, "brief")}>View accepted project brief</Link>
      </section>
      <InternshipTiming workspace={workspace} timing={timing} statusCheck={statusCheck} transition={transition} busy={busy} defenceRunning={defenceRunning} />
      {section === "overview" && !terminal && <SprintCompletion workspace={workspace} sprint={currentSprint} timing={timing}
        section={section} refresh={refresh} mutable={mutable} />}
      {!terminal && <section className="card space-y-3 p-5">
        <h2 className="text-lg font-semibold">Current assignment</h2>
        {task?.task && <p>{task.task.title} · Current task difficulty · {humanize(task.task.difficulty)}</p>}
        {section === "overview" && recovering &&
          <AssignmentRecovery assigned={task} preparing={preparing} blocked={retryBlock} run={run} />}
        {!recovering && task?.status && <p role="status">{slotLabels[task.status] ?? humanize(task.status)}</p>}
        {task?.status === "available" && canWork && <button className="btn-primary"
          onClick={() => run(`/task/${task.task_id}/start`)}>Start task</button>}
        <Link className="underline" to={workspaceUrl(workspace.id, "tasks")}>Open tasks</Link>
      </section>}
      {finalAvailable && <Link className="underline" to={workspaceUrl(workspace.id, "reviews")}>Open final assessment and report</Link>}
    </div>
    {/* Keep working panels mounted so section navigation retains drafts, files and timed operations. */}
    <div className="iw-panel" hidden={section !== "tasks"}>
      <nav aria-label="Internship sprints" className="grid gap-3 md:grid-cols-2">
        {workspace.sprints.map(sprint => <details className="rounded border border-current/20 p-3" key={sprint.number}>
          <summary>{sprint.name} · {sprint.status === "review" ? "Ready for sprint review" : humanize(sprint.status)}</summary>
          <p className="mt-2">{sprint.milestone}</p>
          <ol className="mt-2 list-decimal pl-5">{sprint.slots.map(slot =>
            <li key={slot.id}>{slot.objective} · {slotLabels[slot.status] ?? humanize(slot.status)}
              {slot.pending_improvements?.length > 0 && <ul className="list-disc pl-5">{slot.pending_improvements.map(item =>
                <li key={item}>Pending improvement · {item}</li>)}</ul>}
            </li>)}</ol>
        </details>)}
      </nav>
      {section === "tasks" && !terminal && <SprintCompletion workspace={workspace} sprint={currentSprint} timing={timing}
        section={section} refresh={refresh} mutable={mutable} />}
      {!terminal && <TaskPanel workspace={workspace} assigned={task} busy={busy} run={run} canWork={canWork}
        recovery={section === "tasks" && <AssignmentRecovery assigned={task} preparing={preparing} blocked={retryBlock}
          run={run} workspaceId={["paused", "active"].includes(workspace.status) && !statusCheck ? workspace.id : null} />} />}
      {evidenceTask && <InternshipSubmission key={evidenceTask} path={evidencePath}
        canEdit={canWork} canEvaluate={mutable && workspace.status === "active" &&
          (evidenceTask === workingTask || evidenceSlot?.status === "conditional_pass")}
        lifecycleRevision={lifecycleRevision} onReconcile={refresh} onEvaluated={() => {
        setSelectedTask(evidenceTask);
        refresh().catch(() => {});
      }} />}
      {selectedTask && evidenceSlot?.status === "accepted" && section === "tasks" && <TaskChangeDetails workspace={workspace} taskId={evidenceTask}
        active={canWork} busy={busy} revision={lifecycleRevision} refresh={refresh} />}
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
    </div>
    <div className="iw-panel" hidden={section !== "workplace"}>
      <InternshipWorkplace workspace={workspace} task={task} refresh={refresh} mutable={mutable}
        lifecycleRevision={lifecycleRevision} currentSprint={currentSprint?.number} defenceRunning={defenceRunning} reviews={reviews} view={workplaceView} eventId={workplaceEvent} notificationCount={notificationCount} visible={section === "workplace"} />
    </div>
    <div className="iw-panel" hidden={section !== "reviews"}>
      <section className="card space-y-2 p-5">
        <h2 className="text-lg font-semibold">Sprint progression</h2>
        <ol>{workspace.sprints.map(sprint => <li key={sprint.number}>Sprint {sprint.number} · {sprint.name} · {humanize(sprint.status)}</li>)}</ol>
      </section>
      {section === "reviews" && !terminal && <SprintCompletion workspace={workspace} sprint={currentSprint} timing={timing}
        section={section} refresh={refresh} mutable={mutable} />}
      {workspace.sprints.filter(sprint => sprint.status === "review" || sprint.status === "completed").map(sprint =>
        <InternshipDefence key={sprint.number} workspace={workspace} sprint={sprint} refresh={refresh} mutable={mutable}
          overdue={overdue} lifecycleRevision={lifecycleRevision} onAssessment={saveAssessment}
          onRunning={sprint.status === "review" ? setDefenceRunning : undefined} />)}
      {finalAvailable && <InternshipFinal workspace={workspace} refresh={refresh} canGenerate={mutable && workspace.status === "sprint_review"} />}
    </div>
    {section === "performance" && <div className="iw-panel">
      <InternshipWorkspacePerformance workspace={workspace} task={task} reviews={reviews} {...performance}
        baseline={performance.baseline ? { ...performance.baseline, labels: Object.fromEntries((profile?.skills ?? []).map(item => [item.id, item.name])) } : null} waiting={workspace.sprints.some(sprint => sprint.status === "completed")} />
    </div>}
    {section === "brief" && <article className="project-briefing">
      <header className="onboarding-intro"><h2>{displayStudentTitle(workspace.title)}</h2><p>Accepted project · {profile?.revision.role_label}</p></header>
      {workspace.blueprint
        ? <BriefingContent blueprint={workspace.blueprint} technologies={technologies} sprints={workspace.sprints.map(sprint => ({
          ...sprint, slots: sprint.slots.map(slot => ({
            artifact_categories: workspace.blueprint.slots.find(plan => plan.slot_id === slot.framework_slot_id)?.artifact_categories ?? [],
          })),
        }))} />
        : <p>The accepted project brief is unavailable.</p>}
    </article>}
    {section === "baseline" && <section className="card space-y-3 p-5">
      {workspace.baseline_attempt_id ? <SavedBaselineResults key={workspace.baseline_attempt_id}
        id={workspace.baseline_attempt_id} readOnly finalized={{ revision: { id: workspace.profile_revision_id },
          skills: profile?.revision.id === workspace.profile_revision_id ? profile.skills : [] }} />
        : <p>There is no saved baseline result linked to this internship.</p>}
    </section>}
    {section === "history" && <InternshipHistory history={history} workspaceId={workspace.id} />}
    {section === "profile" && <WorkspaceProfile technicalProfile={profile} terminal={terminal} />}
  </>;
}

function WorkspaceProfile({ technicalProfile, terminal }) {
  const { auth } = useAuth();
  const [personal, setPersonal] = useState(null);
  const [unavailable, setUnavailable] = useState(false);
  useEffect(() => {
    const controller = new AbortController();
    apiClient.get(studentPath, { signal: controller.signal }).then(({ data }) => {
      if (!controller.signal.aborted) setPersonal(data);
    }).catch(() => { if (!controller.signal.aborted) setUnavailable(true); });
    return () => controller.abort();
  }, []);
  return <section className="card iw-profile space-y-3 p-5">
    <h2 className="text-lg font-semibold">{displayStudentTitle(personal?.full_name || auth.fullName) || "Student profile"}</h2>
    {auth.email && <p>{auth.email}</p>}
    {!personal && !unavailable && <p role="status">Loading saved profile…</p>}
    {unavailable && <p role="alert">Your saved profile is currently unavailable.</p>}
    <dl className="space-y-2">
      {personal?.college && <div><dt>College</dt><dd>{personal.college}</dd></div>}
      {personal?.degree && <div><dt>Degree</dt><dd>{personal.degree}</dd></div>}
      {technicalProfile && <div><dt>Internship role</dt><dd>{technicalProfile.revision.role_label}</dd></div>}
    </dl>
    {terminal
      ? <Link to="/" className="underline">Student onboarding</Link>
      : <p>Technical profile editing is restricted while an internship is in progress.</p>}
  </section>;
}

export default function Internships() {
  const { auth } = useAuth();
  const [params] = useSearchParams();
  const workspaceId = params.get("workspace");
  if (!auth) return <Navigate to="/" replace />;
  return workspaceId ? <OpenedWorkspace key={`${auth.studentId}:${workspaceId}`} workspaceId={workspaceId} />
    : <StudentInternships key={auth.studentId} />;
}

function InternshipHistory({ history, workspaceId }) {
  if (!history.length) return null;
  return <section className="card space-y-3 p-5">
    <h2 className="text-xl font-bold">Internship history</h2>
    <ul className="space-y-2">{history.map(item => <li key={item.id}>
      <Link className="underline" aria-current={workspaceId === item.id ? "page" : undefined}
        to={workspaceUrl(item.id, "overview")}>{displayStudentTitle(item.title)}</Link> · {humanize(item.status)}
    </li>)}</ul>
  </section>;
}

function OpenedWorkspace({ workspaceId }) {
  const [params, setParams] = useSearchParams();
  const rawSection = params.get("section");
  const section = workspaceSection(rawSection);
  const [history, setHistory] = useState([]);
  const [profile, setProfile] = useState(null);
  const { data, error, notice, busy, statusCheck, pollError, lifecycleRevision, refresh, transition, runTask } = useVersionedWorkspace(workspaceId);
  useEffect(() => {
    const controller = new AbortController();
    apiClient.get(base + "/history", { signal: controller.signal }).then(({ data }) => {
      if (!controller.signal.aborted) setHistory(data);
    }).catch(() => {});
    return () => controller.abort();
  }, []);
  const notifications = useWorkplaceNotifications(data?.workspace.id, data?.workspace.status, data?.task?.status, lifecycleRevision);
  const refreshNotifications = notifications.refresh;
  const refreshWorkspace = useCallback(async (...args) => {
    try { return await refresh(...args); }
    finally { refreshNotifications(); }
  }, [refresh, refreshNotifications]);
  const revisionId = data?.workspace.profile_revision_id;
  useEffect(() => {
    if (!revisionId) return undefined;
    const controller = new AbortController();
    apiClient.get(profilePath + "/history", { signal: controller.signal }).then(({ data }) => {
      if (!controller.signal.aborted) setProfile(data.find(item => item.revision.id === revisionId) ?? null);
    }).catch(() => {});
    return () => controller.abort();
  }, [revisionId]);
  useEffect(() => {
    if (rawSection && rawSection !== section) {
      setParams(current => {
        const next = new URLSearchParams(current);
        next.set("section", section);
        return next;
      }, { replace: true });
    }
  }, [rawSection, section, setParams]);
  const records = data ? history.map(item => item.id === workspaceId ? { ...item, status: data.workspace.status } : item) : history;
  if (!data) return <main className="min-w-0 space-y-5 p-6 lg:p-8">
    <h1 className="text-3xl font-bold">Internship workspace</h1>
    {error ? <><p role="alert">{error}</p><button className="btn-secondary" onClick={() => refresh().catch(() => {})}>Reload internship</button>
      <Link className="underline" to="/internships">My Internships</Link></> : <p role="status">Loading internships…</p>}
  </main>;
  return <InternshipWorkspaceShell workspace={data.workspace} role={profile?.revision.role_label} section={section} notifications={notifications}>
    {error && <p role="alert">{error}</p>}
    {notice && <p role="status">{notice}</p>}
    {pollError && !statusCheck && <div role="status" className="iw-state">
      <p>Could not refresh internship timing. Showing the last saved status; retrying automatically.</p>
    </div>}
    {section !== "overview" && statusCheck === "unresolved" && <div role="alert" className="iw-state">
      <p>The saved internship status could not be verified.</p>
      <button className="btn-secondary" onClick={() => transition()}>Retry status check</button>
    </div>}
    {section !== "overview" && statusCheck === "checking" && <p role="status">Checking saved internship status…</p>}
    <Workspace {...data} busy={busy} statusCheck={statusCheck} lifecycleRevision={lifecycleRevision}
      run={runTask} refresh={refreshWorkspace} transition={transition} section={section} history={records} profile={profile} workplaceView={params.get("view")}
      workplaceEvent={params.get("event")} notificationCount={notifications.items.length} />
  </InternshipWorkspaceShell>;
}

function StudentInternships() {
  const { auth } = useAuth();
  const [, setParams] = useSearchParams();
  const [history, setHistory] = useState([]);
  const [eligibility, setEligibility] = useState(null);
  const [candidates, setCandidates] = useState([]);
  const [blocker, setBlocker] = useState(null);
  const [error, setError] = useState(null);
  const [pendingConfirmation, setPendingConfirmation] = useState(null);
  const [loaded, setLoaded] = useState(false);
  const [generationBusy, setGenerationBusy] = useState(false);
  const [generationUncertain, setGenerationUncertain] = useState(false);
  const [setupUnavailable, setSetupUnavailable] = useState(false);
  const preparationOperation = useRef(false);
  const briefingOperation = useRef(false);
  const [briefingPhase, setBriefingPhase] = useState(null);

  const refresh = useCallback(async () => {
    if (!auth) return;
    const response = await apiClient.get(base + "/history");
    setHistory(response.data);
    try {
      const current = await apiClient.get(base + "/eligibility");
      const { data: available } = await apiClient.get(base + "/blueprints");
      setEligibility(current.data);
      setBlocker(null);
      setCandidates(available);
      setSetupUnavailable(false);
      return { available };
    } catch (failure) {
      if (failure.status !== 409) throw failure;
      setEligibility(null);
      setCandidates([]);
      setBlocker(failure.code);
      if (failure.code === "ACTIVE_INTERNSHIP") {
        const { data: current } = await apiClient.get(base + "/current");
        if (current?.id) {
          setParams({ workspace: current.id }, { replace: true });
          return { workspace: current };
        }
      }
      setSetupUnavailable(false);
      return { blocker: failure.code };
    }
  }, [auth, setParams]);

  useEffect(() => {
    refresh().catch(() => setSetupUnavailable(true)).finally(() => setLoaded(true));
  }, [refresh]);

  const watching = candidates.some(item => item.status === "generating");
  useEffect(() => {
    if (!watching || generationBusy || briefingPhase || setupUnavailable) return undefined;
    const interval = setInterval(() => refresh().catch(() => setSetupUnavailable(true)), 2500);
    return () => clearInterval(interval);
  }, [watching, generationBusy, briefingPhase, setupUnavailable, refresh]);

  async function checkPreparation() {
    if (preparationOperation.current) return;
    preparationOperation.current = true;
    setSetupUnavailable(false);
    setGenerationUncertain(false);
    setLoaded(false);
    try {
      await refresh();
    } catch {
      setSetupUnavailable(true);
    } finally {
      setLoaded(true);
      preparationOperation.current = false;
    }
  }

  async function generateProject(candidateId) {
    if (preparationOperation.current || !eligibility) return;
    preparationOperation.current = true;
    setGenerationBusy(true);
    setGenerationUncertain(false);
    try {
      const path = candidateId ? `/blueprints/${candidateId}/retry` : "/blueprints/prepare";
      let failure;
      try {
        await apiClient.post(base + path, {}, operationTimeout);
      } catch (requestFailure) {
        // A lost response may still have reserved or published the candidate.
        failure = requestFailure;
      }
      try {
        const current = await refresh();
        if (!current?.workspace && !current?.blocker && !current?.available?.length && failure?.code !== "STALE_BLUEPRINT") {
          setGenerationUncertain(true);
        }
      } catch {
        setGenerationUncertain(true);
      }
    } finally {
      setGenerationBusy(false);
      preparationOperation.current = false;
    }
  }

  async function updateBriefing(path) {
    if (briefingOperation.current) return;
    briefingOperation.current = true;
    setBriefingPhase(path ? "alternative" : "projectStatus");
    setError(null);
    try {
      let interrupted = false;
      if (path) {
        try {
          await apiClient.post(base + path, {}, operationTimeout);
        } catch {
          // Read the current round before making the alternative action available again.
          interrupted = true;
        }
      }
      const current = await refresh();
      if (interrupted && current?.available?.length && !current.available.some(item => item.original_id)) {
        setError("An alternative project was not found. Your original project is still available.");
      }
    } catch {
      setSetupUnavailable(true);
    } finally {
      briefingOperation.current = false;
      setBriefingPhase(null);
    }
  }

  async function reconcileConfirmation(candidateId) {
    const { data: existing } = await apiClient.get(base + "/current");
    if (existing?.id) {
      setParams({ workspace: existing.id });
      setPendingConfirmation(null);
      return;
    }
    // History also covers confirmation followed by a workspace leaving its active state.
    const { data: records } = await apiClient.get(base + "/history");
    const accepted = records.find(item => item.blueprint_id === candidateId);
    if (accepted) {
      setParams({ workspace: accepted.id });
      setPendingConfirmation(null);
      return;
    }
    const state = await refresh();
    if (state?.workspace) {
      setPendingConfirmation(null);
      return;
    }
    if (state?.blocker === "ACTIVE_INTERNSHIP") {
      const { data: current } = await apiClient.get(base + "/current");
      if (!current?.id) throw new Error("Workspace status remains unresolved.");
      setParams({ workspace: current.id });
      setPendingConfirmation(null);
      return;
    }
    setPendingConfirmation(null);
    setError(state?.available?.some(item => item.id === candidateId && item.status === "verified")
      ? "No internship was found. Review the verified project and try again."
      : "The selected project is no longer available to confirm. Check your current blueprint setup.");
  }

  async function checkConfirmation(candidateId) {
    setBriefingPhase("reconciliation");
    setError(null);
    try {
      await reconcileConfirmation(candidateId);
    } catch {
      setPendingConfirmation(candidateId);
    }
  }

  async function confirm(candidateId) {
    if (briefingOperation.current) return;
    briefingOperation.current = true;
    setBriefingPhase(candidateId ? "confirmation" : "reconciliation");
    setError(null);
    try {
      if (candidateId) {
        try {
          const { data } = await apiClient.post(base + `/blueprints/${candidateId}/confirm`, {}, operationTimeout);
          if (data?.id && data.blueprint_id === candidateId) {
            setParams({ workspace: data.id });
            return;
          }
        } catch {
          // The server may have committed the internship before the response was lost.
        }
      }
      await checkConfirmation(candidateId ?? pendingConfirmation);
    } finally {
      briefingOperation.current = false;
      setBriefingPhase(null);
    }
  }

  const verified = candidates.some(item => item.status === "verified" && item.blueprint);
  if ((eligibility && verified) || pendingConfirmation) {
    return <ProjectBriefing key={eligibility?.skill_snapshot_id} candidates={candidates} eligibility={eligibility}
      phase={briefingPhase} unavailable={setupUnavailable} confirmationUnresolved={Boolean(pendingConfirmation)}
      notice={error} onAlternative={updateBriefing} onConfirm={confirm}
      onCheckConfirmation={() => confirm()} onCheckProjects={() => updateBriefing()}>
      <InternshipHistory history={history} />
    </ProjectBriefing>;
  }
  return <InternshipPreparation eligibility={eligibility} candidate={candidates.find(item => !item.original_id)}
      busy={generationBusy} loading={!loaded} blocked={blocker} unavailable={setupUnavailable}
      uncertain={generationUncertain} onCheck={checkPreparation} onGenerate={() => generateProject()} onRetry={generateProject}>
      {error && <p role="alert">{error}</p>}
      {loaded && !generationBusy && <InternshipHistory history={history} />}
    </InternshipPreparation>;
}

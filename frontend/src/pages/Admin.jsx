import { Columns, Donut, MetricGrid, formatCount } from "../components/AdminCharts";
import "./mission-control.css";
import { useCallback, useEffect, useState } from "react";
import { Link, NavLink, Navigate, useNavigate, useParams } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import InternshipAdmin from "../components/InternshipAdmin";
import AdminOperations from "../components/AdminOperations";
import { apiClient } from "../api/client";
import CompanyTemplates from "../components/CompanyTemplates";

const date = (value) => value ? new Date(value).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "—";
const percent = (value) => value == null ? "—" : `${Number(value).toFixed(2)}%`;

const demoName = value => value?.replace(/^\[Synthetic demo\]\s*/i, "");
const DemoBadge = ({ value }) => /^\[Synthetic demo\]/i.test(value || "") ? <span className="chip ml-2">Demo</span> : null;

function Metric({ label, value, hint }) {
  return <article className="mc-surface mc-kpi"><h2>{label}</h2><strong>{value ?? "—"}</strong>{hint && <p>{hint}</p>}</article>;
}

const single = (key, name) => [{ key, name }];
const chartRows = (rows, nameKey) => rows?.map(row => ({ ...row, name: label(row[nameKey]) }));
function CompetencyBars({ baseline, current }) {
  const keys = [...new Set([...Object.keys(baseline || {}), ...Object.keys(current || {})])];
  return <Columns title="Recorded skill scores" horizontal score unit="Score"
    data={keys.map(key => ({ name: label(key), baseline: baseline?.[key], current: current?.[key] }))}
    series={[{ key: "baseline", name: "Baseline" }, { key: "current", name: "Current" }]} />;
}

const workplaceCompetencies = new Set(["communication", "collaboration", "professional_judgment", "adaptability", "time_management"]);
function SavedCompetencies({ rows = [], labels = {}, title = "Latest cumulative competency assessment" }) {
  return <details><summary>{title} · {rows.filter(item => item.score != null).length} scored</summary>
    {rows.length ? <ul>{rows.map(item => <li key={item.id}>
      {labels[item.id] ?? label(item.id)} · {item.score == null ? "Unassessed" : percent(item.score)}
    </li>)}</ul> : <p>No canonical competency assessment recorded.</p>}
  </details>;
}

function ModernJourney({ record, baseline }) {
  return <section className="card space-y-4 p-5">
    <h2 className="text-lg font-semibold">{demoName(record.project)}<DemoBadge value={record.project} /></h2>
    <p>{record.role} · {label(record.status)}{record.current_sprint && ` · Sprint ${record.current_sprint}`}</p>
    <p>{record.stack.map(item => item.technology_label || item.technology_id).join(", ")}</p>
    <MetricGrid items={[
      ["Baseline", percent(baseline.score)], ["Approved core tasks", `${record.approved_tasks}/${record.task_total}`],
      ["Published evaluations", record.evaluation_count], ["Adaptive decisions", record.adaptations.length],
      ["Initial difficulty", label(record.initial_difficulty?.toLowerCase())],
      ["Current difficulty", label(record.current_difficulty?.toLowerCase())],
    ]} />
    <ol className="mc-sprint-list" aria-label="Sprint progression">{record.sprints.map(sprint =>
      <li key={sprint.number}>Sprint {sprint.number} · {label(sprint.status)}</li>)}</ol>
    <p>Manager Satisfaction · {record.satisfaction ?? "Unassessed"} · Final report {record.report_available ? "available" : label(record.report_status ?? "unavailable")}</p>
    <SavedCompetencies rows={record.competencies} labels={record.competency_labels} />
    <details><summary>Adaptation history</summary>
      {record.adaptations.length ? <ul className="space-y-2">{[...record.adaptations].reverse().map((item, index) => <li key={index}>
        <strong>{item.type} {item.sequence} · {label((item.proposed_difficulty ?? item.difficulty)?.toLowerCase())}</strong>
        <p>{item.reason ?? item.rationale}</p><small>{date(item.at)}</small>
      </li>)}</ul> : <p>No adaptive decision recorded.</p>}
    </details>
  </section>;
}

function OverviewCharts({ analytics, internships }) {
  const workspaces = internships?.items ?? [];
  const roles = new Map();
  const sprintStates = ["locked", "active", "review", "completed"];
  const sprints = [1, 2, 3, 4].map(number => {
    const records = workspaces.flatMap(row => row.sprints ?? []).filter(sprint => sprint.number === number);
    return { name: "Sprint " + number, ...Object.fromEntries(sprintStates.map(state =>
      [state, records.length ? records.filter(sprint => sprint.status === state).length : null])) };
  });
  for (const row of workspaces) if (row.role) roles.set(row.role, (roles.get(row.role) ?? 0) + 1);
  const sample = workspaces.length ? `Latest ${workspaces.length} returned versioned workspaces` : "Versioned workspace sample";
  const lifecycle = { active: "#2454A6", sprint_review: "#7247A3", completed: "#146B58", paused: "#B16A14", discontinued: "#63738C" };
  return <>
    <section className="mc-section">
      <header><h2>Internship lifecycle</h2><p>Current status across versioned workspaces.</p></header>
      <div className="mc-chart-grid">
        <Donut title="Internship lifecycle" subtitle="All versioned workspaces" unit="Workspaces"
          data={Object.entries(internships?.counts ?? {}).map(([state, value]) => ({ name: label(state), value, color: lifecycle[state] }))} />
      </div>
    </section>
    <section className="mc-section">
      <header><h2>Career tracks and sprint progression</h2><p>{sample}</p></header>
      <div className="mc-chart-grid">
        <Columns title="Career tracks" data={[...roles].map(([name, count]) => ({ name, count }))} series={single("count", "Workspaces")} unit="Workspaces" />
        <Columns title="Sprint progression" data={sprints} stacked
          series={sprintStates.map(key => ({ key, name: label(key), color: lifecycle[key] ?? (key === "review" ? "#7247A3" : "#63738C") }))} unit="Sprints" />
      </div>
      <Columns title="Current task difficulty" subtitle="Latest assigned task per student with a versioned internship" data={chartRows(analytics?.versioned_difficulties, "difficulty")}
        series={single("count", "Students")} unit="Students" />
    </section>
    <section className="mc-section">
      <header><h2>Competency performance</h2><p>Scores from available student competency evidence.</p></header>
      <Columns title="Average competency scores" subtitle="Latest canonical cumulative review per student" horizontal score
        data={chartRows(analytics?.versioned_competencies, "competency")} series={single("score", "Score")} unit="Score" />
    </section>
    <section className="mc-section">
      <header><h2>Versioned baseline and practical performance</h2></header>
      <div className="mc-chart-grid">
        <Columns title="Weighted baseline scores" data={chartRows(analytics?.versioned_baseline_performance, "range")} series={single("count", "Attempts")} unit="Attempts" />
        <Columns title="Practical evaluation scores" data={chartRows(analytics?.versioned_practical_performance, "range")} series={single("count", "Evaluations")} unit="Evaluations" />
      </div>
    </section>
  </>;

}

function AssessmentBank({ defaultOpen = true }) {
  const [open, setOpen] = useState(defaultOpen); const [questions, setQuestions] = useState([]);
  const [prompt, setPrompt] = useState(""); const [competency, setCompetency] = useState("technical_knowledge"); const [error, setError] = useState("");
  const load = async () => { try { const response = await apiClient.get("/api/admin/questions"); setQuestions(response.data.questions || []); } catch (err) { setError(err.message); } };
  useEffect(() => { if (open) load(); }, [open]);
  const add = async (event) => { event.preventDefault(); setError(""); try { await apiClient.post("/api/admin/questions", { prompt, competency, question_type: "short_answer", rubric_keywords: ["because", "risk", "test"] }); setPrompt(""); await load(); } catch (err) { setError(err.message); } };
  const retire = async (id) => { setError(""); try { await apiClient.delete(`/api/admin/questions/${id}`); await load(); } catch (err) { setError(err.message); } };
  return <section className="card overflow-hidden"><button className="flex w-full items-center justify-between p-5 text-left" onClick={() => setOpen((value) => !value)}><span><span className="eyebrow block">Existing admin tools</span><span className="mt-1 block font-display text-lg font-semibold">Baseline question bank</span></span><span className="chip">{open ? "Hide" : "Manage"}</span></button>{open && <div className="space-y-4 border-t border-white/[0.06] p-5">{error && <p className="text-sm text-status-blocked">{error}</p>}<form onSubmit={add} className="flex flex-wrap gap-2"><input className="input min-w-0 flex-1" value={prompt} onChange={(e) => setPrompt(e.target.value)} placeholder="New short-answer prompt" required minLength={8}/><input className="input w-52" value={competency} onChange={(e) => setCompetency(e.target.value)}/><button className="btn-primary" type="submit">Add question</button></form><ul className="space-y-2 text-sm">{questions.filter((question) => question.active).map((question) => <li key={question.id} className="flex items-start justify-between gap-3 rounded-xl border border-white/[0.05] p-3"><span><span className="chip mr-2">{question.competency}</span>{question.prompt}</span><button className="btn-ghost" onClick={() => { if (window.confirm("Retire this baseline question?")) retire(question.id); }}>Retire</button></li>)}</ul></div>}</section>;
}

function StudentDetail({ studentId, tab }) {
  const [workspace, setWorkspace] = useState("");
  const [workspaces, setWorkspaces] = useState(null);
  const [workspaceError, setWorkspaceError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    apiClient.get("/api/admin/internships-v2", { params: { student_id: studentId }, signal: controller.signal })
      .then(({ data }) => {
        if (!controller.signal.aborted) { setWorkspaces(data.items); setWorkspace(data.items[0]?.id ?? ""); }
      }).catch(err => { if (!controller.signal.aborted) setWorkspaceError(err.message); });
    return () => controller.abort();
  }, [studentId]);
  const [data, setData] = useState(null); const [events, setEvents] = useState([]); const [error, setError] = useState("");
  useEffect(() => {
    let alive = true;
    Promise.all([apiClient.get(`/api/admin/students/${encodeURIComponent(studentId)}`), apiClient.get(`/api/admin/students/${encodeURIComponent(studentId)}/activity`)]).then(([detail, activity]) => {
      if (alive) { setData(detail.data); setEvents(activity.data.events || []); }
    }).catch((err) => alive && setError(err.message));
    return () => { alive = false; };
  }, [studentId]);
  if (error) return <p role="alert">Could not load student details: {error}</p>;
  if (!data) return <p role="status">Loading student details…</p>;
  const { profile, baseline, competencies, internship, simulations, simulation_summary: summary, feedback, readiness, versioned } = data;
  return <div className="mc-page">
    <div className="mc-profile-header flex flex-wrap items-start justify-between gap-4"><div><Link className="btn-ghost mb-3" to="/admin/students">← All students</Link><p className="eyebrow">Student monitoring</p><h1 className="font-display text-2xl font-bold">{demoName(profile.name)}<DemoBadge value={profile.name} /></h1><p className="mt-1 text-sm text-text-muted">{profile.email} · Registered {date(profile.registered_at)}</p><p className="mt-1 text-xs text-text-faint">{profile.role ? `Profile role: ${profile.role}` : "Profile role not recorded"}{profile.target_role ? ` · Target: ${profile.target_role}` : ""}{profile.domain ? ` · ${profile.domain}` : ""}</p></div><div className="flex gap-2"><span className="chip">Readiness {percent(readiness?.score)}</span><span className="chip">{readiness?.level?.replaceAll("_", " ") || "No readiness data"}</span></div></div>

    <nav aria-label="Student detail" className="mc-section-tabs">{Object.entries(detailNames).map(([id, label]) =>
      <NavLink end key={id} className="mc-tab"
        to={`/admin/students/${encodeURIComponent(studentId)}${id === "overview" ? "" : "/" + id}`}>{label}</NavLink>)}</nav>
    {tab === "overview" && versioned && <ModernJourney record={versioned} baseline={baseline} />}
    {tab === "overview" && !versioned &&
    <section className="card overflow-hidden p-5"><p className="eyebrow">Adaptive learning journey</p><div className="mt-4 grid gap-2 md:grid-cols-7">{["Baseline", "Competencies", "Simulation", "AI Evaluation", "Adaptive Decision", "Difficulty", "Readiness"].map((step, i) => <div key={step} className="flex items-center gap-2"><div className="min-h-20 flex-1 rounded-xl border border-brand-400/20 bg-brand-500/[0.07] p-3"><p className="font-mono text-[10px] text-brand-300">0{i + 1}</p><p className="mt-2 text-xs font-semibold">{step}</p><p className="mt-1 text-[10px] leading-relaxed text-text-faint">{[percent(baseline.score), `${Object.keys(competencies.current || {}).length} tracked`, `${summary.count} attempt(s)`, `${summary.evaluations.length} scored`, `${summary.adaptive_transitions.length} decisions`, summary.adaptive_transitions.at(-1)?.to || baseline.recommended_level || "—", percent(readiness?.score)][i]}</p></div>{i < 6 && <span className="hidden text-brand-300 md:block">→</span>}</div>)}</div></section>

    }
    {tab === "baseline" && <div className="mc-chart-grid"><section className="card p-5"><p className="eyebrow">Baseline assessment</p><h2 className="mt-1 font-display text-lg font-semibold">{["completed", "finalized"].includes(baseline.status) ? percent(baseline.score) : baseline.status.replaceAll("_", " ")}</h2><p className="text-xs text-text-faint">{baseline.answered_count}/{baseline.question_count} answers · {date(baseline.completed_at)}</p><div className="mt-4 grid grid-cols-2 gap-4 text-sm"><div><p className="text-xs text-text-faint">Strengths</p><p className="mt-1">{baseline.strengths?.join(", ") || "—"}</p></div><div><p className="text-xs text-text-faint">Growth areas</p><p className="mt-1">{baseline.weaknesses?.join(", ") || "—"}</p></div></div><p className="mt-4 text-xs text-text-muted">Recommended level: <span className="capitalize">{baseline.recommended_level || "—"}</span></p></section>
      <CompetencyBars baseline={data.baseline_skill_scores ?? competencies.baseline} current={baseline.status === "finalized" ? null : competencies.current} /></div>}

    {tab === "internship" && <>
    {versioned && <ModernJourney record={versioned} baseline={baseline} />}
    <InternshipAdmin studentId={studentId} />
    {(!versioned || simulations.length > 0) && <details className="card p-5" open={!versioned || undefined}><summary>Legacy internship and simulations</summary><div className="flex flex-wrap items-center justify-between gap-2"><div><p className="eyebrow">Internship and simulation</p><h2 className="mt-1 font-display text-lg font-semibold">{internship?.project || "No internship assignment recorded"}</h2></div><span className="chip">{internship?.status?.replaceAll("_", " ") || "Not started"}</span></div>{internship && <div className="mt-3 grid gap-3 text-sm sm:grid-cols-2 lg:grid-cols-4"><div><p className="text-xs text-text-faint">Company / role</p>{internship.company || "—"} · {internship.role || "—"}</div><div><p className="text-xs text-text-faint">Stack</p>{internship.technology_stack?.join(", ") || "—"}</div><div><p className="text-xs text-text-faint">Difficulty / sprint</p><span className="capitalize">{internship.difficulty || "—"}</span> · {internship.current_sprint ?? "—"}</div><div><p className="text-xs text-text-faint">Current task / dates</p>{internship.current_task || "—"}<div className="text-xs text-text-faint">{date(internship.start_date)} – {date(internship.end_date)}</div></div></div>}
      <div className="mt-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-5"><Metric label="Simulations" value={summary.count} hint={`${summary.completed} completed`} /><Metric label="Latest technical score" value={percent(summary.technical_score)} hint="Technical work evidence" accent="cyan" /><Metric label="Latest behavioral score" value={percent(summary.behavioral_score)} hint="Workplace decision evidence" accent="amber" /><Metric label="Average evaluation" value={percent(summary.average_score)} hint={`${summary.evaluation_count} evaluations · ${summary.performance_trend || "trend unavailable"}`} accent="cyan" /><Metric label="Recent avg response time" value={summary.average_response_time == null ? "—" : `${summary.average_response_time}s`} hint="Based on recent stored responses" accent="amber" /></div>
      {internship && <div className="mt-4 grid gap-3 rounded-xl border border-white/[0.06] p-4 text-sm sm:grid-cols-2 xl:grid-cols-4"><p>Latest task status <strong className="ml-1 capitalize">{internship.task_status || "—"}</strong></p><p>Submission status <strong className="ml-1 capitalize">{internship.submission_status || "—"}</strong></p><p>Evaluation status <strong className="ml-1 capitalize">{internship.evaluation_status || "—"}</strong></p><p>Latest technical score <strong className="ml-1">{percent(internship.latest_technical_score)}</strong></p></div>}
      {simulations.length > 0 && <div className="mt-4 space-y-2">{simulations.map((sim) => <div key={sim.id} className="flex flex-wrap justify-between gap-2 rounded-xl border border-white/[0.06] p-3 text-sm"><span>{sim.title} <span className="text-text-faint">· {sim.company} · {sim.project}</span></span><span className="capitalize text-text-muted">{sim.status} · {sim.difficulty} · {percent(sim.progress)}</span></div>)}</div>}
    </details>}

    </>}
    {(tab === "overview" || tab === "reports") && (!versioned || feedback.latest || summary.adaptive_transitions.length > 0) && <details className="card p-3" open={!versioned || undefined}><summary>Legacy feedback, adaptation and readiness</summary><div className="grid gap-5 lg:grid-cols-2"><section className="card p-5"><p className="eyebrow">Technical and behavioral adaptation</p><h2 className="mt-1 font-display text-lg font-semibold">Evidence → system decision</h2>{summary.adaptive_transitions.length ? <div className="mt-4 space-y-2">{[...summary.adaptive_transitions].reverse().map((item, i) => <div key={`${item.at}-${i}`} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-white/[0.06] p-3 text-sm"><div><span className="capitalize">{item.from || "—"} → {item.to || "—"}</span><p className="mt-1 text-xs text-text-faint">{item.reason || "Adaptive rule"}{item.response_time != null ? ` · ${Math.round(item.response_time)}s response` : ""}</p></div><div className="text-right"><span className="chip capitalize">{item.evidence_kind || item.branch || "decision recorded"}</span><p className="mt-1 font-mono text-xs">{percent(item.score)} · {date(item.at)}</p></div></div>)}</div> : <p className="mt-4 text-sm text-text-faint">No adaptive transitions are recorded yet.</p>}</section>
      <section className="card p-5"><p className="eyebrow">Latest feedback and readiness</p>{feedback.latest ? <><h2 className="mt-1 font-display text-lg font-semibold">Feedback · {percent(feedback.latest.score)}</h2><p className="mt-2 text-sm text-text-muted">{feedback.latest.summary}</p><div className="mt-3 grid grid-cols-2 gap-3 text-xs"><div><span className="text-text-faint">Strengths</span><p className="mt-1">{feedback.latest.strengths?.join(", ") || "—"}</p></div><div><span className="text-text-faint">Growth areas</span><p className="mt-1">{feedback.latest.weaknesses?.join(", ") || "—"}</p></div></div><ul className="mt-3 list-inside list-disc text-xs text-text-muted">{feedback.latest.recommendations?.map((r) => <li key={r}>{r}</li>)}</ul><p className="mt-3 text-[10px] text-text-faint">Generated {date(feedback.latest.generated_at)}</p></> : <p className="mt-4 text-sm text-text-faint">No feedback report recorded.</p>}<div className="mt-5 border-t border-white/[0.06] pt-4 text-sm"><p>Readiness <strong className="ml-2 font-mono text-brand-600">{percent(readiness?.score)}</strong> <span className="ml-2 text-xs text-text-muted">{readiness?.level?.replaceAll("_", " ") || "No snapshot"} · {readiness?.trend || ""}</span></p><p className="mt-1 text-xs text-text-faint">Last calculated: {date(readiness?.calculated_at)}</p></div></section></div></details>}

    {tab === "workplace" && !versioned && <section className="card p-5"><p className="eyebrow">Recent scenarios and responses</p><div className="mt-4 space-y-3">{summary.responses.length ? [...summary.responses].reverse().map((item, i) => <article key={`${item.at}-${i}`} className="rounded-xl border border-white/[0.06] p-3"><div className="flex flex-wrap items-center justify-between gap-2"><h3 className="text-sm font-semibold">{item.scenario}</h3><span className="chip">{percent(item.score)} · {item.branch || item.decision || "evaluated"}</span></div><p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-text-muted">{item.response}</p><p className="mt-2 text-[10px] text-text-faint">{date(item.at)}</p></article>) : <p className="text-sm text-text-faint">No submitted scenario responses recorded.</p>}</div></section>}
    {tab === "overview" && <section className="card p-5"><p className="eyebrow">Activity timeline</p><div className="mt-4 space-y-3">{events.length ? events.map((event, i) => <div key={`${event.timestamp}-${i}`} className="flex gap-3"><div className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-brand-600" /><div className="min-w-0"><p className="text-sm">{event.activity}{event.detail ? <span className="text-text-muted"> · {event.detail}</span> : ""}</p><p className="mt-0.5 text-xs text-text-faint">{date(event.timestamp)}{event.score != null ? ` · ${percent(event.score)}` : ""}{event.status ? ` · ${event.status}` : ""}</p></div></div>) : <p className="text-sm text-text-faint">No recorded activity.</p>}</div></section>}
    {["submissions", "workplace", "reviews", "reports"].includes(tab) && <section className="card space-y-4 p-5">
      <h2 className="text-lg font-semibold">{detailNames[tab]} · Versioned internships</h2>
      {workspaceError ? <p role="alert">{workspaceError}</p> : !workspaces ? <p role="status">Loading internships…</p>
        : !workspaces.length ? <p>No versioned internships recorded.</p> : <>
          <label className="block">Internship <select className="input ml-2" value={workspace} onChange={event => setWorkspace(event.target.value)}>
            {workspaces.map(row => <option key={row.id} value={row.id}>{demoName(row.title) || row.role} · {label(row.status)} · {date(row.started_at)}</option>)}
          </select></label>
          <StudentRecords key={workspace} workspace={workspace} tab={tab} />
        </>}
    </section>}
    </div>;
}

function AdminSection({ section }) {
  const go = useNavigate();
  const [activeAdminTab, setActiveAdminTab] = useState("companies");
  const [dashboard, setDashboard] = useState(null); const [analytics, setAnalytics] = useState(null); const [internships, setInternships] = useState(null); const [activity, setActivity] = useState([]);
  const [students, setStudents] = useState([]); const [pagination, setPagination] = useState({ page: 1, page_size: 25, total: 0, pages: 0 }); const [activityLimit, setActivityLimit] = useState(12);
  const [filters, setFilters] = useState({ q: "", baseline_status: "", internship_status: "", simulation_status: "", difficulty: "", activity_status: "", readiness_min: "", readiness_max: "", sort: "registration_date", order: "desc" });
  const setSelected = id => go(`/admin/students/${encodeURIComponent(id)}`); const [error, setError] = useState(""); const [loading, setLoading] = useState(true);
  const load = useCallback(async (page = 1) => {
    setLoading(true); setError("");
    try {
      const params = { ...filters, page, page_size: 25 };
      Object.keys(params).forEach((key) => { if (params[key] === "") delete params[key]; });
      if (section === "overview") {
        const [overview, charts] = await Promise.all([apiClient.get("/api/admin/dashboard"), apiClient.get("/api/admin/analytics")]);
        setDashboard(overview.data); setAnalytics(charts.data);
        apiClient.get("/api/admin/internships-v2").then(({ data }) => setInternships(data)).catch(() => setInternships(null));
      } else if (section === "students") {
        const { data } = await apiClient.get("/api/admin/students", { params });
        setStudents(data.students || []); setPagination(data.pagination);
      } else {
        const { data } = await apiClient.get("/api/admin/activity", { params: { limit: activityLimit } });
        setActivity(data.events || []);
      }
    } catch (err) { setError(err.message); } finally { setLoading(false); }
  }, [filters, activityLimit, section]);
  useEffect(() => { const timer = setTimeout(() => load(1), 250); return () => clearTimeout(timer); }, [load]);
  const updateFilter = (key, value) => setFilters((current) => ({ ...current, [key]: value }));
  const attention = dashboard?.attention_students || [];
  const filterClass = "input min-w-0 w-full";

  return <div className="mc-page">
    <div className="flex justify-between gap-3"><h1 className="font-display text-3xl font-bold">{sectionNames[section]}</h1>
      <button className="btn-secondary" onClick={() => load(pagination.page)} disabled={loading}>{loading ? "Refreshing…" : "Refresh"}</button></div>
    {error && <div className="rounded-xl border border-status-blocked/30 bg-status-blocked/10 p-3 text-sm text-status-blocked">{error}</div>}
    {section === "overview" && dashboard && <>
    <MetricGrid items={[
      ["Registered students", formatCount(dashboard.total_students)],
      ["Active students", formatCount(dashboard.active_students), "Recorded activity within 30 days"],
      ["Versioned internships", internships ? formatCount(Object.values(internships.counts).reduce((a, b) => a + b, 0)) : "Unavailable"],
      ["Students with finalized baselines", formatCount(dashboard.versioned_baseline_completed)],
      ["Canonical practical evaluations", formatCount(dashboard.versioned_evaluations)],
      ["Students needing attention", formatCount(dashboard.students_needing_attention)],
    ]} />
    <OverviewCharts analytics={analytics} internships={internships} />
    <details className="mc-breakdown mc-section"><summary>Legacy baseline and practical performance</summary>
    <dl className="mc-secondary-metrics">
      {[["Completed legacy baselines", dashboard.baseline_completed], ["Active legacy simulations", dashboard.simulations_in_progress],
        ["Students with completed legacy simulations", dashboard.students_completed_simulations],
        ["Completed legacy assessments", dashboard.assessments_completed], ["Feedback reports", dashboard.feedback_reports]].map(([title, value]) =>
          <div key={title}><dt>{title}</dt><dd>{formatCount(value)}</dd></div>)}
    </dl>
    <div className="mc-chart-grid">
      <Donut title="Legacy readiness distribution" subtitle="Latest legacy readiness snapshots" unit="Students"
        data={analytics?.readiness_distribution?.map(row => ({ name: label(row.level), value: row.count }))} />
      <Columns title="Baseline score distribution" subtitle="Legacy completed baseline attempts" data={chartRows(analytics?.baseline_performance, "range")} series={single("count", "Attempts")} unit="Attempts per score band" />
      <Columns title="Practical score distribution" subtitle="Legacy simulation evaluations" data={chartRows(analytics?.simulation_performance, "range")} series={single("count", "Evaluations")} unit="Evaluations per score band" />
      <Columns title="Adaptive branches" subtitle="Legacy simulation decisions" horizontal data={chartRows(analytics?.adaptive_branch_distribution, "branch")} series={single("count", "Decisions")} unit="Decisions" />
    </div></details>
    <section className="card p-5"><div className="flex flex-wrap items-center justify-between gap-2"><div><p className="eyebrow">System generated indicators</p><h2 className="mt-1 font-display text-lg font-semibold">Students needing attention</h2><p className="text-xs text-text-faint">Based on recorded readiness and workflow state; indicators do not represent a human judgment.</p></div><span className="chip">{dashboard.students_needing_attention} indicators</span></div>{attention.length ? <div className="mt-4 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">{attention.map((s) => <button onClick={() => setSelected(s.student_id)} key={s.student_id} className="rounded-xl border border-status-progress/20 bg-status-progress/[0.05] p-3 text-left hover:border-status-progress/50"><p className="text-sm font-semibold">{s.name}</p><p className="mt-1 text-xs text-text-muted">{s.reasons?.join(" · ")}</p>{s.readiness_score != null && <p className="mt-1 font-mono text-xs text-text-faint">Readiness {percent(s.readiness_score)}</p>}</button>)}</div> : <p className="mt-4 text-sm text-text-faint">No current attention indicators.</p>}</section>

    </>}
    {section === "students" && <>
    <section className="card overflow-hidden"><div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/[0.06] p-5"><div><p className="eyebrow">Registered learner records</p><h2 className="mt-1 font-display text-lg font-semibold">Student monitoring</h2></div><span className="chip">{pagination.total} students</span></div>
      <div className="border-b border-slate-200 px-4 py-2">
        <div className="mc-toolbar"><div className="w-full sm:max-w-xs"><input className={filterClass} aria-label="Search students" placeholder="Search name or email" value={filters.q} onChange={(e) => updateFilter("q", e.target.value)}/></div></div>
        <details><summary className="mc-filter-summary">Advanced filters</summary>
        <div className="grid gap-2 pb-2 sm:grid-cols-2 lg:grid-cols-4"><select className={filterClass} value={filters.baseline_status} onChange={(e) => updateFilter("baseline_status", e.target.value)}><option value="">Any baseline status</option><option value="completed">Completed</option><option value="not_started">Not started</option></select><select className={filterClass} value={filters.internship_status} onChange={(e) => updateFilter("internship_status", e.target.value)}><option value="">Any internship status</option><option value="active">Active</option><option value="completed">Completed</option><option value="not_started">Not started</option></select><select className={filterClass} value={filters.simulation_status} onChange={(e) => updateFilter("simulation_status", e.target.value)}><option value="">Any simulation status</option><option value="in_progress">In progress</option><option value="completed">Completed</option><option value="not_started">Not started</option><option value="abandoned">Abandoned</option></select><select className={filterClass} value={filters.difficulty} onChange={(e) => updateFilter("difficulty", e.target.value)}><option value="">Any difficulty</option><option value="beginner">Beginner</option><option value="intermediate">Intermediate</option><option value="advanced">Advanced</option></select><select className={filterClass} value={filters.activity_status} onChange={(e) => updateFilter("activity_status", e.target.value)}><option value="">Any activity</option><option value="active">Active · 30 days</option><option value="inactive">Inactive · 30+ days</option></select><div className="flex gap-2"><input className={filterClass} type="number" min="0" max="100" placeholder="Readiness min" value={filters.readiness_min} onChange={(e) => updateFilter("readiness_min", e.target.value)}/><input className={filterClass} type="number" min="0" max="100" placeholder="Readiness max" value={filters.readiness_max} onChange={(e) => updateFilter("readiness_max", e.target.value)}/></div><div className="flex gap-2"><select className={filterClass} value={filters.sort} onChange={(e) => updateFilter("sort", e.target.value)}><option value="registration_date">Sort: registration</option><option value="name">Sort: name</option><option value="readiness">Sort: readiness</option><option value="baseline">Sort: baseline score</option><option value="last_activity">Sort: last activity</option></select><select aria-label="Sort direction" className="input w-28" value={filters.order} onChange={(e) => updateFilter("order", e.target.value)}><option value="desc">Descending</option><option value="asc">Ascending</option></select></div></div></details></div>
      <div className="overflow-x-auto"><table className="mc-table"><thead><tr className="border-b border-white/[0.06] bg-ink/40 text-[10px] uppercase tracking-wider text-text-faint">{["Student", "Registered", "Baseline", "Scores", "Current difficulty", "Internship", "Legacy simulation", "Legacy attempts", "Last activity", "Status", "Profile"].map((title) => <th className="p-3" key={title}>{title}</th>)}</tr></thead><tbody>{students.map((s) => <tr key={s.student_id} className="cursor-pointer border-b border-white/[0.04] last:border-0" onClick={() => setSelected(s.student_id)}><td className="p-3"><button type="button" className="font-medium hover:underline" onClick={event => { event.stopPropagation(); setSelected(s.student_id); }}>{demoName(s.name)}</button><DemoBadge value={s.name} /><p className="text-xs text-text-faint">{s.email}</p></td><td className="p-3 text-xs text-text-muted">{date(s.registration_date)}</td><td className="p-3"><span className="chip">{s.baseline_status === "completed" ? percent(s.baseline_score) : "Not started"}</span></td><td className="p-3 whitespace-nowrap font-mono text-xs">R {percent(s.readiness_score)}<br/><span className="text-text-faint">C {percent(s.competency_score)}</span></td><td className="p-3 capitalize text-text-muted">{s.versioned ? label(s.current_difficulty?.toLowerCase()) : s.recommended_difficulty || "—"}</td><td className="p-3 capitalize text-text-muted">{label(s.internship_status)}{s.versioned && <p className="text-xs">{s.role} · {s.approved_tasks} approved<br/>{demoName(s.project)}</p>}</td><td className="p-3 capitalize text-text-muted">{s.versioned ? "—" : label(s.simulation_status)}</td><td className="p-3 font-mono">{s.versioned ? "—" : s.simulation_count}</td><td className="p-3 text-xs text-text-muted">{date(s.last_activity)}</td><td className="p-3"><span className="chip">{s.overall_status}</span></td><td><Link onClick={event => event.stopPropagation()} to={`/admin/students/${encodeURIComponent(s.student_id)}`}>View profile</Link></td></tr>)}</tbody></table></div>
      {!students.length && <p className="p-8 text-center text-sm text-text-faint">{loading ? "Loading student records…" : "No students match these filters."}</p>}
      <div className="flex items-center justify-between border-t border-white/[0.06] p-4 text-xs text-text-muted"><span>Page {pagination.page} of {Math.max(1, pagination.pages)} · {pagination.total} students</span><div className="flex gap-2"><button className="btn-ghost" disabled={pagination.page <= 1 || loading} onClick={() => load(pagination.page - 1)}>Previous</button><button className="btn-ghost" disabled={pagination.page >= pagination.pages || loading} onClick={() => load(pagination.page + 1)}>Next</button></div></div>
    </section>

    <InternshipAdmin />
    <section className="space-y-3">
      <div className="flex flex-wrap items-center gap-2 border-b border-white/[0.06] pb-3">
        <span className="eyebrow mr-2">Management Tools:</span>
        <button
          type="button"
          className={`rounded-lg px-4 py-2 text-sm font-medium transition ${
            activeAdminTab === "companies"
              ? "bg-brand-500 text-white shadow-sm"
              : "bg-white/[0.03] text-text-muted hover:bg-white/[0.06] hover:text-text"
          }`}
          onClick={() => setActiveAdminTab("companies")}
        >
          Company Templates
        </button>
        <button
          type="button"
          className={`rounded-lg px-4 py-2 text-sm font-medium transition ${
            activeAdminTab === "questions"
              ? "bg-brand-500 text-white shadow-sm"
              : "bg-white/[0.03] text-text-muted hover:bg-white/[0.06] hover:text-text"
          }`}
          onClick={() => setActiveAdminTab("questions")}
        >
          Assessment Bank
        </button>
      </div>

      {activeAdminTab === "companies" && <CompanyTemplates defaultOpen={true} />}
      {activeAdminTab === "questions" && <AssessmentBank defaultOpen={true} />}
    </section>
    </>}
    {section === "activity" && <>
    <section className="card p-5"><div className="flex items-center justify-between"><div><p className="eyebrow">All students</p><h2 className="mt-1 font-display text-lg font-semibold">Recent system activity</h2></div><button className="btn-ghost" onClick={() => setActivityLimit((n) => n === 12 ? 100 : 12)}>{activityLimit === 12 ? "View all activity" : "Show recent"}</button></div><div className="mt-4 space-y-2">{activity.length ? activity.map((item, i) => <button key={`${item.timestamp}-${i}`} onClick={() => setSelected(item.student_id)} className="flex w-full flex-wrap items-center justify-between gap-2 rounded-xl border border-white/[0.05] bg-white/[0.02] p-3 text-left hover:border-brand-400/30"><span><span className="font-medium">{item.student_name}</span><span className="ml-2 text-sm text-text-muted">{item.activity}</span>{item.detail && <span className="ml-2 text-xs text-text-faint">· {item.detail}</span>}</span><span className="font-mono text-xs text-text-faint">{item.score != null ? `${percent(item.score)} · ` : ""}{date(item.timestamp)}</span></button>) : <p className="text-sm text-text-faint">No recorded events yet.</p>}</div></section>
      <AdminOperations auditOnly />
    </>}
  </div>;
}
const sectionNames = { overview: "Overview", students: "Students", ai: "AI Monitoring", activity: "Activity Logs" };
const detailNames = { overview: "Overview", baseline: "Baseline Assessment", internship: "Internship",
  submissions: "Submissions", workplace: "Workplace", reviews: "Defence/Reviews", reports: "Reports" };
const label = value => value == null ? "—" : String(value).replaceAll("_", " ");

function StudentRecords({ workspace, tab }) {
  const [records, setRecords] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    apiClient.get(`/api/admin/internships-v2/${encodeURIComponent(workspace)}/records`, { signal: controller.signal })
      .then(({ data }) => { if (!controller.signal.aborted) setRecords(data); })
      .catch(err => { if (!controller.signal.aborted) setError(err.message); });
    return () => controller.abort();
  }, [workspace]);
  if (error) return <p role="alert">{error}</p>;
  if (!records) return <p role="status">Loading saved records…</p>;
  const tables = {
    submissions: [["Task", "Version", "Format", "Evaluation", "Outcome", "Score", "Submitted"],
      row => [row.task, row.version, row.format, row.status, row.outcome, percent(row.score), date(row.created_at)]],
    workplace: [["Sprint", "Event", "Status", "Delivered", "Acknowledged", "Resolved", "Processing note"],
      row => [row.sprint_number, row.description, row.mode === "informational" ? "Informational" : row.status,
        date(row.delivered_at), date(row.acknowledged_at), row.mode === "informational" ? null : date(row.resolved_at), row.failure_code]],
    reviews: [["Sprint", "Defence status", "Review score", "Answers submitted", "Manager Satisfaction"],
      row => [row.sprint_number, row.status, percent(row.score), row.defence_scoring ? `${row.defence_scoring.answered}/${row.defence_scoring.question_count}` : null, row.satisfaction]],
    reports: [["Version", "Status", "Generated", "Completed", "PDF", "Processing note"],
      row => [row.version, row.status, date(row.generated_at), date(row.completed_at), row.report_available ? "Available" : "Unavailable", row.failure_code]],
  };
  const [headings, fields] = tables[tab];
  if (!records[tab].length) return <p>No saved {tab} records for this internship.</p>;
  const scoreRows = tab === "submissions" ? records.submissions.filter(row => row.task).slice().reverse().map(row => ({
    name: `${row.task} · v${row.version}`, score: row.score,
  })) : tab === "reviews" ? records.reviews.map(row => ({ name: "Sprint " + row.sprint_number, score: row.score })) : [];
  return <div className="space-y-3">
    {tab === "workplace" && <>
      <p>Manager Satisfaction · {records.satisfaction ?? "Unassessed"}</p>
      <SavedCompetencies title="Latest workplace competency assessment"
        rows={records.competencies?.filter(item => workplaceCompetencies.has(item.id))} labels={records.competency_labels} />
    </>}
    {["submissions", "reviews"].includes(tab) && <Columns title={tab === "submissions" ? "Practical scores by submitted version" : "Sprint review performance"}
      horizontal={tab === "submissions"} score data={scoreRows} series={single("score", "Score")} unit="Score" />}
    <div className="overflow-x-auto"><table className="mc-table">
    <thead><tr>{headings.map(title => <th className="p-2" scope="col" key={title}>{title}</th>)}</tr></thead>
    <tbody>{records[tab].map(row => <tr key={row.id}>{fields(row).map((value, index) =>
      <td className="border-t border-white/10 p-2" key={index}>{headings[index] === "Event" || headings[index] === "Task" ? value ?? "—" : label(value)}</td>)}</tr>)}</tbody>
  </table></div>
    {tab === "reviews" && records.reviews.filter(row => row.competencies?.length).map(row =>
      <SavedCompetencies key={row.id} title={`Sprint ${row.sprint_number} competency assessment`}
        rows={row.competencies} labels={records.competency_labels} />)}
  </div>;
}

function AdminIcon({ name }) {
  const paths = { brand: "M3 4h18v13H3zM8 21h8m-4-4v4", overview: "M3 3h7v7H3zm11 0h7v7h-7zM3 14h7v7H3zm11 0h7v7h-7z",
    students: "M16 21v-2a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v2m11-14a4 4 0 1 1-8 0 4 4 0 0 1 8 0m7 14v-2a4 4 0 0 0-3-4",
    ai: "M3 3v18h18M8 16v-4m5 4V7m5 9v-6", activity: "M5 3h14v18H5zM8 8h8m-8 4h8m-8 4h5",
    exit: "M10 3H4v18h6m4-14 5 5-5 5m-5-5h10" };
  return <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={paths[name]} /></svg>;
}

export default function Admin() {
  const { section = "overview", studentId, tab = "overview" } = useParams();
  const { logout } = useAuth();
  if (!(section in sectionNames) || (studentId && (section !== "students" || !(tab in detailNames)))) return <Navigate to="/admin" replace />;
  return <div className="mission-control md:grid md:grid-cols-[12.75rem_minmax(0,1fr)]">
    <aside className="mc-sidebar sticky top-0 z-10 flex flex-wrap items-center gap-3 md:h-screen md:flex-col md:items-stretch">
      <Link className="mc-brand" to="/admin"><AdminIcon name="brand" />Mission Control</Link>
      <nav aria-label="Administration" className="flex flex-wrap gap-1 md:mt-4 md:flex-col">
        {Object.entries(sectionNames).map(([id, title]) => <NavLink key={id} end={id === "overview"}
          to={id === "overview" ? "/admin" : "/admin/" + id}
          className="mc-nav-link"><AdminIcon name={id} />{title}</NavLink>)}
      </nav>
      <button className="mc-signout md:mt-auto" onClick={logout}><AdminIcon name="exit" />Sign out</button>
    </aside>
    <main className="mc-content">
      {studentId ? <StudentDetail key={studentId} studentId={studentId} tab={tab} />
        : section === "ai" ? <AdminOperations /> : <AdminSection key={section} section={section} />}
    </main>
  </div>;
}

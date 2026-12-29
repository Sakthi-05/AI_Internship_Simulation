import { Columns, Donut, MetricGrid, formatCount } from "../components/AdminCharts";
import "./mission-control.css";
import { useCallback, useEffect, useState } from "react";
import { Link, NavLink, Navigate, useNavigate, useParams } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import InternshipAdmin from "../components/InternshipAdmin";
import AdminOperations from "../components/AdminOperations";
import { apiClient } from "../api/client";

const date = (value) => value ? new Date(value).toLocaleString([], { dateStyle: "medium", timeStyle: "short" }) : "—";
const percent = (value) => value == null ? "—" : `${Number(value).toFixed(2)}%`;

const demoName = value => value?.replace(/^\[Synthetic demo\]\s*/i, "");
const DemoBadge = ({ value }) => /^\[Synthetic demo\]/i.test(value || "") ? <span className="chip ml-2">Demo</span> : null;

const single = (key, name) => [{ key, name }];
const chartRows = (rows, nameKey) => rows?.map(row => ({ ...row, name: label(row[nameKey]) }));
function CompetencyBars({ baseline }) {
  return <Columns title="Recorded skill scores" horizontal score unit="Score"
    data={Object.entries(baseline ?? {}).map(([key, value]) => ({ name: label(key), baseline: value }))}
    series={single("baseline", "Baseline")} />;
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
      ["Baseline", baseline.status === "finalized" ? percent(baseline.score) : "—"], ["Approved core tasks", `${record.approved_tasks}/${record.task_total}`],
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

function OverviewCharts({ analytics }) {
  const overview = analytics?.versioned_overview;
  const sprintStates = ["locked", "active", "review", "completed"];
  const sprints = overview?.sprints.length ? [1, 2, 3, 4].map(number => ({
    name: "Sprint " + number,
    ...Object.fromEntries(sprintStates.map(state => [state,
      overview.sprints.find(row => row.number === number && row.status === state)?.count ?? 0])),
  })) : [];
  const lifecycle = { active: "#2454A6", sprint_review: "#7247A3", completed: "#146B58", paused: "#B16A14", discontinued: "#63738C" };
  return <>
    <section className="mc-section">
      <header><h2>Workspace status</h2><p>Current status across versioned workspaces.</p></header>
      <div className="mc-chart-grid">
        <Donut title="Internship lifecycle" subtitle="All versioned workspaces" unit="Workspaces"
          data={Object.entries(overview?.lifecycle ?? {}).map(([state, value]) => ({ name: label(state), value, color: lifecycle[state] }))} />
      </div>
    </section>
    <section className="mc-section">
      <header><h2>Career tracks and sprint progression</h2><p>All versioned workspaces</p></header>
      <div className="mc-chart-grid">
        <Columns title="Career tracks" data={overview?.tracks} series={single("count", "Workspaces")} unit="Workspaces" />
        <Columns title="Sprint progression" data={sprints} stacked
          series={sprintStates.map(key => ({ key, name: label(key), color: lifecycle[key] ?? (key === "review" ? "#7247A3" : "#63738C") }))} unit="Sprints" />
      </div>
      <Columns title="Latest assigned difficulty" subtitle="Latest assigned task per student with a versioned internship" data={chartRows(analytics?.versioned_difficulties, "difficulty")}
        series={single("count", "Students")} unit="Students" />
    </section>
    <section className="mc-section">
      <header><h2>Competency performance</h2><p>Scores from available student competency evidence.</p></header>
      <Columns title="Average competency scores" subtitle="Latest canonical cumulative review per student" horizontal score
        data={analytics?.versioned_competencies?.map(row => ({ ...row, name: row.assessed == null ? row.competency : row.competency + " (n=" + row.assessed + ")" }))} series={single("score", "Score")} unit="Score" />
      <Columns title="Assessed competency score distribution" subtitle="Common technical and workplace scores from the latest cumulative reviews"
        data={chartRows(analytics?.versioned_competency_distribution, "range")}
        series={[{ key: "count", name: "Recorded scores", color: "#7247A3" }]} unit="Assessed scores" />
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
    Promise.all([apiClient.get(`/api/admin/students/${encodeURIComponent(studentId)}`), apiClient.get(`/api/admin/students/${encodeURIComponent(studentId)}/activity`, { params: { versioned_only: true } })]).then(([detail, activity]) => {
      if (alive) { setData(detail.data); setEvents(activity.data.events || []); }
    }).catch((err) => alive && setError(err.message));
    return () => { alive = false; };
  }, [studentId]);
  if (error) return <p role="alert">Could not load student details: {error}</p>;
  if (!data) return <p role="status">Loading student details…</p>;
  const { profile, baseline, versioned } = data;
  return <div className="mc-page">
    <div className="mc-profile-header flex flex-wrap items-start justify-between gap-4"><div><Link className="btn-ghost mb-3" to="/admin/students">← All students</Link><p className="eyebrow">Student monitoring</p><h1 className="font-display text-2xl font-bold">{demoName(profile.name)}<DemoBadge value={profile.name} /></h1><p className="mt-1 text-sm text-text-muted">{profile.email} · Registered {date(profile.registered_at)}</p><p className="mt-1 text-xs text-text-faint">{profile.role ? `Profile role: ${profile.role}` : "Profile role not recorded"}{profile.target_role ? ` · Target: ${profile.target_role}` : ""}{profile.domain ? ` · ${profile.domain}` : ""}</p></div></div>

    <nav aria-label="Student detail" className="mc-section-tabs">{Object.entries(detailNames).map(([id, label]) =>
      <NavLink end key={id} className="mc-tab"
        to={`/admin/students/${encodeURIComponent(studentId)}${id === "overview" ? "" : "/" + id}`}>{label}</NavLink>)}</nav>
    {tab === "overview" && versioned && <ModernJourney record={versioned} baseline={baseline} />}
    {tab === "overview" && !versioned && <p>No versioned internship recorded.</p>}
    {tab === "baseline" && <div className="mc-chart-grid"><section className="card p-5"><p className="eyebrow">Baseline assessment</p><h2 className="mt-1 font-display text-lg font-semibold">{baseline.status === "finalized" ? percent(baseline.score) : "No finalized baseline"}</h2>{baseline.status === "finalized" && <><p className="text-xs text-text-faint">{baseline.answered_count}/{baseline.question_count} answers · {date(baseline.completed_at)}</p><div className="mt-4 grid grid-cols-2 gap-4 text-sm"><div><p className="text-xs text-text-faint">Strengths</p><p className="mt-1">{baseline.strengths?.join(", ") || "—"}</p></div><div><p className="text-xs text-text-faint">Growth areas</p><p className="mt-1">{baseline.weaknesses?.join(", ") || "—"}</p></div></div><p className="mt-4 text-xs text-text-muted">Recommended level: <span className="capitalize">{baseline.recommended_level || "—"}</span></p></>}</section>
      <CompetencyBars baseline={baseline.status === "finalized" ? data.baseline_skill_scores : null} /></div>}

    {tab === "internship" && <>
    {versioned && <ModernJourney record={versioned} baseline={baseline} />}
    {versioned ? <InternshipAdmin studentId={studentId} /> : <p>No versioned internship recorded.</p>}
    </>}
    {tab === "overview" && <section className="card p-5"><p className="eyebrow">Recent versioned activity · up to 100 records</p><div className="mt-4 space-y-3">{events.length ? events.map((event, i) => <div key={`${event.timestamp}-${i}`} className="flex gap-3"><div className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-brand-600" /><div className="min-w-0"><p className="text-sm">{event.activity}{event.detail ? <span className="text-text-muted"> · {event.detail}</span> : ""}</p><p className="mt-0.5 text-xs text-text-faint">{date(event.timestamp)}{event.score != null ? ` · ${percent(event.score)}` : ""}{event.status ? ` · ${event.status}` : ""}</p></div></div>) : <p className="text-sm text-text-faint">No recorded activity.</p>}</div></section>}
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
  const [dashboard, setDashboard] = useState(null); const [analytics, setAnalytics] = useState(null); const [activity, setActivity] = useState([]);
  const [students, setStudents] = useState([]); const [pagination, setPagination] = useState({ page: 1, page_size: 25, total: 0, pages: 0 }); const [activityLimit, setActivityLimit] = useState(12);
  const [filters, setFilters] = useState({ q: "", baseline_status: "", internship_status: "", difficulty: "", activity_status: "", sort: "registration_date", order: "desc" });
  const setSelected = id => go(`/admin/students/${encodeURIComponent(id)}`); const [error, setError] = useState(""); const [loading, setLoading] = useState(true);
  const load = useCallback(async (page = 1) => {
    setLoading(true); setError("");
    try {
      const params = { ...filters, page, page_size: 25, versioned_only: true };
      Object.keys(params).forEach((key) => { if (params[key] === "") delete params[key]; });
      if (section === "overview") {
        const [overview, charts] = await Promise.all([apiClient.get("/api/admin/dashboard"), apiClient.get("/api/admin/analytics")]);
        setDashboard(overview.data); setAnalytics(charts.data);
      } else if (section === "students") {
        const { data } = await apiClient.get("/api/admin/students", { params });
        setStudents(data.students || []); setPagination(data.pagination);
      } else {
        const { data } = await apiClient.get("/api/admin/activity", { params: { limit: activityLimit, versioned_only: true } });
        setActivity(data.events || []);
      }
    } catch (err) { setError(err.message); } finally { setLoading(false); }
  }, [filters, activityLimit, section]);
  useEffect(() => { const timer = setTimeout(() => load(1), 250); return () => clearTimeout(timer); }, [load]);
  const updateFilter = (key, value) => setFilters((current) => ({ ...current, [key]: value }));
  const overview = analytics?.versioned_overview;
  const blockers = overview?.blockers ?? [];
  const filterClass = "input min-w-0 w-full";

  return <div className="mc-page">
    <div className="flex justify-between gap-3"><h1 className="font-display text-3xl font-bold">{sectionNames[section]}</h1>
      <button className="btn-secondary" onClick={() => load(pagination.page)} disabled={loading}>{loading ? "Refreshing…" : "Refresh"}</button></div>
    {error && <div className="rounded-xl border border-status-blocked/30 bg-status-blocked/10 p-3 text-sm text-status-blocked">{error}</div>}
    {section === "overview" && dashboard && <>
    <MetricGrid items={[
      ["Registered students", formatCount(dashboard.total_students)],
      ["Active students", formatCount(dashboard.active_students), "Recorded activity within 30 days"],
      ["Versioned internships", overview ? formatCount(Object.values(overview.lifecycle).reduce((a, b) => a + b, 0)) : "Unavailable"],
      ["Students with finalized baselines", formatCount(dashboard.versioned_baseline_completed)],
      ["Completed practical evaluations", formatCount(dashboard.versioned_evaluations)],
      ["Workspaces with recorded blockers", overview ? formatCount(blockers.length) : "Unavailable"],
    ]} />
    <OverviewCharts analytics={analytics} />
    <section className="mc-section space-y-3">
      <h2>Recorded workflow blockers</h2>
      {blockers.length ? <ul className="space-y-2">{blockers.map(item => <li key={item.student_id}>
        <button className="btn-ghost" onClick={() => setSelected(item.student_id)}>{demoName(item.name)}</button>
        <span>{item.reasons.join(" · ")}</span>
      </li>)}</ul> : <p>{overview ? "No recorded blockers in the monitored categories." : "Blocker data unavailable."}</p>}
    </section>
    </>}
    {section === "students" && <>
    <section className="card overflow-hidden"><div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/[0.06] p-5"><div><p className="eyebrow">Registered learner records</p><h2 className="mt-1 font-display text-lg font-semibold">Student monitoring</h2></div><span className="chip">{pagination.total} students</span></div>
      <div className="border-b border-slate-200 px-4 py-2">
        <div className="mc-toolbar"><div className="w-full sm:max-w-xs"><input className={filterClass} aria-label="Search students" placeholder="Search name or email" value={filters.q} onChange={(e) => updateFilter("q", e.target.value)}/></div></div>
        <details><summary className="mc-filter-summary">Advanced filters</summary>
        <div className="grid gap-2 pb-2 sm:grid-cols-2 lg:grid-cols-4">
          {[
            ["baseline_status", "Baseline status", ["completed", "not_started"]],
            ["internship_status", "Internship status", ["active", "paused", "sprint_review", "completed", "discontinued", "not_started"]],
            ["difficulty", "Difficulty", ["beginner", "intermediate", "advanced", "expert"]],
            ["activity_status", "Recorded activity", ["active", "inactive"]],
          ].map(([key, name, choices]) => <select key={key} aria-label={name} className={filterClass}
            value={filters[key]} onChange={event => updateFilter(key, event.target.value)}>
            <option value="">Any {name.toLowerCase()}</option>
            {choices.map(value => <option key={value} value={value}>{key === "activity_status"
              ? (value === "active" ? "Within 30 days" : "Over 30 days ago") : label(value)}</option>)}
          </select>)}
          <select aria-label="Sort students" className={filterClass} value={filters.sort}
            onChange={event => updateFilter("sort", event.target.value)}>
            {["registration_date", "name", "baseline", "last_activity"].map(value =>
              <option key={value} value={value}>Sort: {label(value)}</option>)}
          </select>
          <select aria-label="Sort direction" className={filterClass} value={filters.order}
            onChange={event => updateFilter("order", event.target.value)}>
            <option value="asc">Ascending</option><option value="desc">Descending</option>
          </select>
        </div></details></div>
      <div className="overflow-x-auto"><table className="mc-table">
        <thead><tr>{["Student", "Career track", "Baseline", "Internship", "Approved tasks", "Latest difficulty", "Last activity", "Profile"]
          .map(title => <th key={title} scope="col">{title}</th>)}</tr></thead>
        <tbody>{students.map(student => <tr key={student.student_id} className="cursor-pointer"
          onClick={() => setSelected(student.student_id)}>
          <td><strong>{demoName(student.name)}</strong><DemoBadge value={student.name} /><p>{student.email}</p></td>
          <td>{student.role ?? "—"}</td>
          <td>{student.baseline_status === "completed" ? percent(student.baseline_score) : "Not finalized"}</td>
          <td className="capitalize">{label(student.internship_status)}</td>
          <td>{student.versioned ? student.approved_tasks + "/20" : "—"}</td>
          <td className="capitalize">{label(student.current_difficulty?.toLowerCase())}</td>
          <td>{date(student.last_activity)}</td>
          <td><Link onClick={event => event.stopPropagation()}
            to={`/admin/students/${encodeURIComponent(student.student_id)}`}>View profile</Link></td>
        </tr>)}</tbody>
      </table></div>
      {!students.length && <p className="p-8 text-center text-sm text-text-faint">{loading ? "Loading student records…" : "No students match these filters."}</p>}
      <div className="flex items-center justify-between border-t border-white/[0.06] p-4 text-xs text-text-muted"><span>Page {pagination.page} of {Math.max(1, pagination.pages)} · {pagination.total} students</span><div className="flex gap-2"><button className="btn-ghost" disabled={pagination.page <= 1 || loading} onClick={() => load(pagination.page - 1)}>Previous</button><button className="btn-ghost" disabled={pagination.page >= pagination.pages || loading} onClick={() => load(pagination.page + 1)}>Next</button></div></div>
    </section>

    </>}
    {section === "activity" && <>
    <section className="card p-5"><div className="flex items-center justify-between"><div><p className="eyebrow">All students</p><h2 className="mt-1 font-display text-lg font-semibold">Recent student workflow activity</h2></div><button className="btn-ghost" onClick={() => setActivityLimit((n) => n === 12 ? 100 : 12)}>{activityLimit === 12 ? "Show up to 100" : "Show up to 12"}</button></div><div className="mt-4 space-y-2">{activity.length ? activity.map((item, i) => <button key={`${item.timestamp}-${i}`} onClick={() => setSelected(item.student_id)} className="flex w-full flex-wrap items-center justify-between gap-2 rounded-xl border border-white/[0.05] bg-white/[0.02] p-3 text-left hover:border-brand-400/30"><span><span className="font-medium">{item.student_name}</span><span className="ml-2 text-sm text-text-muted">{item.activity}</span>{item.detail && <span className="ml-2 text-xs text-text-faint">· {item.detail}</span>}</span><span className="font-mono text-xs text-text-faint">{item.score != null ? `${percent(item.score)} · ` : ""}{date(item.timestamp)}</span></button>) : <p className="text-sm text-text-faint">No recorded events yet.</p>}</div></section>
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
    reviews: [["Sprint", "Defence status", "Defence score", "Answers submitted", "Manager Satisfaction"],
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
    {["submissions", "reviews"].includes(tab) && <Columns title={tab === "submissions" ? "Practical scores by submitted version" : "Technical Defence scores"}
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

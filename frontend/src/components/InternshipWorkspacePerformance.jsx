import { Link } from "react-router-dom";
import { Line, LineChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ChartPanel, Columns } from "./AdminCharts";
import WorkplaceCompetencyResults from "./WorkplaceCompetencyResults";
import { workspaceUrl } from "../lib/internshipWorkspaceRoutes";

const workplaceIds = new Set(["adaptability", "communication", "collaboration", "professional_judgment", "time_management"]);
const stateLabels = {
  locked: ["locked", "Locked"], accepted: ["approved", "Approved"], awaiting_evaluation: ["submitted", "Submitted"],
  conditional_pass: ["revision", "Conditionally approved"], revision_required: ["revision", "Revision required"],
};
const label = value => value?.replaceAll("_", " ");
const levels = ["BEGINNER", "INTERMEDIATE", "ADVANCED", "EXPERT"];
const scoreSeries = [{ key: "score", name: "Score" }];

function ScoreExceptions({ rows }) {
  const zero = rows?.filter(row => row.score === 0) ?? [];
  const missing = rows?.filter(row => row.score == null) ?? [];
  if (!zero.length && !missing.length) return null;
  return <ul className="sp-score-exceptions">
    {zero.length > 0 && <li><strong>Recorded zero:</strong> {zero.map(row => row.name).join(", ")}</li>}
    {missing.length > 0 && <li><strong>Unassessed:</strong> {missing.map(row => row.name).join(", ")}</li>}
  </ul>;
}

function Difficulty({ rows }) {
  const data = rows.map(row => ({ name: row.name, level: levels.indexOf(row.difficulty?.toUpperCase()) }))
    .filter(row => row.level >= 0);
  return <ChartPanel title="Practical difficulty" subtitle="Recorded task levels, or recorded sprint starting decisions while the internship is in progress.">
    {!data.length ? <p className="mc-chart-empty">No practical difficulty decisions recorded.</p> :
      <div className="mc-chart-fit" style={{ height: 275 }} role="img" aria-label="Practical difficulty progression">
        <ResponsiveContainer width="100%" height="100%" minWidth={0}>
          <LineChart data={data} margin={{ top: 14, right: 24, bottom: 8, left: 5 }}>
            <CartesianGrid stroke="#e5e9f0" vertical={false} />
            <XAxis dataKey="name" minTickGap={25} tick={{ fill: "#344868", fontSize: 13 }} />
            <YAxis type="number" domain={[0, 3]} ticks={[0, 1, 2, 3]} width={105}
              tickFormatter={n => levels[n].toLowerCase()} tick={{ fill: "#344868", fontSize: 13 }} />
            <Tooltip formatter={n => [levels[n], "Difficulty"]} />
            <Line type="stepAfter" dataKey="level" stroke="#7247a3" strokeWidth={3} dot={{ r: 4 }} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>}
  </ChartPanel>;
}

export default function InternshipWorkspacePerformance({ workspace, reviews, baseline, report, scores, task, waiting, events }) {
  const ordered = Object.entries(reviews).sort(([a], [b]) => Number(a) - Number(b));
  const [latestSprint, latest] = ordered.at(-1) ?? [];
  const slots = workspace.sprints.flatMap(sprint => sprint.slots);
  const accepted = slots.filter(slot => slot.status === "accepted").length;
  const completed = workspace.sprints.filter(sprint => sprint.status === "completed").length;
  const practical = report?.tasks?.map((row, index) => ({ name: "Task " + (index + 1), initial: row.initial_correctness,
    accepted: row.accepted_correctness, difficulty: row.difficulty })) ?? scores;
  const difficulty = report ? practical : [
    { name: "Sprint 1 start", difficulty: workspace.initial_difficulty },
    ...ordered.filter(([, row]) => row.assessment.adaptation?.difficulty).map(([sprint, row]) => ({
      name: "Sprint " + (Number(sprint) + 1) + " start", difficulty: row.assessment.adaptation.difficulty,
    })),
    ...(task?.task?.difficulty ? [{ name: "Current task", difficulty: task.task.difficulty }] : []),
  ];
  const competencies = latest?.assessment.cumulative_competencies ?? report?.final_competencies ?? [];
  const competencyRows = (workplace) => competencies.filter(row => workplaceIds.has(row.id) === workplace).map(row => ({
    name: latest?.labels?.[row.id] ?? report?.competency_labels?.[row.id] ?? label(row.id), score: row.score,
  }));
  const baselineRows = baseline?.score?.skill_observations?.map(row => ({
    name: baseline.labels?.[row.skill_id] ?? label(row.skill_id),
    score: row.weighted_percentage == null ? null : Number(row.weighted_percentage),
  }));
  return <div className="student-performance">
    <section className="sp-summary" aria-label="Internship progress summary">
      <div><span>Core tasks approved</span><strong>{accepted} / {slots.length}</strong></div>
      <div><span>Sprints completed</span><strong>{completed} / {workspace.sprints.length}</strong></div>
      <div><span>Internship status</span><strong className="capitalize">{label(workspace.status)}</strong></div>
    </section>
    <section className="sp-section">
      <h2>Task and sprint progression</h2>
      <div className="sp-grid">
        {workspace.sprints.map(sprint => <div key={sprint.number} className="sp-sprint">
          <h3>Sprint {sprint.number}</h3><p>{sprint.name}</p>
          <ol aria-label={`Sprint ${sprint.number} tasks`}>{sprint.slots.map((slot, index) => {
            const [tone, status] = stateLabels[slot.status] ?? ["active", label(slot.status) || "Active"];
            return <li className={`sp-task sp-${tone}`} key={slot.id}>
              <span className="sp-task-index">{slot.sequence ?? (sprint.number - 1) * 5 + index + 1}</span>
              <span>{status}</span>
            </li>;
          })}</ol>
          <p className="sp-stage">{sprint.status === "completed" ? "Review completed" : sprint.status === "review" ? "Review in progress" : sprint.status === "active" ? "Current sprint" : "Locked"}</p>
        </div>)}
      </div>
      <Link className="sp-link" to={workspaceUrl(workspace.id, "reviews")}>Open sprint reviews and evidence</Link>
    </section>
    <section className="sp-section">
      <h2>Technical performance</h2>
      <Columns title="Initial and accepted practical scores" horizontal score unit="Score" data={practical}
        series={[{ key: "initial", name: "Initial", color: "#2454a6" }, { key: "accepted", name: "Accepted", color: "#146b58" }]} />
      <Difficulty rows={difficulty} />
      <div className="sp-chart-grid">
        <Columns title="Technical Defence · published sprint review score" subtitle="The saved assessment supplies one shared score for each review." score unit="Score"
          data={ordered.map(([number, { assessment }]) => ({ name: "Sprint " + number, score: assessment.review_performance }))} series={scoreSeries} />
        <div><Columns title="Baseline skills · weighted performance" horizontal score unit="Score" data={baselineRows} series={scoreSeries} />
          <ScoreExceptions rows={baselineRows} /></div>
      </div>
    </section>
    <section className="sp-section">
      <h2>Competency evidence</h2>
      {!latest && !report && <p>{waiting ? "Completed sprint assessments will appear here when their results are available."
        : "Competency assessments become available after your first finalized sprint review."}</p>}
      {competencies.length > 0 && <div className="sp-chart-grid">
        <div><Columns title="Technical and role competencies" horizontal score unit="Score" data={competencyRows(false)} series={scoreSeries} />
          <ScoreExceptions rows={competencyRows(false)} /></div>
        <div><Columns title="Workplace competencies" horizontal score unit="Score" data={competencyRows(true)} series={[{ key: "score", name: "Score", color: "#146b58" }]} />
          <ScoreExceptions rows={competencyRows(true)} /></div>
      </div>}
      {latest && <details className="sp-details">
        <summary>Cumulative assessment through Sprint {latestSprint}</summary>
        <ul className="sp-competency-list">{competencyRows(false).map(row => <li key={row.name}>{row.name} · {row.score == null ? "Unassessed" : row.score + "/100"}</li>)}</ul>
        <WorkplaceCompetencyResults assessment={latest.assessment} labels={latest.labels} title="Workplace evidence and feedback" />
      </details>}
    </section>
    <section className="sp-section">
      <h2>Workplace activity and Manager Satisfaction</h2>
      {events && <p>{events.filter(event => event.status === "resolved").length} resolved · {events.filter(event => event.status === "delivered").length} delivered · {events.filter(event => event.system_unavailable).length} system-unavailable</p>}
      {ordered.length ? <ul className="sp-satisfaction">{ordered.map(([number, { assessment }]) => <li key={number}>
        <strong>Sprint {number}</strong><span>{assessment.satisfaction?.category ?? "Unassessed"}</span>
      </li>)}</ul> : <p>No Manager Satisfaction ratings have been published.</p>}
      <Link className="sp-link" to={workspaceUrl(workspace.id, "workplace", "inbox")}>Open Workplace Inbox</Link>
    </section>
  </div>;
}

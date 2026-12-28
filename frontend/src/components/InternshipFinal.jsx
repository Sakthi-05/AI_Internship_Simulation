import { displayStudentTitle } from "../lib/demoPresentation";
import { presentBehaviouralNarrative } from "../lib/behaviouralEvidencePresentation";
import { useEffect, useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiClient } from "../api/client";
import { WorkplaceCompetencyResult } from "./WorkplaceCompetencyResults";
import { Link } from "react-router-dom";
import { workspaceUrl } from "../lib/internshipWorkspaceRoutes";

const label = value => String(value ?? "Unavailable").replaceAll("_", " ");

function evidenceLabel(ref, data) {
  const task = data.tasks.find(item => item.ref === ref);
  if (task) return task.title;
  const [scope, sprint, item] = ref.split(":");
  const title = {
    defence: "Defence question", workplace: "Workplace observation",
    satisfaction: "Manager Satisfaction", learning: "Learning observation",
  }[scope];
  return title && sprint ? `Sprint ${sprint} · ${title}${item ? ` ${item}` : ""}` : "Supporting evidence";
}

function Scores({ title, data, fields }) {
  return <section className="space-y-2">
    <h3 className="text-lg font-semibold">{title}</h3>
    <div className="h-60 w-full min-w-0">
      <ResponsiveContainer width="100%" height="100%" minWidth={0}>
        <BarChart data={data}>
          <CartesianGrid strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="label" />
          <YAxis domain={[0, 100]} />
          <Tooltip />
          <Legend />
          {fields.map(([key, name, color]) => <Bar key={key} dataKey={key} name={name} fill={color} />)}
        </BarChart>
      </ResponsiveContainer>
    </div>
  </section>;
}

function Report({ result }) {
  const { data, synthesis } = result;
  const series = data.tasks.map((task, index) => ({
    label: index + 1, initial: task.initial_correctness, final: task.accepted_correctness,
  }));
  const score = [["score", "Score", "#16847d"]];
  const profiles = [
    ["Common technical competencies", item => !data.skills.includes(item.id) && !data.workplace_dimensions.includes(item.id)],
    ["Domain skills", item => data.skills.includes(item.id)],
    ["Workplace competencies", item => data.workplace_dimensions.includes(item.id)],
  ];
  return <>
    {data.student && <p>Student · {displayStudentTitle(data.student.name) || data.student.id}</p>}
    <p className="text-sm">{displayStudentTitle(data.title)} · {label(data.role)} · {label(data.domain)}</p>
    <p>{data.stack.map(item => label(item.technology_id)).join(", ")}</p>
    <p>{data.tasks.length} approved tasks · {data.reviews.length} canonical reviews · {data.reviews.reduce(
      (count, row) => count + row.defence.length, 0)} defence questions</p>
    <p>{data.planned_days} planned days. {data.active_duration == null ? "Measured actionable duration unavailable."
      : `${(data.active_duration / 3600).toFixed(1)} measured actionable hours.`} Actual work hours are unobservable.</p>
    {data.timing && <p>{data.timing.pause_count} pauses · {
      data.timing.sprints.reduce((total, sprint) => total + sprint.extensions.length, 0)
    } extensions</p>}
    <p>Theoretical baseline {label(data.baseline.weighted_percentage)} · Initial practical difficulty {label(data.initial_difficulty)}</p>
    {data.milestones?.length > 0 && <section><h3 className="text-lg font-semibold">Project portfolio</h3>
      <ul>{data.milestones.map(item => <li key={item.sprint_number}>Sprint {item.sprint_number} · {item.description}</li>)}</ul></section>}
    <div className="iw-report-charts"><Scores title="Task correctness" data={series}
      fields={[["initial", "Initial evaluated", "#16847d"], ["final", "Final accepted", "#5274c1"]]} />
    <section>
      <h3 className="text-lg font-semibold">Practical difficulty trajectory</h3>
      <ol className="grid grid-cols-2 gap-2 sm:grid-cols-5">
        {data.tasks.map((row, index) => <li key={row.ref} className="rounded border border-current/20 p-2">
          Task {index + 1} · {label(row.difficulty)}
        </li>)}
      </ol>
    </section>
    <Scores title="Sprint Review Performance" data={data.reviews.map(row => ({
      label: `Sprint ${row.sprint}`, score: row.review_performance,
    }))} fields={score} /></div>
    {profiles.map(([title, filter]) => <div key={title}>
      <Scores title={title} data={data.final_competencies.filter(filter).map(row => ({
        label: data.competency_labels?.[row.id] ?? label(row.id), score: row.score,
      }))} fields={score} />
      <ul className="space-y-2">{data.final_competencies.filter(filter).map(row => data.workplace_dimensions.includes(row.id) ? <WorkplaceCompetencyResult key={row.id} item={row}
        name={data.competency_labels?.[row.id] ?? label(row.id)} descriptor={data.final_levels?.[row.id]}
        coverage={data.workplace_methodology ? data.reviews.at(-1)?.coverage?.[row.id] : null} /> : <li key={row.id}>
        {data.competency_labels?.[row.id] ?? label(row.id)} · {label(row.score)} · {data.final_levels?.[row.id] ?? row.strength}
      </li>)}</ul>
    </div>)}
    <section className="overflow-x-auto">
      <h3 className="text-lg font-semibold">Competency progression</h3>
      <table className="w-full text-left text-sm">
        <caption className="text-left">Sprint score / cumulative score</caption>
        <thead><tr><th scope="col">Competency</th>{data.reviews.map(row => <th key={row.sprint} scope="col">
          Sprint {row.sprint}
        </th>)}</tr></thead>
        <tbody>{data.final_competencies.map(row => <tr key={row.id}>
          <th className="py-2 pr-3" scope="row">{data.competency_labels?.[row.id] ?? label(row.id)}</th>
          {data.reviews.map(review => <td className="pr-3" key={review.sprint}>
            {label(review.sprint_competencies.find(item => item.id === row.id)?.score)} / {
              label(review.cumulative_competencies.find(item => item.id === row.id)?.score)}
          </td>)}
        </tr>)}</tbody>
      </table>
    </section>
    <section>
      <h3 className="text-lg font-semibold">Workplace events, satisfaction and learning</h3>
      <ol className="space-y-3">{data.reviews.map(row => <li key={row.sprint} className="rounded border border-current/20 p-3">
        <strong>Sprint {row.sprint} · {row.satisfaction.category}</strong>
        <p>{row.satisfaction_default ? "Default Neutral. No eligible workplace evidence." : row.satisfaction.reasons.map(presentBehaviouralNarrative).join(" ")}</p>
        <p>{row.events.filter(event => event.status === "resolved").length} of {row.events.length} valid delivered events resolved.
          {row.satisfaction.timing_available ? " Some event timing was available." : " Event timing unavailable."}</p>
        {row.system_unavailable_events?.length > 0 && <p>{row.system_unavailable_events.length} system-unavailable opportunities. No student failure recorded.</p>}
        {row.adaptation && <p>{row.adaptation.rationale}</p>}
        {row.learning.map(item => <p key={item.dimension}>{label(item.dimension)} · {item.state} · {item.observation}</p>)}
      </li>)}</ol>
    </section>
    <section>
      <h3 className="text-lg font-semibold">Final evidence synthesis</h3>
      {Object.entries(synthesis).map(([key, value]) => <div className="py-2" key={key}>
        <h4 className="font-semibold capitalize">{label(key)}</h4>
        {value === null && <p>Unavailable</p>}
        {(Array.isArray(value) ? value : value ? [value] : []).map((item, index) => <p key={index}>
          {item.state ?? item.priority ? `${item.state ?? item.priority} · ` : ""}{presentBehaviouralNarrative(item.text)}{" "}
          {item.success_check && <span className="block text-sm">Success check · {item.success_check}</span>}
          <span className="text-sm">({item.evidence_refs.map(ref => <a key={ref} className="mr-2 underline"
            href={`#evidence-${ref}`}>{evidenceLabel(ref, data)}</a>)})</span>
        </p>)}
      </div>)}
    </section>
    <section>
      <h3 className="text-lg font-semibold">Methodology and limitations</h3>
      <p>The baseline describes theoretical starting context. The final scores come from Sprint 4 cumulative assessments.
        Practical work, defence and workplace outcomes are separate measures. Static evidence does not establish
        runtime results, authorship, external assistance or time spent.</p>
    </section>
    <h3 className="text-lg font-semibold">Evidence appendix</h3>
    {data.tasks.map(task => <details key={task.ref} id={`evidence-${task.ref}`}>
      <summary>{task.title}</summary>
      <p>Initial {label(task.initial_correctness)} · First accepted {label(task.first_accepted)} ·
        Final accepted {label(task.accepted_correctness)} · {task.submission_attempts} evaluated submissions ·
        {task.attempts} scored attempts · {task.revisions} meaningful revisions</p>
      {task.finding.feedback?.map((item, index) => <p key={index}>{item}</p>)}
      {task.finding.findings?.map(item => <p key={item.criterion_id}>{item.status} · {item.explanation}</p>)}
    </details>)}
    {data.reviews.flatMap(row => row.defence).map(item => <details key={item.ref} id={`evidence-${item.ref}`}>
      <summary>{evidenceLabel(item.ref, data)} · {item.question}</summary>
      <p className="whitespace-pre-wrap break-words">{item.answer || "Unanswered"}</p>
      <p>{item.evaluation.status} · {item.evaluation.feedback}</p>
    </details>)}
    {Object.entries(data.reference_index).filter(([, item]) => item.scope !== "technical").map(([ref, item]) =>
      <div key={ref} id={`evidence-${ref}`}><p><strong>{evidenceLabel(ref, data)}</strong> · {Array.isArray(item.summary) ? item.summary.map(presentBehaviouralNarrative).join(" ") : presentBehaviouralNarrative(item.summary)}</p>
        {item.behaviour && <p className="text-sm break-words">{label(item.behaviour.basis)} · {label(item.behaviour.polarity)}{item.canonical_review_ref && ` · Linked to the canonical sprint review`}{item.behaviour.excerpt && ` · Student evidence: ${item.behaviour.excerpt}`}</p>}
      </div>)}
  </>;
}

export default function InternshipFinal({ workspace, refresh, canGenerate }) {
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const path = `/api/internships-v2/workspaces/${workspace.id}/final`;
  useEffect(() => {
    let current = true;
    const load = () => apiClient.get(path).then(({ data }) => current && setResult(data))
      .catch(failure => current && setError(failure.message));
    load();
    const interval = result?.status === "pending" && !busy ? setInterval(load, 2500) : null;
    return () => { current = false; clearInterval(interval); };
  }, [path, result?.status, busy]);

  async function generate() {
    setBusy(true);
    setError(null);
    try {
      const { data } = await apiClient.post(path, {}, { timeout: 215_000 });
      setResult(data);
      if (data.status === "completed") await refresh();
    } catch (failure) {
      setError(failure.message);
    } finally {
      setBusy(false);
    }
  }

  async function download(published = false) {
    try {
      const { data } = await apiClient.get(path + "/pdf", {
        responseType: "blob", params: published ? { format: "published" } : undefined,
      });
      const url = URL.createObjectURL(data);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `internship-${result.id}${published ? "-published" : ""}.pdf`;
      anchor.click();
      setTimeout(() => URL.revokeObjectURL(url), 30000);
    } catch (failure) {
      setError(failure.message);
    }
  }

  return <section className="card space-y-4 p-5 sm:p-7">
    <h2 className="text-xl font-bold">Final internship assessment</h2>
    {error && <p role="alert">{error}</p>}
    {(!result || busy || result.status === "pending") && <p role="status">
      {result?.stage === "report" ? "Preparing report…" : busy || result ? "Evaluating final evidence…" : "Checking final eligibility…"}
    </p>}
    {result?.status === "blocked" && <><ul className="list-disc pl-5">{result.blockers.map(gap =>
      <li key={gap.competency || gap.code}>{gap.competency
        ? `${gap.label ?? label(gap.competency)} · ${gap.evidence_unavailable ? "Unassessed" : "Assessment recorded"}, ${gap.observations} of ${gap.required_observations} observations${gap.substantial_required && !gap.substantial_available ? ", substantial demonstration missing" : ""}${gap.system_unavailable_events ? "; system-unavailable workplace opportunities recorded" : ""}`
        : label(gap.code)}</li>)}</ul>
      {result.blockers.some(gap => gap.code === "competency_coverage") && <p role="status">Mandatory competency evidence remains incomplete. Review your saved assessments and workplace opportunities. If no replacement action is available, contact the administrator for controlled review of the evidence.</p>}
      {result.blockers.some(gap => gap.code === "competency_coverage" || gap.code === "workplace_responsibilities_pending") && <Link className="underline" to={workspaceUrl(workspace.id, "workplace")}>Review workplace opportunities</Link>}
      {result.blockers.some(gap => gap.code === "frozen_evidence_changed") && <p role="alert">The saved assessment evidence could not be reconciled. Contact the administrator for review of the saved report state.</p>}
    </>}
    {result?.status === "failed" && <p role="alert">{result.failure_code?.startsWith("provider_")
      ? "The assessment service could not complete the request. Your evidence is saved. You can retry."
      : result.stage === "report"
        ? "The PDF could not be generated. Your assessment is saved. Retry to generate the report."
        : "The generated assessment could not be verified against your evidence. Your evidence is saved. You can retry."}</p>}
    {canGenerate && ["ready", "failed"].includes(result?.status) && <button className="btn-primary" disabled={busy} onClick={generate}>
      {result.status === "ready" ? "Generate final report" : result.stage === "report" ? "Retry PDF" : "Retry final evaluation"}
    </button>}
    {result?.status === "completed" && <>
      <p role="status">Completed · Report {result.id} · {new Date(result.generated_at).toLocaleString()}</p>
      <button className="btn-primary" onClick={() => download()}>Download PDF</button>{" "}
      <button className="btn-secondary" onClick={() => download(true)}>Download original published PDF</button>
      <Report result={result} />
    </>}
  </section>;
}

import { presentBehaviouralNarrative, workplaceEvidenceLabel } from "../lib/behaviouralEvidencePresentation";

const ids = ["adaptability", "communication", "collaboration", "professional_judgment", "time_management"];
const bands = [[90, "Exceptional"], [80, "Strong"], [70, "Proficient"], [60, "Developing"], [40, "Limited"], [20, "Weak"], [0, "Minimal"]];

export function WorkplaceCompetencyResult({ item, name, descriptor, coverage }) {
  const assessed = item.score != null;
  const level = descriptor ?? (assessed ? bands.find(([floor]) => item.score >= floor)?.[1] : null);
  return <li className="rounded border border-current/15 p-3 space-y-1">
    <div className="flex flex-wrap justify-between gap-2"><strong>{name}</strong>
      <span>{assessed ? `${item.score}/100 · ${level}` : "Unassessed · Insufficient evidence"}</span></div>
    {item.justification && <p className="text-sm">{presentBehaviouralNarrative(item.justification)}</p>}
    {item.behavioural_judgment?.facts?.length > 0 && <details className="text-sm"><summary>Recorded behavioural facts</summary>
      <ul className="space-y-2 pt-2">{item.behavioural_judgment.facts.map(fact => <li key={fact.id}>
        <strong>{fact.kind.replaceAll("_", " ")} · {workplaceEvidenceLabel(fact.source_ref)}</strong>
        {fact.excerpt && <blockquote className="border-l pl-2 break-words">{fact.excerpt}</blockquote>}
        {item.behavioural_judgment.indicators?.filter(selection => selection.fact_id === fact.id).map(selection =>
          <p key={selection.indicator}>{selection.indicator.replaceAll("_", " ")}</p>)}
        <p>Recorded review: {fact.recorded_review.replaceAll("_", " ")}. Test execution unverified.</p>
      </li>)}</ul></details>}
    {item.behavioural_judgment && item.recommendations?.length > 0 && <ul className="text-sm list-disc pl-5">{item.recommendations.map(text => <li key={text}>{text}</li>)}</ul>}
    {coverage && <p className="text-sm">{coverage.independent_observations ?? 0} independent meaningful observations · {coverage.evidence_sufficient ? "Sufficient cumulative evidence" : "Incomplete cumulative coverage"}</p>}
    {coverage?.evidence_sufficient && assessed && item.score < 60 && <p className="text-sm">Low proficiency with sufficient evidence.</p>}
    {item.evidence_refs?.length > 0 && <details className="text-sm"><summary>Evidence references</summary><ul>{item.evidence_refs.map((reference, index) => <li key={reference}>{workplaceEvidenceLabel(reference)}{!reference.includes("workplace:") && ` ${index + 1}`}</li>)}</ul></details>}
  </li>;
}

export default function WorkplaceCompetencyResults({ assessment, labels, scope = "cumulative", title = "Workplace competency assessment" }) {
  const items = assessment?.[scope + "_competencies"]?.filter(item => ids.includes(item.id)) ?? [];
  return <section className="space-y-2"><h3 className="font-semibold">{title}</h3>
    {items.length ? <ul className="space-y-2">{items.map(item => <WorkplaceCompetencyResult key={item.id} item={item}
      name={labels?.[item.id] ?? item.id.replaceAll("_", " ")}
      descriptor={assessment.levels?.[scope]?.[item.id]}
      coverage={scope === "cumulative" && assessment.workplace_methodology ? assessment.coverage?.[item.id] : null} />)}</ul>
      : <p>Competency assessment is pending a finalized sprint review.</p>}
  </section>;
}

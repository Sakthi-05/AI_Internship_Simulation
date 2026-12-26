import WorkplaceCompetencyResults from "./WorkplaceCompetencyResults";

const workplaceIds = new Set(["adaptability", "communication", "collaboration", "professional_judgment", "time_management"]);
const scopes = [
  ["Role-specific competencies", id => !/^TC0[1-8]$/.test(id) && !workplaceIds.has(id)],
  ["Technical competencies", id => /^TC0[1-8]$/.test(id)],
];

export default function InternshipWorkspacePerformance({ reviews, waiting }) {
  const ordered = Object.entries(reviews).sort(([a], [b]) => Number(b) - Number(a));
  if (!ordered.length) return <section className="card space-y-3 p-5">
    <h2 className="text-lg font-semibold">Competency assessments</h2>
    <p>{waiting ? "Completed sprint assessments will appear here when their results are available."
      : "Competency assessments become available after your first finalized sprint review."}</p>
  </section>;
  const [latestSprint, latest] = ordered[0];
  return <>
    <section className="card space-y-3 p-5">
      <h2 className="text-lg font-semibold">Cumulative assessment through Sprint {latestSprint}</h2>
      {scopes.map(([title, matches]) => {
        const entries = latest.assessment.cumulative_competencies.filter(item => matches(item.id));
        return <div key={title}>
          <h3 className="font-semibold">{title}</h3>
          {entries.length ? <ul>{entries.map(item => <li key={item.id}>
            {latest.labels?.[item.id] ?? item.id} · {item.score == null ? "Insufficient evidence" : `${item.score}/100`}
          </li>)}</ul> : <p>Insufficient evidence</p>}
        </div>;
      })}
      <WorkplaceCompetencyResults assessment={latest.assessment} labels={latest.labels} title="Workplace competencies" />
    </section>
    <section className="card space-y-3 p-5">
      <h2 className="text-lg font-semibold">Sprint review results</h2>
      {ordered.map(([number, { assessment }]) => <div key={number}>
        <h3 className="font-semibold">Sprint {number}</h3>
        <p>Technical Defence and sprint review · {assessment.review_performance}/100</p>
        {assessment.satisfaction && <p>Manager satisfaction · {assessment.satisfaction.category}</p>}
      </div>)}
    </section>
  </>;
}

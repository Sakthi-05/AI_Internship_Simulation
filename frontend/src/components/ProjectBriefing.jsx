import { displayStudentTitle } from "../lib/demoPresentation";
import { useEffect, useRef, useState } from "react";
import useInternshipPlan from "../hooks/useInternshipPlan";
import OnboardingLayout from "./OnboardingLayout";
import "./project-briefing.css";

const label = value => value.replaceAll("_", " ").replace(/^./, first => first.toUpperCase());
const artifactNames = slots => [...new Set(slots.flatMap(slot => slot.artifact_categories))].map(label);

function TextList({ items }) {
  const entries = (items ?? []).filter(item => typeof item === "string" && item.trim());
  return entries.length ? <ul className="briefing-list">{entries.map((item, index) => <li key={index}>{item}</li>)}</ul> : null;
}

function BriefingSection({ title, children }) {
  return <section className="briefing-section"><h2>{title}</h2>{children}</section>;
}

function Roadmap({ milestones, sprints }) {
  return <BriefingSection title="Sprint roadmap">
    <ol className="briefing-roadmap">{[...milestones].sort((a, b) => a.sprint_number - b.sprint_number).map((milestone, index) => {
      const sprint = sprints.find(item => item.number === milestone.sprint_number);
      if (!sprint) return null;
      const description = milestone.description?.trim() || sprint.milestone?.trim();
      const deliverables = artifactNames(sprint.slots);
      const plannedDeliverables = (milestone.deliverables ?? []).filter(item => item?.trim());
      return <li key={sprint.number}>
        <span className="briefing-sprint-number" aria-hidden="true">{sprint.number}</span>
        <details open={index === 0 || undefined}>
          <summary><span><strong>Sprint {sprint.number} · {sprint.name}</strong>
            <span className="briefing-meta">{sprint.planned_days} planned days · {sprint.slots.length} core tasks</span></span></summary>
          {description && <p>{description}</p>}
          <TextList items={plannedDeliverables} />
          {!plannedDeliverables.length && deliverables.length > 0 && <p><strong>Deliverables</strong> · {deliverables.join(", ")}</p>}
        </details>
      </li>;
    })}</ol>
  </BriefingSection>;
}

export function BriefingContent({ blueprint, technologies, sprints }) {
  const { resources } = blueprint;
  const deliverables = artifactNames(blueprint.slots);
  return <>
    <BriefingSection title="Project overview">
      {blueprint.business_domain && <p><strong>Business domain</strong> · {blueprint.business_domain}</p>}
      <p>{blueprint.scenario}</p>
      {blueprint.workplace_context && blueprint.workplace_context !== blueprint.scenario && <p>{blueprint.workplace_context}</p>}
    </BriefingSection>
    {blueprint.problem_statement && <BriefingSection title="Business problem"><p>{blueprint.problem_statement}</p></BriefingSection>}
    {blueprint.stakeholders?.length > 0 && <BriefingSection title="Target users and stakeholders"><TextList items={blueprint.stakeholders} /></BriefingSection>}
    {blueprint.objectives?.length > 0 && <BriefingSection title="Project objectives"><TextList items={blueprint.objectives} /></BriefingSection>}
    {blueprint.modules?.length > 0 && <BriefingSection title="Functional modules"><TextList items={blueprint.modules} /></BriefingSection>}
    {blueprint.entities?.length > 0 && <BriefingSection title="Domain entities and relationships"><TextList items={blueprint.entities} /></BriefingSection>}
    {blueprint.workflows?.length > 0 && <BriefingSection title="Business workflows"><TextList items={blueprint.workflows} /></BriefingSection>}
    {blueprint.business_rules?.length > 0 && <BriefingSection title="Business rules"><TextList items={blueprint.business_rules} /></BriefingSection>}
    <BriefingSection title="Technology stack">
      <ul className="briefing-technologies">{technologies.map(technology => <li key={technology}>{technology}</li>)}</ul>
    </BriefingSection>
    {(blueprint.functional_requirements?.length > 0 || blueprint.nonfunctional_requirements?.length > 0) &&
      <BriefingSection title="Technical requirements">
        {blueprint.functional_requirements?.length > 0 && <><h3>Functional requirements</h3><TextList items={blueprint.functional_requirements} /></>}
        {blueprint.nonfunctional_requirements?.length > 0 && <><h3>Nonfunctional requirements</h3><TextList items={blueprint.nonfunctional_requirements} /></>}
      </BriefingSection>}
    <BriefingSection title="Constraints and resources">
      <TextList items={blueprint.scope_boundaries} />
      {blueprint.out_of_scope?.length > 0 && <><h3>Out of scope</h3><TextList items={blueprint.out_of_scope} /></>}
      {resources && <><h3>Planned resources</h3>
        <p>{resources.development_environment === "local_emulator" ? "Local emulator" : "Local development environment"}</p>
        <p>{({ none: "No dataset required", synthetic: "Synthetic data", bundled: "Bundled data" })[resources.dataset_strategy]}</p>
        {resources.assumptions.length > 0 && <><h3>Resource assumptions</h3><TextList items={resources.assumptions} /></>}
      </>}
      {blueprint.feasibility_notes?.length > 0 && <><h3>Feasibility notes</h3><TextList items={blueprint.feasibility_notes} /></>}
    </BriefingSection>
    <Roadmap milestones={blueprint.milestones} sprints={sprints} />
    {deliverables.length > 0 && <BriefingSection title="Expected deliverables"><TextList items={deliverables} /></BriefingSection>}
  </>;
}

function Acceptance({ disabled, onAccept }) {
  const [agreed, setAgreed] = useState(false);
  return <section className="briefing-acceptance" aria-labelledby="briefing-accept-title">
    <h2 id="briefing-accept-title">Ready to accept this project?</h2>
    <p>After acceptance, the selected project and approved technology stack become fixed for your internship.</p>
    <label><input type="checkbox" checked={agreed} disabled={disabled} onChange={event => setAgreed(event.target.checked)} />
      <span>I have reviewed the project scope and agree to begin my internship with this project.</span></label>
    <button className="onboarding-primary" type="button" disabled={!agreed || disabled} onClick={() => {
      setAgreed(false);
      onAccept();
    }}>Accept &amp; start internship</button>
  </section>;
}

export default function ProjectBriefing({ candidates, eligibility, phase, unavailable, confirmationUnresolved, notice,
  onAlternative, onConfirm, onCheckConfirmation, onCheckProjects, children }) {
  const [selection, setSelection] = useState(null);
  const heading = useRef(null);
  const { summary, failed, reload } = useInternshipPlan(eligibility);
  const verified = candidates.filter(candidate => candidate.status === "verified" && candidate.blueprint);
  const selected = verified.find(candidate => candidate.id === selection) ?? verified.find(candidate => candidate.selectable !== false) ?? verified[0];
  const original = verified.find(candidate => !candidate.original_id);
  const alternative = candidates.find(candidate => candidate.original_id === original?.id);
  const alternativePending = phase === "alternative" || (!unavailable && alternative?.status === "generating");
  const locked = Boolean(phase || alternativePending || unavailable || confirmationUnresolved);
  const title = selected?.blueprint.title;
  useEffect(() => { if (summary) heading.current?.focus(); }, [summary]);

  return <OnboardingLayout projectPreparation prerequisitesComplete={Boolean(eligibility)}>
    <div className="project-briefing">
      <p className="onboarding-step-label">Project briefing</p>
      {notice && <p role="alert">{notice}</p>}
      {failed && <div role="alert">We couldn’t load the confirmed profile and sprint plan.
        <button type="button" className="onboarding-secondary" onClick={() => { reload(); onCheckProjects(); }}>Reload briefing details</button></div>}
      {eligibility && !summary && !failed && <p role="status">Loading project briefing…</p>}
      {eligibility && summary && selected && <>
        {verified.length > 1 && <fieldset className="briefing-selector" disabled={Boolean(phase || confirmationUnresolved || unavailable)}>
          <legend>Select a project</legend>
          {verified.map(candidate => <label key={candidate.id}>
            <input type="radio" name="briefing-project" checked={selected.id === candidate.id}
              onChange={() => setSelection(candidate.id)} />
            <span><small>{candidate.original_id ? "Alternative project" : "Original project"}</small>
              <strong>{displayStudentTitle(candidate.blueprint.title)}</strong>
              <small>{summary.finalized.revision.role_label} · {summary.technologies.join(", ")}</small></span>
          </label>)}
        </fieldset>}
        <header className="onboarding-intro">
          <h1 ref={heading} tabIndex={-1}>{displayStudentTitle(title)}</h1>
          <p>{summary.finalized.revision.role_label} · {summary.finalized.revision.domain_label}</p>
          {selected.selectable === false ? <p role="status">This project needs a concrete definition before it can be accepted. Choose or request an alternative.</p> : <span className="briefing-verified">
            <svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
              <circle cx="12" cy="12" r="10" /><path d="m9 12 2 2 4-4" />
            </svg>Verified project
          </span>}
        </header>
        <dl className="briefing-facts">
          <div><dt>Initial difficulty</dt><dd>{label(eligibility.initial_difficulty.toLowerCase())}</dd></div>
          <div><dt>Planned duration</dt><dd>{summary.sprints.reduce((days, sprint) => days + sprint.planned_days, 0)} days</dd></div>
          <div><dt>Sprints</dt><dd>{summary.sprints.length}</dd></div>
        </dl>
        <div className="briefing-alternative">
          {alternativePending && <p role="status"><span className="onboarding-spinner" aria-hidden="true" />Preparing your alternative project…</p>}
          {phase === "projectStatus" && <p role="status"><span className="onboarding-spinner" aria-hidden="true" />Checking your project status…</p>}
          {unavailable && <div><p role="alert">We couldn’t check the current project status.</p>
            <button type="button" className="onboarding-secondary" disabled={Boolean(phase)} onClick={onCheckProjects}>Check project status</button></div>}
          {!alternativePending && !unavailable && !confirmationUnresolved && original && (
            alternative?.status === "failed" ? <div><p role="alert">
              {alternative.failure_kind === "provider" ? "The AI service couldn’t complete the alternative. "
                : alternative.failure_kind === "interrupted" ? "Alternative generation was interrupted. "
                : alternative.failure_kind === "semantic" ? "The alternative didn’t pass project verification. "
                : alternative.failure_kind === "contract" ? "The alternative didn’t meet the project requirements. "
                : "We couldn’t prepare the alternative. "}
              Your original project is still available.</p>
              <button type="button" className="onboarding-secondary" disabled={locked || alternative.retryable === false}
                onClick={() => onAlternative(`/blueprints/${alternative.id}/retry`)}>Retry alternative blueprint</button></div>
              : !alternative && <div><p>You can request one alternative for this project.</p>
                <button type="button" className="onboarding-secondary" disabled={locked}
                  onClick={() => onAlternative(`/blueprints/${original.id}/alternative`)}>Request alternative project</button></div>
          )}
        </div>
        <BriefingContent key={selected.id} blueprint={selected.blueprint} technologies={summary.technologies} sprints={summary.sprints} />
        <Acceptance key={`${selected.id}:${locked}`} disabled={locked || selected.selectable === false} onAccept={() => onConfirm(selected.id)} />
      </>}
      {phase === "confirmation" && <p role="status" className="briefing-progress"><span className="onboarding-spinner" aria-hidden="true" />Confirming your project…</p>}
      {phase === "reconciliation" && <p role="status" className="briefing-progress"><span className="onboarding-spinner" aria-hidden="true" />Checking whether your internship started…</p>}
      {confirmationUnresolved && !phase && <section className="briefing-acceptance">
        <p role="alert">We could not confirm whether your internship started. Check its status before trying again.</p>
        <button type="button" className="onboarding-secondary" onClick={onCheckConfirmation}>Retry status check</button>
      </section>}
      {!phase && !confirmationUnresolved && children}
    </div>
  </OnboardingLayout>;
}

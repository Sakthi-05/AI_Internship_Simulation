import { useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import useInternshipPlan from "../hooks/useInternshipPlan";
import OnboardingLayout from "./OnboardingLayout";
import "./internship-preparation.css";

const expectations = [
  ["briefcase", "A personalised project", "A realistic project aligned with your technical profile."],
  ["sliders", "Adaptive practical tasks", "Task difficulty evolves with your demonstrated performance."],
  ["users", "Virtual workplace", "Interact with simulated colleagues and handle workplace responsibilities."],
  ["clipboard", "Continuous evaluation", "Receive technical feedback and structured sprint reviews."],
];

const icons = {
  check: <><circle cx="12" cy="12" r="10" /><path d="m9 12 2 2 4-4" /></>,
  briefcase: <><rect width="20" height="14" x="2" y="7" rx="2" /><path d="M16 21V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v16" /></>,
  sliders: <path d="M4 21v-7m0-4V3m8 18v-9m0-4V3m8 18v-5m0-4V3M2 14h4m4-6h4m4 8h4" />,
  users: <><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2m20 0v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75" /><circle cx="9" cy="7" r="4" /></>,
  clipboard: <><rect width="8" height="4" x="8" y="2" rx="1" /><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2m1 10 2 2 4-4" /></>,
};

function Icon({ name }) {
  return <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">{icons[name]}</svg>;
}

function PreparationSummary({ eligibility, onGenerate }) {
  const { summary, failed, reload } = useInternshipPlan(eligibility);
  const difficulty = eligibility.initial_difficulty;

  if (failed) return <section className="preparation-panel">
    <p role="alert">We couldn’t load your internship profile and plan. Reload the details to continue.</p>
    <button className="onboarding-secondary" type="button" onClick={reload}>Reload details</button>
  </section>;
  if (!summary) return <p role="status">Loading your internship profile and plan…</p>;
  const { finalized: { revision, skills }, sprints, technologies } = summary;
  const sprintDays = sprints.reduce((count, sprint) => count + sprint.planned_days, 0);
  const taskCount = sprints.reduce((count, sprint) => count + sprint.slots.length, 0);

  return <>
    <section className="preparation-panel" aria-labelledby="internship-profile">
      <h2 id="internship-profile">Your internship profile</h2>
      <dl className="preparation-profile">
        <div><dt>Selected domain</dt><dd>{revision.domain_label}</dd></div>
        <div><dt>Technical role</dt><dd>{revision.role_label}</dd></div>
        <div><dt>Confirmed technology stack</dt><dd>{technologies.join(", ")}</dd></div>
        <div><dt>Initial internship difficulty</dt><dd>{difficulty[0] + difficulty.slice(1).toLowerCase()}</dd></div>
      </dl>
      <h3>Approved technical skills</h3>
      <ul className="preparation-skills">{skills.map(skill => <li key={skill.id}>{skill.name}</li>)}</ul>
    </section>
    <section aria-labelledby="internship-structure">
      <h2 id="internship-structure">Internship structure</h2>
      <dl className="preparation-structure">
        {[[`${sprintDays} days`, "Planned duration"], [sprints.length, "Sprints"], [taskCount, "Core tasks"]].map(([value, label]) =>
          <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
      </dl>
    </section>
    <section aria-labelledby="internship-expectations">
      <h2 id="internship-expectations">What to expect</h2>
      <ul className="preparation-expectations">{expectations.map(([icon, title, description]) =>
        <li key={icon}><Icon name={icon} /><div><h3>{title}</h3><p>{description}</p></div></li>)}</ul>
    </section>
    <div className="preparation-actions">
      <p id="preparation-action-help">You can review your generated project before accepting it. Your internship will not start until you confirm the project.</p>
      <button type="button" className="onboarding-primary" aria-describedby="preparation-action-help" onClick={onGenerate}>Generate internship project</button>
    </div>
  </>;
}

export default function InternshipPreparation({ eligibility, candidate, busy, loading, blocked, unavailable, uncertain, onCheck, onGenerate, onRetry, children }) {
  const heading = useRef(null);
  const state = loading ? "setup" : busy || (!unavailable && candidate?.status === "generating") ? "generating"
    : uncertain || unavailable ? "unresolved" : candidate?.status === "failed" ? "failed" : "setup";
  useEffect(() => { if (state !== "setup") heading.current?.focus(); }, [state]);

  return <OnboardingLayout projectPreparation prerequisitesComplete={Boolean(eligibility)}>
    <div className="internship-preparation">
      <header className="onboarding-intro">
        <p className="onboarding-step-label">Internship preparation</p>
        <h1 tabIndex={-1} ref={heading}>{{
          generating: "Preparing your internship project", failed: "Unable to prepare your project",
          unresolved: "Check your project status", setup: "Your internship awaits",
        }[state]}</h1>
        {state === "setup" && <p>Generate a personalised internship project based on your technical profile, career goal and assessment performance.</p>}
      </header>
      {state === "generating" && <div className="preparation-panel preparation-status" role="status">
        <span className="onboarding-spinner" aria-hidden="true" />
        <div><p>Your project is being personalised and verified against your technical profile and internship requirements.</p>
          {eligibility && candidate?.status === "generating" && <p>Your internship has not started yet.</p>}</div>
      </div>}
      {state === "failed" && <div className="preparation-panel">
        <p role="alert">We couldn’t complete project preparation. Your technical profile and assessment results are safe.</p>
        <button type="button" className="onboarding-secondary" onClick={() => onRetry(candidate.id)}>Retry blueprint</button>
      </div>}
      {state === "unresolved" && <div className="preparation-panel">
        <p role="alert">{uncertain ? "The request was interrupted. Check for your saved project before trying again."
          : "We couldn’t check your internship setup. Try checking again."}</p>
        <button type="button" className="onboarding-secondary" onClick={onCheck}>Check project status</button>
      </div>}
      {state === "setup" && (loading ? <p role="status">Checking internship eligibility…</p>
        : eligibility ? <>
          <section className="preparation-ready" aria-labelledby="preparation-ready-title">
            <Icon name="check" /><div><h2 id="preparation-ready-title">You are ready to begin</h2>
              <p>You have completed all the prerequisites for your internship.</p></div>
          </section>
          <PreparationSummary key={eligibility.skill_snapshot_id} eligibility={eligibility} onGenerate={onGenerate} />
        </> : <div className="preparation-panel">
          <p role="status">{blocked === "ACTIVE_INTERNSHIP" ? "Resume your internship from your current setup."
            : "Complete your technical profile and baseline assessment before preparing a project."}</p>
          <Link to="/" className="onboarding-secondary preparation-link">Return to internship setup</Link>
        </div>)}
      {state === "setup" && !loading && children}
    </div>
  </OnboardingLayout>;
}

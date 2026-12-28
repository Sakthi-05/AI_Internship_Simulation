import { displayStudentTitle, isDemoAccount } from "../lib/demoPresentation";
import { useAuth } from "../context/AuthContext";
import { onboardingSteps } from "../lib/onboarding";
import "./onboarding.css";

const internshipSteps = [
  { title: "Student onboarding" }, { title: "Baseline assessment" },
  { title: "Project briefing" }, { title: "Internship" },
];

export default function OnboardingLayout({ configuration, activeStep, baselineIntroduction = false, baselineCompleted = false,
  examination = false, projectPreparation = false, prerequisitesComplete = false, children }) {
  const { auth, logout } = useAuth();
  const stage = onboardingSteps.findIndex(step => step.actions.includes(configuration?.next_action));
  const internshipProgress = baselineIntroduction || baselineCompleted || projectPreparation;
  const steps = internshipProgress ? internshipSteps : onboardingSteps;
  const current = projectPreparation ? (prerequisitesComplete ? 2 : -1) : baselineCompleted ? -1 : baselineIntroduction ? 1 : activeStep;
  const completed = projectPreparation ? (prerequisitesComplete ? 2 : 0) : baselineCompleted ? 2 : baselineIntroduction ? 1 : configuration?.next_action === "prepare_baseline"
    ? onboardingSteps.length
    : configuration?.goal_approved ? Math.max(1, stage) : 0;

  return (
    <div className="onboarding" data-examination={examination || undefined}>
      <header className="onboarding-header">
        <div className="student-brand"><span className="onboarding-brand">AI Internship Simulator</span>
          {isDemoAccount(auth) && <span className="student-demo-badge">Demo Account</span>}</div>
        <div className="onboarding-account">
          {auth.fullName && <span>{displayStudentTitle(auth.fullName)}</span>}
          <button type="button" onClick={logout}>Sign out</button>
        </div>
      </header>
      <div className={`onboarding-body${baselineIntroduction ? " onboarding-baseline" : ""}`}>
        <aside className="onboarding-progress" aria-label="Internship setup progress">
          <h2>{internshipProgress ? "Internship progress" : "Internship setup"}</h2>
          {!internshipProgress && <p className="onboarding-progress-description">Configure your experience.</p>}
          <ol className="onboarding-steps">
            {steps.map(({ title }, index) => {
              const active = index === current;
              const done = index < completed;
              return (
                <li key={title} aria-current={active ? "step" : undefined} data-complete={done}>
                  <span className="onboarding-step-number" aria-hidden="true">
                    {done && !active ? <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
                      strokeLinecap="round" strokeLinejoin="round"><path d="m5 12 4 4L19 6" /></svg> : index + 1}
                  </span>
                  <span>{title}<span className="sr-only">{active ? ", current" : done ? ", completed" : ", pending"}</span></span>
                </li>
              );
            })}
          </ol>
          {!internshipProgress && <div className="onboarding-progress-count">
            <span>{completed} of 4 completed</span>
            <progress aria-label="Completed onboarding steps" value={completed} max={4} />
          </div>}
        </aside>
        <main className="onboarding-main">{children}</main>
      </div>
    </div>
  );
}

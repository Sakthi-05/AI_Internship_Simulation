import { useCallback, useEffect, useState } from "react";
import { Link, Navigate, useLocation } from "react-router-dom";
import { apiClient } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useSimulation } from "../context/SimulationContext";
import { pickResumableSimulation, toSimulationContext } from "../hooks/useSimulationApi";
import AmbientBackground from "../components/AmbientBackground";
import Authentication from "../components/Authentication";
import { BaselineAssessment } from "../components/BaselineAssessment";
import SavedBaselineResults from "../components/BaselineResults";
import OnboardingLayout from "../components/OnboardingLayout";
import StudentProfile from "../components/StudentProfile";
import DomainStack from "../components/DomainStack";
import SkillRatings from "../components/SkillRatings";
import ReviewProfile from "../components/ReviewProfile";
import { configurationPath, studentPath, onboardingSteps, confirmedRatingDraft, isRatingStage, ratingScope } from "../lib/onboarding";

function StudentOnboarding({ auth }) {
  const explicitResultId = new URLSearchParams(useLocation().search).get("baselineResult");
  const { setSimulation } = useSimulation();
  const [configuration, setConfiguration] = useState(null);
  const [profile, setProfile] = useState(null);
  const [resume, setResume] = useState(null);
  const [error, setError] = useState("");
  const [request, setRequest] = useState(0);
  const [editing, setEditing] = useState(false);
  const [reviewingStack, setReviewingStack] = useState(false);
  const [reviewingRatings, setReviewingRatings] = useState(false);
  const [returnToReview, setReturnToReview] = useState(false);
  const [ratingNotice, setRatingNotice] = useState("");
  const [examRevision, setExamRevision] = useState(null);
  const [showingResults, setShowingResults] = useState(false);
  const [email, setEmail] = useState(auth.email);

  useEffect(() => {
    const controller = new AbortController();
    const options = { signal: controller.signal };
    async function load() {
      const { data } = await apiClient.get(configurationPath, options);
      if (controller.signal.aborted) return;
      if (data.next_action === "resume_internship") {
        const { data: current } = await apiClient.get("/api/internships-v2/current", options);
        if (controller.signal.aborted) return;
        if (current) {
          setResume("/internships?workspace=" + encodeURIComponent(current.id));
        } else {
          const { data: simulations } = await apiClient.get("/api/simulations/mine", options);
          if (controller.signal.aborted) return;
          const legacy = pickResumableSimulation(simulations);
          if (!legacy) throw new Error("No resumable internship was returned. Reload your setup to check again.");
          setSimulation(toSimulationContext(legacy, auth.studentId));
          setResume("/simulation");
        }
      } else if (data.next_action === "validate_career_goal") {
        const [{ data: personal }, account] = await Promise.all([
          apiClient.get(studentPath, options), auth.email ? null : apiClient.get("/api/auth/me", options),
        ]);
        if (controller.signal.aborted) return;
        setProfile(personal);
        if (account) setEmail(account.data.email);
      }
      setConfiguration(data);
    }
    load().catch(failure => {
      if (!controller.signal.aborted) setError(failure.message);
    });
    return () => controller.abort();
  }, [auth.email, auth.studentId, request, setSimulation]);

  async function editProfile() {
    setError("");
    setEditing(true);
    setProfile(null);
    try {
      const [personal, account] = await Promise.all([
        apiClient.get(studentPath), email ? null : apiClient.get("/api/auth/me"),
      ]);
      setProfile(personal.data);
      if (account) setEmail(account.data.email);
    } catch (failure) {
      setEditing(false);
      setError(failure.message);
    }
  }

  function retry() {
    setError("");
    if (configuration && configuration.next_action !== "resume_internship") editProfile();
    else setRequest(value => value + 1);
  }

  function onAdvance(next, saved) {
    setConfiguration(next);
    setProfile(saved);
    setEditing(false);
    setReviewingStack(false);
    setReviewingRatings(false);
    if (next.next_action === "resume_internship") setRequest(value => value + 1);
  }

  function updateStackConfiguration(next, { advance = false } = {}) {
    setConfiguration(next);
    if (advance) {
      setReviewingStack(false);
      setReviewingRatings(isRatingStage(next.next_action) && !(returnToReview && next.next_action === "finalize_profile"));
      setRatingNotice("");
      setReturnToReview(false);
    }
    if (["resume_internship", "validate_career_goal"].includes(next.next_action)) {
      setConfiguration(null);
      setRequest(value => value + 1);
    }
  }

  const updateReviewConfiguration = useCallback(next => {
    setReviewingStack(false);
    setReviewingRatings(next.next_action === "rate_skills");
    if (["resume_internship", "validate_career_goal"].includes(next.next_action)) {
      setConfiguration(null);
      setRequest(value => value + 1);
    } else {
      setConfiguration(next);
    }
  }, []);

  if (resume) return <Navigate to={resume} replace />;
  const resultId = explicitResultId || configuration?.pending_baseline_result_id;
  const savedResult = Boolean(resultId && configuration?.finalized?.revision
    && configuration.next_action === "check_internship_eligibility" && !editing);
  if (configuration?.next_action === "check_internship_eligibility" && !editing && !savedResult) return <Navigate to="/internships" replace />;

  const action = configuration?.next_action;
  const stage = onboardingSteps.findIndex(step => step.actions.includes(action));
  const ratingDraft = confirmedRatingDraft(configuration);
  const showProfile = editing || stage === 0;
  const showStack = stage === 1 || (isRatingStage(action) && (reviewingStack || !ratingDraft));
  const showRatings = ratingDraft && (action === "rate_skills" || reviewingRatings);
  const baseline = action === "prepare_baseline" && !editing;
  let content;
  if (error) {
    content = <div className="onboarding-entry-message">
      <p role="alert">{error}</p>
      <button className="onboarding-secondary" onClick={retry}>Try again</button>
    </div>;
  } else if (!configuration || action === "resume_internship" || (showProfile && !profile)) {
    content = <p className="onboarding-entry-message" role="status">Loading internship setup…</p>;
  } else if (showProfile) {
    content = <StudentProfile profile={profile} configuration={configuration} email={email} onAdvance={onAdvance}
      onCancel={editing ? () => { setEditing(false); setRequest(value => value + 1); } : undefined} />;
  } else if (showStack) {
    content = <>
      {ratingNotice && <p className="onboarding-entry-message" role="status">{ratingNotice}</p>}
      <DomainStack configuration={configuration} onConfiguration={updateStackConfiguration} onBack={editProfile} />
    </>;
  } else if (showRatings) {
    content = <SkillRatings key={ratingScope(ratingDraft)} configuration={configuration} draft={ratingDraft}
      notice={ratingNotice} onBack={() => { setRatingNotice(""); setReturnToReview(false); setReviewingStack(true); }}
      onConfiguration={(next, options) => {
        const nextDraft = confirmedRatingDraft(next);
        updateStackConfiguration(next);
        setRatingNotice(ratingScope(nextDraft) !== ratingScope(ratingDraft) ? options?.notice ?? "" : "");
        if (options?.complete) setReviewingRatings(false);
        else if (nextDraft) setReviewingRatings(true);
      }} />;
  } else if (savedResult) {
    content = <SavedBaselineResults key={resultId} id={resultId} finalized={configuration.finalized} />;
  } else if (baseline && configuration.finalized?.revision) {
    content = <BaselineAssessment key={configuration.finalized.revision.id} finalized={configuration.finalized}
      onExamChange={setExamRevision} onResultsChange={setShowingResults} onConfiguration={updateReviewConfiguration} />;
  } else if (action === "finalize_profile") {
    content = <ReviewProfile
      onEditProfile={editProfile}
      onEditStack={() => { setReturnToReview(true); setReviewingStack(true); }}
      onEditRatings={() => setReviewingRatings(true)}
      onConfiguration={updateReviewConfiguration} />;
  } else {
    content = <div className="onboarding-entry-message">
      <p role="alert">Your next step could not be loaded.</p>
      <button className="onboarding-secondary" onClick={() => { setConfiguration(null); setRequest(value => value + 1); }}>Reload setup</button>
    </div>;
  }

  return <OnboardingLayout configuration={configuration}
    examination={baseline && examRevision === configuration.finalized?.revision.id}
    baselineCompleted={savedResult || (baseline && showingResults)}
    baselineIntroduction={baseline && Boolean(configuration.finalized?.revision) && examRevision !== configuration.finalized.revision.id}
    activeStep={showProfile ? 0 : showStack ? 1 : showRatings ? 2 : stage}>{content}</OnboardingLayout>;
}

export default function Onboarding() {
  const { auth, logout } = useAuth();
  const { pathname } = useLocation();

  if (!auth) return <Authentication />;
  if (pathname !== "/") return <Navigate to="/" replace />;
  if (!["admin", "administrator"].includes(auth.role)) return <StudentOnboarding key={auth.studentId} auth={auth} />;

  return <main className="relative min-h-screen p-4 text-text sm:p-8">
    <AmbientBackground />
    <section className="card mx-auto max-w-lg space-y-3 p-5">
      <Link className="btn-primary" to="/admin">Open administration</Link>
      <button className="btn-secondary" onClick={logout}>Sign out</button>
    </section>
  </main>;
}

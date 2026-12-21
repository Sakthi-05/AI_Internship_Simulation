import { useEffect, useRef, useState } from "react";
import { apiClient } from "../api/client";
import { configurationPath, confirmedRatingDraft, skillGroups, studentPath } from "../lib/onboarding";

const changed = "Your saved information changed. Review the refreshed details and confirm again.";
// The baseline status API has no public plan metadata before preparation.
const baselineOverview = { questions: 24, minutes: 30 };
const profileFields = ["full_name", "college", "degree", "year_of_study", "career_goal"];
const names = id => id.split("_").map(word => word.charAt(0).toUpperCase() + word.slice(1)).join(" ");

function canFinalize(configuration) {
  const draft = confirmedRatingDraft(configuration);
  const scale = new Set(configuration.rating_scale?.map(item => item.value));
  return configuration.next_action === "finalize_profile" && configuration.goal_approved
    && configuration.career_goal_review?.status === "approved" && !configuration.active_internship
    && draft?.skills.every(({ id }) => {
      const rating = draft.ratings?.[id];
      return Number.isInteger(rating) && rating >= 1 && rating <= 5 && scale.has(rating);
    });
}

async function savedReview(configuration, options) {
  const [{ data: personal }, { data: account }] = await Promise.all([
    apiClient.get(studentPath, options), apiClient.get("/api/auth/me", options),
  ]);
  const profile = Object.fromEntries(profileFields.map(field => [field, personal[field]]));
  return { configuration, profile, email: account.email };
}

function reviewIdentity({ configuration, profile, email }) {
  const { draft } = configuration;
  return JSON.stringify([draft.revision_id, draft.candidate_id, draft.validation_id, draft.expected_version,
    draft.skills.map(({ id }) => [id, draft.ratings[id]]), profile, email]);
}

function ReviewSection({ id, title, onEdit, children }) {
  return <section className="review-panel" aria-labelledby={id}>
    <header className="review-panel-header">
      <h2 id={id}>{title}</h2>
      <button type="button" className="onboarding-secondary" aria-label={`Edit ${title.toLowerCase()}`} onClick={onEdit}>Edit</button>
    </header>
    {children}
  </section>;
}

export default function ReviewProfile({ onEditProfile, onEditStack, onEditRatings, onConfiguration }) {
  const [snapshot, setSnapshot] = useState(null);
  const [catalogue, setCatalogue] = useState(null);
  const [confirmed, setConfirmed] = useState(false);
  const [request, setRequest] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [published, setPublished] = useState(false);
  const pending = useRef(null);
  const heading = useRef(null);

  useEffect(() => {
    heading.current?.focus();
    const controller = new AbortController();
    const options = { signal: controller.signal };
    apiClient.get("/api/technical-catalogue", options)
      .then(({ data }) => { if (!controller.signal.aborted) setCatalogue(data); }).catch(() => {});
    async function load() {
      const { data } = await apiClient.get(configurationPath, options);
      if (controller.signal.aborted) return;
      if (data.next_action !== "finalize_profile") {
        onConfiguration(data);
        return;
      }
      const current = await savedReview(data, options);
      if (!controller.signal.aborted) {
        setSnapshot(current);
        onConfiguration(data);
      }
    }
    load().catch(failure => { if (!controller.signal.aborted) setError(failure.message); });
    return () => { controller.abort(); pending.current?.abort(); };
  }, [onConfiguration, request]);

  async function finalize(event) {
    event.preventDefault();
    if (pending.current || (!published && (!confirmed || !canFinalize(snapshot.configuration)))) return;
    const controller = new AbortController();
    pending.current = controller;
    const options = { signal: controller.signal };
    const { draft } = snapshot.configuration;
    const fetchConfiguration = async () => (await apiClient.get(configurationPath, options)).data;
    const token = { candidate_id: draft.candidate_id, validation_id: draft.validation_id, expected_version: draft.expected_version };
    setBusy(true);
    setError("");
    function proceed(next) {
      if (controller.signal.aborted) return;
      if (next.next_action === "resume_internship" || (["prepare_baseline", "check_internship_eligibility"].includes(next.next_action)
        && next.finalized?.revision.status === "finalized" && next.finalized?.revision.id === draft.revision_id
        && next.finalized?.candidate_id === token.candidate_id && next.finalized?.validation_id === token.validation_id)) {
        onConfiguration(next);
      } else {
        setError("Your profile was submitted, but its next step could not be verified. Refresh your setup to check again.");
      }
    }
    async function refreshReview(next, message = changed) {
      if (controller.signal.aborted) return;
      setConfirmed(false);
      if (next.next_action !== "finalize_profile") {
        onConfiguration(next);
        return;
      }
      const current = await savedReview(next, options);
      if (!controller.signal.aborted) {
        setSnapshot(current);
        onConfiguration(next);
        setError(message);
      }
    }
    try {
      const next = await fetchConfiguration();
      if (controller.signal.aborted) return;
      if (published) { proceed(next); return; }
      if (next.next_action !== "finalize_profile") { await refreshReview(next); return; }
      const current = await savedReview(next, options);
      if (controller.signal.aborted) return;
      if (!canFinalize(next) || reviewIdentity(current) !== reviewIdentity(snapshot)) {
        setConfirmed(false);
        setSnapshot(current);
        onConfiguration(next);
        setError(changed);
        return;
      }
      await apiClient.post(configurationPath + "/finalize", token, options);
      if (controller.signal.aborted) return;
      setPublished(true);
      proceed(await fetchConfiguration());
    } catch (failure) {
      if (controller.signal.aborted) return;
      if (failure.status === 409) {
        setConfirmed(false);
        const message = ["ACTIVE_BASELINE", "ACTIVE_INTERNSHIP", "RATINGS_REQUIRED"].includes(failure.code)
          ? failure.message : changed;
        try { await refreshReview(await fetchConfiguration(), message); }
        catch { if (!controller.signal.aborted) setError("Your setup may have changed. Refresh your review and try again."); }
      } else {
        setError(failure.status === 422 ? failure.detail?.message ?? "Your saved configuration could not be finalised."
          : "Your setup could not be confirmed or refreshed. Your saved information is still available. Try again.");
      }
    } finally {
      if (!controller.signal.aborted) {
        setBusy(false);
        pending.current = null;
      }
    }
  }

  const config = snapshot?.configuration;
  const draft = config?.draft;
  const profile = snapshot?.profile;
  const eligible = config && canFinalize(config);
  const rated = draft?.skills?.filter(({ id }) => Number.isInteger(draft.ratings?.[id])
    && draft.ratings[id] >= 1 && draft.ratings[id] <= 5).length;

  return <section aria-labelledby="review-heading">
    <header className="onboarding-intro">
      <p className="onboarding-step-label">Step 04 of 04</p>
      <h1 id="review-heading" tabIndex={-1} ref={heading}>Review your profile</h1>
      <p>Review your information before completing your internship setup.</p>
    </header>
    {!snapshot ? error ? <div>
      <p className="onboarding-error" role="alert">{error}</p>
      <button type="button" className="onboarding-secondary" onClick={() => { setError(""); setRequest(value => value + 1); }}>Try again</button>
    </div> : <p role="status">Loading your saved profile…</p> : <>
      {!eligible && <p className="onboarding-error" role="alert">Your setup is incomplete. Review the saved profile, stack and ratings before continuing.</p>}
      <form onSubmit={finalize} aria-busy={busy}>
        <fieldset className="review-fields" disabled={busy || published}>
          <legend className="sr-only">Review your saved information</legend>
          <div className="review-overview">
            <ReviewSection id="review-student" title="Student profile" onEdit={onEditProfile}>
              <dl className="review-details">
                {[
                  ["Full name", profile.full_name], ["Registered email", snapshot.email], ["College", profile.college],
                  ["Degree", profile.degree], ["Year of study", profile.year_of_study],
                ].filter(([, value]) => value != null && value !== "").map(([label, value]) =>
                  <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
                <div><dt>Career goal {config.goal_approved && config.career_goal_review?.status === "approved"
                  && <span className="review-validated">Validated</span>}</dt><dd>{profile.career_goal}</dd></div>
              </dl>
            </ReviewSection>
            <ReviewSection id="review-stack" title="Domain & technology stack" onEdit={onEditStack}>
              {draft?.confirmed && !config.draft_stale && <>
                <dl className="review-details">
                  <div><dt>Selected domain</dt><dd>{catalogue?.domains.find(item => item.id === draft.domain_id)?.name ?? names(draft.domain_id)}</dd></div>
                  <div><dt>Internship role</dt><dd>{catalogue?.roles.find(item => item.id === draft.role_id)?.name ?? names(draft.role_id)}</dd></div>
                  <div><dt>Confirmed stack</dt><dd>{draft.feedback}</dd></div>
                </dl>
                <ul className="stack-technologies" aria-label="Approved technologies">
                  {[...new Map(draft.technologies.map(item => [item.technology_id, item.technology_label]))]
                    .map(([id, label]) => <li key={id}>{label}</li>)}
                </ul>
              </>}
            </ReviewSection>
          </div>
          <ReviewSection id="review-ratings" title="Skill ratings" onEdit={onEditRatings}>
            <p className="review-muted">Self-reported proficiency · {rated ?? 0} of {draft?.skills?.length ?? 0} skills rated</p>
            {draft?.confirmed && !config.draft_stale && skillGroups.map(([importance, group]) => {
              const skills = draft.skills.filter(skill => skill.importance === importance);
              return skills.length > 0 && <div className="review-ratings-group" key={importance}>
                <h3>{group}</h3>
                <ul>{skills.map(skill => {
                  const rating = draft.ratings?.[skill.id];
                  const label = config.rating_scale.find(level => level.value === rating)?.label;
                  return <li key={skill.id}><span>{skill.name}</span>
                    <span>{label ? `${rating} / 5 · ${label}` : "Not rated"}</span></li>;
                })}</ul>
              </div>;
            })}
          </ReviewSection>
          <section className="review-next" aria-labelledby="review-next">
            <h2 id="review-next">What happens next?</h2>
            <p>Complete a baseline assessment to determine your starting internship difficulty.</p>
            <p><strong>{baselineOverview.questions} questions · {baselineOverview.minutes} minutes</strong></p>
            <p>The assessment covers your approved technical skills. The timer begins only when you start the assessment.</p>
          </section>
          <label className="stack-check review-confirmation">
            <input type="checkbox" checked={confirmed} onChange={event => setConfirmed(event.target.checked)} disabled={!eligible} />
            <span>I have reviewed my information and confirm that my selected technology stack and skill ratings are accurate.</span>
          </label>
        </fieldset>
        {error && <p className="onboarding-error" role="alert">{error}</p>}
        <div className="onboarding-submit-row stack-navigation">
          <button type="button" className="onboarding-secondary" disabled={busy || published} onClick={onEditRatings}>Back</button>
          <button type="submit" className="onboarding-primary" disabled={busy || (!published && (!eligible || !confirmed))}>
            {busy ? "Confirming profile..." : published ? "Refresh setup" : "Confirm & continue"}
          </button>
        </div>
      </form>
    </>}
  </section>;
}

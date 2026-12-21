import { useEffect, useRef, useState } from "react";
import { apiClient } from "../api/client";
import { configurationPath, confirmedRatingDraft, ratingScope, skillGroups } from "../lib/onboarding";

const changed = "Your saved setup changed. Review the current configuration before submitting again.";
const valid = value => Number.isInteger(value) && value >= 1 && value <= 5;
const readable = id => id.split("_").map(word => word[0]?.toUpperCase() + word.slice(1)).join(" ");
const scaleDescriptions = {
  1: "Little or no experience.",
  2: "Understand fundamental concepts.",
  3: "Can complete common tasks independently.",
  4: "Can handle complex implementations.",
  5: "Strong independent problem-solving ability.",
};

function RatingRow({ skill, scale, value, onChange }) {
  return <div className="rating-skill">
    <span id={`rating-name-${skill.id}`} className="rating-skill-name">{skill.name}</span>
    <div className="rating-options" role="radiogroup" aria-labelledby={`rating-name-${skill.id}`}>
      {scale.map(level => <label className="rating-option" key={level.value}>
        <input className="sr-only" type="radio" name={`rating-${skill.id}`} value={level.value}
          checked={value === level.value} onChange={() => onChange(skill.id, level.value)}
          aria-label={`${level.value} — ${level.label}`} />
        <span aria-hidden="true">{level.value}</span>
      </label>)}
    </div>
    <span className="rating-label">{scale.find(level => level.value === value)?.label ?? "Not rated"}</span>
  </div>;
}

export default function SkillRatings({ configuration, draft, notice, onBack, onConfiguration }) {
  const [selection, setSelection] = useState({});
  const [catalogue, setCatalogue] = useState(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [needsRefresh, setNeedsRefresh] = useState(false);
  const pending = useRef(null);
  const title = useRef(null);
  const scale = configuration.rating_scale ?? [];
  const rated = draft.skills.flatMap(({ id }) => {
    const rating = selection[id] ?? draft.ratings?.[id];
    return valid(rating) ? [{ skill_id: id, rating }] : [];
  });
  const remaining = draft.skills.length - rated.length;
  const scaleReady = scale.length === 5 && new Set(scale.map(level => level.value)).size === 5
    && scale.every(level => valid(level.value));

  useEffect(() => {
    title.current?.focus();
    const controller = new AbortController();
    apiClient.get("/api/technical-catalogue", { signal: controller.signal })
      .then(({ data }) => { if (!controller.signal.aborted) setCatalogue(data); })
      .catch(() => {}); // Domain and role IDs remain available in the confirmed draft.
    return () => { controller.abort(); pending.current?.abort(); };
  }, []);

  async function submit(event) {
    event.preventDefault();
    if (pending.current || (!needsRefresh && (remaining || !scaleReady))) return;
    const controller = new AbortController();
    pending.current = controller;
    const options = { signal: controller.signal };
    const load = async () => (await apiClient.get(configurationPath, options)).data;

    function changedConfiguration(next) {
      if (controller.signal.aborted) return;
      setError(changed);
      setNeedsRefresh(false);
      onConfiguration(next, { notice: changed });
    }

    function advance(next) {
      if (controller.signal.aborted) return;
      const saved = confirmedRatingDraft(next);
      if (ratingScope(saved) !== ratingScope(draft)) {
        changedConfiguration(next);
      } else if (next.next_action === "finalize_profile"
        && rated.every(({ skill_id, rating }) => saved.ratings?.[skill_id] === rating)) {
        onConfiguration(next, { complete: true });
      } else {
        changedConfiguration(next);
      }
    }

    setBusy(needsRefresh ? "Refreshing setup…" : "Saving ratings…");
    setError("");
    try {
      const current = await load();
      if (controller.signal.aborted) return;
      if (needsRefresh) {
        advance(current);
        return;
      }
      const currentDraft = confirmedRatingDraft(current);
      if (ratingScope(currentDraft) !== ratingScope(draft) || currentDraft?.expected_version !== draft.expected_version) {
        changedConfiguration(current);
        return;
      }
      await apiClient.put(configurationPath + "/ratings", {
        candidate_id: draft.candidate_id, validation_id: draft.validation_id,
        expected_version: draft.expected_version, ratings: rated,
      }, options);
      if (controller.signal.aborted) return;
      setNeedsRefresh(true);
      advance(await load());
    } catch (failure) {
      if (controller.signal.aborted) return;
      if (failure.status === 409) {
        try {
          changedConfiguration(await load());
        } catch {
          if (!controller.signal.aborted) setError("Your setup may have changed. Reload the current configuration before saving again.");
        }
      } else {
        setError(failure.status === 422 ? "Rate each approved skill once using a whole number from 1 to 5."
          : "The request could not be completed. Your selections are still here. Try again.");
      }
    } finally {
      if (!controller.signal.aborted) {
        setBusy("");
        pending.current = null;
      }
    }
  }

  const domain = catalogue?.domains.find(item => item.id === draft.domain_id)?.name ?? readable(draft.domain_id);
  const role = catalogue?.roles.find(item => item.id === draft.role_id)?.name ?? readable(draft.role_id);

  return <section aria-labelledby="rating-heading">
    <header className="onboarding-intro">
      <p className="onboarding-step-label">Step 03 of 04</p>
      <h1 id="rating-heading" tabIndex={-1} ref={title}>Rate your technical skills</h1>
      <p>Tell us how comfortable you are with each skill in your selected technology stack.</p>
    </header>
    {notice && <p className="onboarding-entry-message" role="status">{notice}</p>}

    <dl className="rating-summary">
      <div><dt>Selected technology stack</dt><dd>{draft.technologies.map(item => item.technology_label).join(", ")}</dd></div>
      <div><dt>Domain</dt><dd>{domain}</dd></div>
      <div><dt>Internship role</dt><dd>{role}</dd></div>
    </dl>

    <section className="rating-reference" aria-labelledby="rating-scale">
      <h2 id="rating-scale">Proficiency scale</h2>
      <p>Your ratings help personalise your baseline assessment. Rate yourself based on your current knowledge.</p>
      {scaleReady ? <dl>{scale.map(level => <div key={level.value}>
        <dt>{level.value} — {level.label}</dt><dd>{scaleDescriptions[level.value]}</dd>
      </div>)}</dl> : <p role="alert">The proficiency scale could not be loaded. Reload your setup to try again.</p>}
    </section>

    <form onSubmit={submit} aria-busy={Boolean(busy)}>
      <div className="rating-progress">
        <label htmlFor="rating-progress" aria-live="polite">Rating progress — {rated.length} of {draft.skills.length} skills</label>
        <progress id="rating-progress" value={rated.length} max={draft.skills.length} />
      </div>
      <fieldset className="rating-fieldset" disabled={Boolean(busy) || needsRefresh}>
        <legend className="sr-only">Approved skills</legend>
        {skillGroups.map(([importance, group]) => {
          const skills = draft.skills.filter(skill => skill.importance === importance);
          return skills.length > 0 && <section key={importance} className="rating-group" aria-labelledby={`rating-${importance}`}>
            <h2 id={`rating-${importance}`}>{group}</h2>
            {skills.map(skill => <RatingRow key={skill.id} skill={skill} scale={scale}
              value={selection[skill.id] ?? draft.ratings?.[skill.id]}
              onChange={(id, value) => setSelection(previous => ({ ...previous, [id]: value }))} />)}
          </section>;
        })}
      </fieldset>
      {error && <p className="onboarding-error rating-error" role="alert">{error}</p>}
      <div className="rating-footer">
        <p role="status">{remaining ? `${remaining} ${remaining === 1 ? "skill" : "skills"} left to rate.` : "All skills have been rated."}</p>
        <div className="rating-actions">
          <button type="button" className="onboarding-secondary" disabled={Boolean(busy)} onClick={onBack}>Back to stack</button>
          <button type="submit" className="onboarding-primary" disabled={Boolean(busy) || (!needsRefresh && (remaining > 0 || !scaleReady))}>
            {busy || (needsRefresh ? "Refresh setup" : "Save & continue")}
          </button>
        </div>
      </div>
    </form>
  </section>;
}

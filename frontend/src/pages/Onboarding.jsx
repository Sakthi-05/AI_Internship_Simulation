import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { apiClient } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useSimulation } from "../context/SimulationContext";
import { pickResumableSimulation, toSimulationContext, useSimulationList } from "../hooks/useSimulationApi";
import AmbientBackground from "../components/AmbientBackground";
import { BaselineAssessment } from "../components/BaselineAssessment";
import { confirmationFor, parseTechnologyChoices, profilePath, ratingValue, studentPath } from "../lib/phaseOne";

const personalFields = [
  ["full_name", "Full name"], ["college", "College"], ["degree", "Degree"],
  ["year_of_study", "Year of study"], ["domain", "Industry interest"], ["career_goal", "Career goal"],
];
const ratingLabels = [
  "Unwilling to use", "Willing to learn, no prior knowledge", "Basic theoretical knowledge",
  "Basic implementation ability", "Independent working ability", "High confidence and proficiency",
];

function AccountForm() {
  const { login, register } = useAuth();
  const [registering, setRegistering] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(event) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      if (registering) await register({ email: form.get("email"), password: form.get("password"), fullName: form.get("name") });
      else await login(form.get("email"), form.get("password"));
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }
  return <section className="card mx-auto max-w-lg space-y-4 p-6">
    <h1 className="text-2xl font-bold">{registering ? "Create your student account" : "Sign in"}</h1>
    {error && <p role="alert">{error}</p>}
    <form className="space-y-4" onSubmit={submit}>
      {registering && <label className="block">Full name<input className="input mt-1 w-full" name="name" required autoComplete="name" /></label>}
      <label className="block">Email<input className="input mt-1 w-full" type="email" name="email" required autoComplete="email" /></label>
      <label className="block">Password<input className="input mt-1 w-full" type="password" name="password" required
        autoComplete={registering ? "new-password" : "current-password"} /></label>
      <button className="btn-primary" disabled={busy}>{busy ? "Please wait…" : registering ? "Register" : "Sign in"}</button>
    </form>
    <button type="button" className="btn-secondary" disabled={busy} onClick={() => { setRegistering(!registering); setError(""); }}>
      {registering ? "Use an existing account" : "Create an account"}
    </button>
  </section>;
}

function RatingSelect({ label, id, value, onChange }) {
  return <label className="flex flex-wrap items-center justify-between gap-2">
    <span>{label}</span>
    <select className="input min-w-44" name={id} value={value ?? ""} onChange={onChange}>
      <option value="">Unrated</option>
      {ratingLabels.map((meaning, index) => <option key={index} value={index}>{index} — {meaning}</option>)}
    </select>
  </label>;
}

function RatingForm({ entries, ratings, onSave, button, busy }) {
  const groups = entries.reduce((result, item) => {
    (result[item.group || ""] ||= []).push(item);
    return result;
  }, {});
  return <form className="space-y-3" onSubmit={event => {
    event.preventDefault();
    const values = Object.fromEntries(Array.from(new FormData(event.currentTarget), ([id, value]) => [id, ratingValue(value)]));
    onSave(values);
  }}>
    <p>0 means unwilling to use. 1 means willing to learn without prior knowledge.</p>
    {Object.entries(groups).map(([group, items]) => (
      <fieldset key={group} className="space-y-2">
        {group && <legend className="mb-2 font-bold capitalize">{group.replaceAll("_", " ")}</legend>}
        {items.map(item => <RatingRow key={item.id} entry={item} saved={ratings[item.id]} />)}
      </fieldset>
    ))}
    <button className="btn-primary" disabled={busy}>{button}</button>
  </form>;
}

function RatingRow({ entry, saved }) {
  const [value, setValue] = useState(saved);
  useEffect(() => setValue(saved), [saved]);
  return <div className="card space-y-1 p-3">
    <RatingSelect label={entry.name} id={entry.id} value={value} onChange={event => setValue(event.target.value)} />
    {entry.description && <p className="text-sm text-text-muted">{entry.description}</p>}
    {entry.dependencies?.length > 0 && <p className="text-sm text-text-muted">Required: {entry.dependencies.map(item => item.any_of.join(" or ")).join(", ")}.</p>}
  </div>;
}

function PersonalForm({ value, busy, onSave }) {
  return <form className="grid gap-3 sm:grid-cols-2" onSubmit={event => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.currentTarget));
    if (data.year_of_study) data.year_of_study = Number(data.year_of_study);
    else delete data.year_of_study;
    onSave(data);
  }}>
    {personalFields.map(([name, label]) => <label className="block" key={name}>{label}
      <input className="input mt-1 w-full" name={name} defaultValue={value[name] ?? ""}
        type={name === "year_of_study" ? "number" : "text"} min="1" max="8"
        required={name === "full_name" || name === "career_goal"} />
    </label>)}
    <button className="btn-primary sm:col-span-2" disabled={busy}>Save personal information</button>
  </form>;
}

function DomainForm({ catalogue, initial, busy, onSave }) {
  const [domainId, setDomainId] = useState(initial?.domain_id || "");
  const [roleId, setRoleId] = useState(initial?.role_id || "");
  const domain = catalogue.domains.find(item => item.id === domainId);
  const roles = catalogue.roles.filter(item => domain?.role_ids.includes(item.id));
  return <form className="space-y-3" onSubmit={event => {
    event.preventDefault();
    onSave({ domain_id: domainId, role_id: roleId, expected_version: initial?.updated_at });
  }}>
    <label className="block">Technical domain<select className="input mt-1 w-full" value={domainId}
      onChange={event => { setDomainId(event.target.value); setRoleId(""); }} required>
      <option value="">Select a domain</option>
      {catalogue.domains.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
    </select></label>
    {domain && <p>{domain.description}</p>}
    <label className="block">Internship role<select className="input mt-1 w-full" value={roleId} onChange={event => setRoleId(event.target.value)} required>
      <option value="">Select a role</option>
      {roles.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
    </select></label>
    {roleId && <p>{roles.find(item => item.id === roleId)?.description}</p>}
    {initial && <p>Changing the domain or role can require a new draft, ratings and stack validation.</p>}
    <button className="btn-primary" disabled={busy}>Save domain and role</button>
  </form>;
}

function Fold({ label, children, open = false, id }) {
  const [expanded, setExpanded] = useState(open);
  useEffect(() => { if (open) setExpanded(true); }, [open]);
  return <details id={id} className="card p-4" open={expanded} onToggle={event => setExpanded(event.currentTarget.open)}>
    <summary className="cursor-pointer text-lg font-semibold">{label}</summary><div className="mt-3 space-y-3">{children}</div>
  </details>;
}

function StackSelection({ recommendations, definitions, draft, busy, onCandidate, onValidate }) {
  const candidate = draft.candidates.find(item => item.status === "submitted");
  const validation = draft.validations?.find(item => item.candidate_id === candidate?.id);
  const names = Object.fromEntries(definitions.map(item => [item.definition.id, item.definition.name]));
  const label = ids => ids.map(id => names[id] || id).join(", ");
  return <div className="space-y-3">
    {recommendations?.recommendations.map(item => <article className="card p-3" key={item.stack.template.id}>
      <h3 className="font-bold">{item.stack.template.name}</h3>
      <p>{item.explanation}</p>
      <p>Required: {item.stack.required_technologies.map(t => t.definition.name).join(", ")}.</p>
      {item.stack.optional_technologies.length > 0 && <p>Optional: {item.stack.optional_technologies.map(t => t.definition.name).join(", ")}.</p>}
      {item.willing_to_learn.length > 0 && <p>Willing to learn: {label(item.willing_to_learn)}.</p>}
      {item.missing_preferences.length > 0 && <p>Needs ratings: {label(item.missing_preferences)}.</p>}
      <button className="btn-secondary" disabled={busy} onClick={() => onCandidate({ template_id: item.stack.template.id })}>Select {item.stack.template.name}</button>
    </article>)}
    {recommendations?.excluded_stacks.map(item => <p key={item.stack_id}>Excluded {item.stack_id.replaceAll("_", " ")}: {item.explanation}</p>)}
    <form className="space-y-2" onSubmit={event => {
      event.preventDefault();
      const form = new FormData(event.currentTarget);
      onCandidate(() => ({ technologies: parseTechnologyChoices(form.get("choices")), explanation: form.get("explanation") || null }));
    }}>
      <label className="block">Custom technologies
        <textarea className="input mt-1 w-full" name="choices" aria-describedby="choice-help" required />
      </label>
      <p className="text-sm" id="choice-help">Enter one technology per line or separate them with commas. To assign an explicit purpose, use name:purpose, or name:purpose+purpose for two assignments.</p>
      <label className="block">Stack explanation<input className="input mt-1 w-full" name="explanation" maxLength={500} /></label>
      <button className="btn-secondary" disabled={busy}>Save custom candidate</button>
    </form>
    {candidate && <div className="space-y-2">
      <p>Selected: {candidate.submitted_choices.map(item => item.technology).join(", ")}.</p>
      <button className="btn-primary" disabled={busy} onClick={() => onValidate(candidate.id)}>Validate selected stack</button>
      {validation && <p role="status">{validation.stale ? "Stale validation. Select a stack again using your latest preferences." : validation.outcome || validation.contextual_state}</p>}
      {validation?.explanation && <p>{validation.explanation}</p>}
      {validation?.issues.map((item, index) => <p key={index}>{item.detail}</p>)}
      {validation?.suggested_correction.length > 0 && <button className="btn-secondary" disabled={busy}
        onClick={() => onCandidate({ technologies: validation.suggested_correction.map(item => ({
          technology: item.technology_id, purposes: item.purposes,
        })) })}>Select suggested correction</button>}
    </div>}
  </div>;
}

function AdditionalInputs({ draft, busy, onAdd, onValidate, onScope }) {
  return <div className="space-y-3">
    <form className="space-y-2" onSubmit={event => {
      event.preventDefault();
      const form = new FormData(event.currentTarget);
      onAdd({ label: form.get("label"), self_rating: ratingValue(form.get("rating")) });
    }}>
      <label className="block">Additional skill or technology<input className="input mt-1 w-full" name="label" required maxLength={100} /></label>
      <label className="block">Self-rating<select className="input mt-1" name="rating">
        <option value="">Unrated</option>{ratingLabels.map((meaning, index) => <option key={index} value={index}>{index} — {meaning}</option>)}
      </select></label>
      <button className="btn-secondary" disabled={busy}>Add input</button>
    </form>
    {draft.additional_inputs.map(item => <article className="card space-y-1 p-3" key={item.id}>
      <h3 className="font-bold">{item.original_label}</h3>
      <p>{item.status}{item.excluded ? " · Excluded" : ""}</p>
      {item.explanation && <p>{item.explanation}</p>}
      <button className="btn-secondary" disabled={busy} onClick={() => onValidate(item.id)}>Validate input</button>{" "}
      <button className="btn-secondary" disabled={busy} onClick={() => onScope(item.id, true)}>Exclude from scope</button>{" "}
      <button className="btn-secondary" disabled={busy} onClick={() => onScope(item.id, false)}>Include in scope</button>
    </article>)}
  </div>;
}

function StudentOnboarding() {
  const { auth, logout } = useAuth();
  const { setSimulation } = useSimulation();
  const { data: simulations } = useSimulationList(true);
  const resumable = pickResumableSimulation(simulations);
  const navigate = useNavigate();
  const [model, setModel] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [revise, setRevise] = useState(false);
  const generation = useRef(0);

  const refresh = useCallback(async () => {
    const request = ++generation.current;
    const [personal, catalogue, profile, status] = await Promise.all([
      apiClient.get(studentPath), apiClient.get("/api/technical-catalogue"),
      apiClient.get(profilePath), apiClient.get(studentPath + "/onboarding-status"),
    ]);
    const active = profile.data.draft;
    let draft, definitions, skills, recommendations, preview;
    if (active) {
      const path = `${profilePath}/drafts/${active.id}`;
      [draft, definitions, skills] = (await Promise.all([
        apiClient.get(path), apiClient.get(`/api/technical-catalogue/roles/${active.role_id}/technologies`),
        apiClient.get(`/api/technical-catalogue/roles/${active.role_id}/skills`),
      ])).map(response => response.data);
      if (!status.data.requirements.includes("CATALOGUE_CHANGED")) {
        recommendations = (await apiClient.get(path + "/stack-recommendations")).data;
        if (draft.candidates.some(candidate => candidate.status === "submitted")) {
          preview = (await apiClient.get(path + "/applicable-skills")).data;
        }
      }
    }
    if (request === generation.current) setModel({
      personal: personal.data, catalogue: catalogue.data, profile: profile.data, status: status.data,
      draft, definitions, skills, recommendations, preview,
    });
  }, []);

  useEffect(() => {
    refresh().catch(err => setError(err.message));
    return () => { generation.current += 1; };
  }, [refresh]);

  async function perform(action) {
    setBusy(true);
    setError("");
    try { await action(); await refresh(); }
    catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }

  const draft = model?.draft;
  const revision = draft?.revision;
  const path = revision ? `${profilePath}/drafts/${revision.id}` : "";
  const candidate = draft?.candidates.find(item => item.status === "submitted");
  const mutate = (verb, suffix, data) => perform(() => apiClient[verb](path + suffix, {
    expected_version: revision.updated_at, ...(typeof data === "function" ? data() : data),
  }));
  const finalized = model?.profile.finalized;
  const stale = model?.status.requirements.includes("CATALOGUE_CHANGED");
  const [history, setHistory] = useState(null);

  return <div className="mx-auto max-w-4xl space-y-4">
    <header className="card flex flex-wrap items-center justify-between gap-3 p-5">
      <h1 className="text-2xl font-bold">Student onboarding</h1>
      <div className="flex gap-2">
        {resumable && <button className="btn-secondary" onClick={() => {
          setSimulation(toSimulationContext(resumable, auth.studentId));
          navigate("/simulation");
        }}>Resume existing internship</button>}
        <button className="btn-secondary" onClick={logout}>Sign out</button>
      </div>
    </header>
    {error && <div className="card p-3" role="alert">{error} <button className="btn-secondary" disabled={busy} onClick={() => perform(async () => {})}>Reload current state</button></div>}
    {!model && !error && <p role="status">Loading onboarding…</p>}
    {model && <>
      <Fold label="Personal information" open={model.status.requirements.includes("PERSONAL_PROFILE_INCOMPLETE")}>
        <PersonalForm value={model.personal} busy={busy} onSave={data => perform(() => apiClient.put(studentPath, data))} />
      </Fold>
      <Fold id="technical-domain-selection" label="Domain and role" open={!finalized || revise || stale}>
        <DomainForm key={revision?.id || finalized?.revision.id || "new"} catalogue={model.catalogue}
          initial={revision || finalized?.revision} busy={busy}
          onSave={data => perform(() => apiClient.post(profilePath + "/drafts", data))} />
        {stale && <p>The catalogue changed. Save your selection to start a current version, then review and confirm its skills again.</p>}
      </Fold>
      {draft && !stale && <>
        <Fold label="Technology preferences" open={!draft.preferences.length}>
          <RatingForm key={revision.id} ratings={Object.fromEntries(draft.preferences.map(row => [row.technology_id, row.self_rating]))}
            entries={model.definitions.technologies.map(item => ({
              id: item.definition.id, name: item.definition.name, description: item.definition.description,
              group: item.definition.category, dependencies: item.definition.dependencies,
            }))} busy={busy} button="Save technology preferences"
            onSave={preferences => mutate("put", "/technology-preferences", { preferences })} />
          <p>Changing preferences can make a saved candidate stale. Select and validate the stack again after changes.</p>
        </Fold>
        <Fold label="Role-specific skills" open={!Object.keys(draft.ratings).length}>
          <RatingForm key={revision.id} entries={model.skills.skills} ratings={draft.ratings} busy={busy} button="Save role ratings"
            onSave={ratings => mutate("put", "/skill-ratings", { ratings })} />
        </Fold>
        <Fold label="Technology stack" open={!candidate}>
          <StackSelection definitions={model.definitions.technologies} recommendations={model.recommendations}
            draft={draft} busy={busy} onCandidate={data => mutate("post", "/stack-candidates", data)}
            onValidate={id => mutate("post", `/stack-candidates/${id}/validate`, {})} />
        </Fold>
        <Fold label="Additional skills">
          <AdditionalInputs draft={draft} busy={busy}
            onAdd={data => mutate("post", "/additional-inputs", data)}
            onValidate={id => mutate("post", `/additional-inputs/${id}/validate`, {})}
            onScope={(id, excluded) => mutate("put", `/additional-inputs/${id}/scope`, { excluded })} />
        </Fold>
        {model.preview && <Fold label="Applicable skills and confirmation" open={model.preview.ready || Boolean(draft.validations?.length)}>
          {model.preview.issues.map((issue, index) => <p key={index} role="status">{issue.detail}</p>)}
          {model.preview.missing_preferences.length > 0 && <p>Missing technology preferences: {model.preview.missing_preferences.join(", ")}.</p>}
          {model.preview.unresolved_inputs.length > 0 && <p>Resolve or exclude pending additional inputs.</p>}
          <RatingForm key={candidate?.id} entries={model.preview.skills.map(skill => ({
            ...skill, description: `${skill.description} ${skill.importance} · weight ${skill.assessment_weight}${skill.technology_label ? ` · ${skill.technology_label}` : ""}`,
          }))} ratings={Object.fromEntries(model.preview.skills.map(skill => [skill.id, skill.self_rating]))}
            busy={busy} button="Save applicable ratings"
            onSave={ratings => mutate("put", "/skill-ratings", { candidate_id: candidate.id, ratings })} />
          {model.preview.notices.map(item => <p key={item.skill_id}>{item.skill_id.replaceAll("_", " ")}: {item.notice.replaceAll("_", " ").toLowerCase()}.</p>)}
          <button className="btn-primary" disabled={busy || !model.preview.ready} onClick={() => perform(() =>
            apiClient.post(path + "/finalize", confirmationFor(model.preview)))}>Confirm stack and finalize profile</button>
        </Fold>}
      </>}
      {finalized && <BaselineAssessment key={finalized.revision.id} revision={finalized.revision} onRevise={() => {
        setRevise(true);
        document.querySelector("#technical-domain-selection > summary")?.focus();
      }} />}
      <Fold label="Profile revision history">
        <button className="btn-secondary" disabled={busy} onClick={() => perform(async () => {
          setHistory((await apiClient.get(profilePath + "/history")).data);
        })}>Load profile history</button>
        {history?.length === 0 && <p>No finalized profile revisions yet.</p>}
        {history?.map(item => <details key={item.revision.id}><summary>
          Revision {item.revision.revision_number} · {item.revision.role_label} · {item.revision.status}
        </summary><ul>{item.skills.map(skill => <li key={skill.id}>{skill.name} · {skill.importance}</li>)}</ul></details>)}
      </Fold>
    </>}
  </div>;
}

export default function Onboarding() {
  const { auth, logout } = useAuth();
  return <main className="relative min-h-screen p-4 text-text sm:p-8">
    <AmbientBackground />
    <div className="relative">
      {!auth ? <AccountForm /> : ["admin", "administrator"].includes(auth.role) ? (
        <section className="card mx-auto max-w-lg space-y-3 p-5">
          <Link className="btn-primary" to="/admin">Open administration</Link>
          <button className="btn-secondary" onClick={logout}>Sign out</button>
        </section>
      ) : <StudentOnboarding key={auth.studentId} />}
    </div>
  </main>;
}

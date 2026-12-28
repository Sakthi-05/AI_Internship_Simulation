import { useEffect, useRef, useState } from "react";
import { apiClient } from "../api/client";
import { configurationPath, isRatingStage, popularStacksPath, skillGroups } from "../lib/onboarding";
const staleCodes = ["STALE_DRAFT", "STACK_APPROVAL_REQUIRED", "DOMAIN_SELECTION_REQUIRED",
  "STALE_CAREER_GOAL", "CAREER_GOAL_APPROVAL_REQUIRED", "ONBOARDING_CONFLICT"];
const changedNotice = "Your saved setup changed. Review the refreshed configuration before continuing.";

function Scope({ candidate, domain, title, role }) {
  return <section className="onboarding-section stack-summary" aria-labelledby="stack-summary-heading">
    <div>
      <h2 id="stack-summary-heading">Review your technology stack</h2>
      <p className="stack-muted">{candidate.feedback}</p>
    </div>
    <dl className="stack-metadata">
      {[
        ["Technical domain", domain], ["Approved stack", title],
        ["Internship role", role], ["Approved skills", candidate.skills.length],
      ].map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
    </dl>
    <ul className="stack-technologies" aria-label="Approved technologies">
      {candidate.technologies.map(technology => <li key={technology.technology_id}>{technology.technology_label}</li>)}
    </ul>
    <p className="stack-muted">These are the skills you will rate in the next step and be assessed on during your baseline assessment.</p>
    <div className="stack-skill-groups">
      {skillGroups.map(([importance, label]) => {
        const skills = candidate.skills.filter(skill => skill.importance === importance);
        return skills.length > 0 && <div key={importance}>
          <h3>{label}</h3>
          <ul>{skills.map(skill => <li key={skill.id}>{skill.name}</li>)}</ul>
        </div>;
      })}
    </div>
  </section>;
}

function ReviewFeedback({ result, onUseSuggestion }) {
  if (!result) return null;
  return <div className="onboarding-review stack-feedback" id="stack-feedback" data-result={result.status === "rejected" ? "rejected" : "requires_clarification"}
    role={result.status === "rejected" ? "alert" : "status"}>
    <strong>{result.status === "rejected" ? "Stack rejected" : "Stack needs revision"}</strong>
    <p>{result.feedback}</p>
    {result.problematic_technologies.length > 0 && <p>Problematic technologies · {result.problematic_technologies.join(", ")}</p>}
    {result.suggested_corrections.length > 0 && <ul>{result.suggested_corrections.map((item, index) => <li key={index}>{item}</li>)}</ul>}
    {result.suggested_stack.length > 0 && <>
      <p>Suggested stack · {result.suggested_stack.join(", ")}</p>
      <button type="button" className="onboarding-secondary"
        onClick={() => onUseSuggestion(result.suggested_stack.join(", "))}>Use suggested stack</button>
    </>}
  </div>;
}

export default function DomainStack({ configuration, onConfiguration, onBack }) {
  const draft = configuration.draft;
  const domainId = draft?.domain_id ?? "";
  const stale = configuration.draft_stale;
  const [domains, setDomains] = useState(null);
  const [popular, setPopular] = useState(null);
  const [catalogueError, setCatalogueError] = useState(null);
  const [loadAttempt, setLoadAttempt] = useState(0);
  const [filter, setFilter] = useState("");
  const [plannedDomain, setPlannedDomain] = useState("");
  const [customOpen, setCustomOpen] = useState(false);
  const [description, setDescription] = useState("");
  const [editing, setEditing] = useState(false);
  const [offer, setOffer] = useState(null);
  const [consent, setConsent] = useState(null);
  const [feedback, setFeedback] = useState(null);
  const [failure, setFailure] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState("");
  const [needsRefresh, setNeedsRefresh] = useState(false);
  const pending = useRef(null);
  const input = useRef(null);
  const title = useRef(null);

  useEffect(() => () => pending.current?.abort(), []);
  useEffect(() => title.current?.focus(), []);

  useEffect(() => {
    const controller = new AbortController();
    apiClient.get("/api/technical-catalogue", { signal: controller.signal })
      .then(({ data }) => { if (!controller.signal.aborted) setDomains(data); })
      .catch(error => { if (!controller.signal.aborted) setCatalogueError({ resource: "domains", message: error.message }); });
    return () => controller.abort();
  }, [loadAttempt]);

  useEffect(() => {
    if (!domainId || stale) return;
    const controller = new AbortController();
    apiClient.get(popularStacksPath(domainId), { signal: controller.signal })
      .then(({ data }) => {
        if (!controller.signal.aborted && data.domain_id === domainId) setPopular(data);
      })
      .catch(error => {
        if (!controller.signal.aborted) setCatalogueError({ resource: domainId, message: error.message });
      });
    return () => controller.abort();
  }, [domainId, stale, loadAttempt]);

  function resetSelection() {
    setOffer(null);
    setConsent(null);
    setFeedback(null);
    setEditing(false);
  }

  async function refresh(options, settings) {
    try {
      const { data } = await apiClient.get(configurationPath, options);
      if (!options.signal.aborted) {
        setNeedsRefresh(false);
        onConfiguration(data, settings);
      }
      return data;
    } catch (error) {
      if (!options.signal.aborted) setNeedsRefresh(true);
      throw error;
    }
  }

  async function run(label, operation) {
    if (pending.current) return;
    const controller = new AbortController();
    pending.current = controller;
    const options = { signal: controller.signal };
    setBusy(label);
    setFailure("");
    setNotice("");
    try {
      await operation(options);
    } catch (error) {
      if (controller.signal.aborted) return;
      if (error.status === 409 && staleCodes.includes(error.code)) {
        setPlannedDomain("");
        setFilter("");
        setCustomOpen(false);
        resetSelection();
        try {
          await refresh(options, { advance: true, notice: changedNotice });
          setNotice(changedNotice);
        } catch {
          setFailure("Your saved setup changed. Reload it to continue.");
        }
      } else if (error.status === 503 || !error.status) {
        setFailure(label === "Validating technology stack..."
          ? "Technology stack validation is temporarily unavailable. Please try again."
          : "The request could not be completed. Please try again.");
      } else {
        setFailure(Array.isArray(error.detail) ? error.detail.map(issue => issue.msg).join(" ") : error.message);
      }
    } finally {
      pending.current = null;
      if (!controller.signal.aborted) setBusy("");
    }
  }

  function saveDomain(value) {
    run("Saving technical domain...", async options => {
      await apiClient.put(configurationPath + "/domain", {
        domain_id: value, expected_version: draft?.expected_version,
      }, options);
      setPopular(null);
      setPlannedDomain("");
      setFilter("");
      setCustomOpen(false);
      setDescription("");
      resetSelection();
      const next = await refresh(options);
      if (next.draft?.domain_id === domainId) setLoadAttempt(attempt => attempt + 1);
    });
  }

  function selectDomain(event) {
    const value = event.target.value;
    if (value === domainId || !value) return setPlannedDomain("");
    setConsent(null);
    if (draft?.candidate_id || configuration.finalized) setPlannedDomain(value);
    else saveDomain(value);
  }

  function selectStack(payload, template) {
    if (pending.current || !draft?.expected_version || stale || plannedDomain || needsRefresh) return;
    setEditing(true);
    setConsent(null);
    setFeedback(null);
    setCustomOpen(!template);
    run(template ? "Saving technology stack..." : "Validating technology stack...", async options => {
      const { data } = await apiClient.post(configurationPath + "/stack",
        { ...payload, expected_version: draft.expected_version }, { ...options, timeout: template ? 15000 : 150000 });
      if (data.status !== "accepted") {
        setFeedback(data);
        return;
      }
      const next = await refresh(options);
      if (next.draft?.candidate_id !== data.candidate_id) setNotice(changedNotice);
      setOffer(next.draft?.candidate_id === data.candidate_id
        ? { candidate: data.candidate_id, template: template?.id, title: template?.name }
        : null);
      setEditing(false);
    });
  }

  function updateDescription(value) {
    setDescription(value);
    setEditing(true);
    setConsent(null);
    setFeedback(null);
    setFailure("");
  }

  function confirm() {
    if (!canContinue) return;
    run("Confirming technology stack...", async options => {
      if (!approved.confirmed) {
        await apiClient.post(configurationPath + "/stack/confirm", {
          candidate_id: approved.candidate_id,
          validation_id: approved.validation_id,
          expected_version: approved.expected_version,
        }, options);
      }
      const next = await refresh(options, { advance: true });
      if (!isRatingStage(next.next_action)) setNotice("Your setup was refreshed. Review the current step before continuing.");
    });
  }

  const approved = !stale && !plannedDomain && !editing && !needsRefresh && draft?.status === "accepted" ? draft : null;
  const confirmed = Boolean(approved && (approved.confirmed || consent === approved.candidate_id));
  const canContinue = Boolean(domainId && approved && confirmed && !busy);
  const selectedOffer = approved && offer?.candidate === approved.candidate_id ? offer : null;
  const stacks = popular?.domain_id === domainId ? popular.stacks : null;
  const roleIds = [...new Set(stacks?.map(stack => stack.role_id))];
  const roleName = id => domains?.roles.find(role => role.id === id)?.name ?? id;
  const domainName = domains?.domains.find(domain => domain.id === domainId)?.name ?? domainId;
  const replaceWarning = (draft?.confirmed && Object.keys(draft.ratings ?? {}).length > 0) || Boolean(configuration.finalized);
  const domainChangeDisabled = Boolean(busy || needsRefresh);
  const stackControlsDisabled = domainChangeDisabled || Boolean(plannedDomain);

  function retryCatalogue() {
    setCatalogueError(null);
    setLoadAttempt(attempt => attempt + 1);
  }

  return <>
    <div className="onboarding-intro">
      <p className="onboarding-step-label">Step 02 of 04</p>
      <h1 ref={title} tabIndex={-1}>Domain &amp; technology stack</h1>
      <p>Choose the technologies you want to work with during your internship.</p>
    </div>
    <section className="onboarding-section" aria-labelledby="domain-heading">
      <h2 id="domain-heading">Technical domain</h2>
      {domains ? <div className="onboarding-field">
        <label htmlFor="technical-domain">Select a technical domain</label>
        <select id="technical-domain" value={plannedDomain || domainId} onChange={selectDomain} disabled={domainChangeDisabled}>
          <option value="" disabled>Choose a domain</option>
          {domains.domains.filter(domain => domain.active).map(domain => <option key={domain.id} value={domain.id}>{domain.name}</option>)}
        </select>
      </div> : catalogueError?.resource !== "domains" && <p role="status">Loading technical domains…</p>}
      {stale && !plannedDomain && domains && <div className="stack-warning">
        <p>The catalogue changed. Refresh your domain selection before choosing a stack.</p>
        <button className="onboarding-secondary" type="button" disabled={domainChangeDisabled} onClick={() => saveDomain(domainId)}>Refresh domain selection</button>
      </div>}
      {plannedDomain && <div className="stack-warning">
        <p>Changing domain replaces your current setup. An approved stack, saved ratings and baseline eligibility for the previous setup may need to be completed again.</p>
        <div className="stack-inline-actions">
          <button className="onboarding-secondary" type="button" disabled={domainChangeDisabled} onClick={() => saveDomain(plannedDomain)}>Change domain</button>
          <button className="onboarding-secondary" type="button" disabled={domainChangeDisabled} onClick={() => setPlannedDomain("")}>Keep current domain</button>
        </div>
      </div>}
    </section>
    {catalogueError && ["domains", domainId].includes(catalogueError.resource) && <div>
      <p className="onboarding-error" role="alert">The catalogue could not be loaded. {catalogueError.message}</p>
      <button className="onboarding-secondary" type="button" onClick={retryCatalogue}>Reload catalogue</button>
    </div>}
    {domainId && !stale && !plannedDomain && <>
      <section className="onboarding-section" aria-labelledby="popular-heading">
        <h2 id="popular-heading">Popular technology stacks</h2>
        {replaceWarning && <p className="stack-warning">Choosing a different stack replaces the current candidate. You may need to rate its skills and complete a new baseline before creating an internship.</p>}
        {stacks ? <>
          {roleIds.length > 1 && <div className="stack-filters" role="group" aria-label="Browse by internship role">
            {["", ...roleIds].map(id => <button key={id} type="button" aria-pressed={id === filter} disabled={stackControlsDisabled}
              onClick={() => setFilter(id)}>{id ? roleName(id) : "All"}</button>)}
          </div>}
          {stacks.length === 0 && <p className="stack-muted">This domain has no popular stacks. You can submit a custom stack below.</p>}
          <div className="stack-card-grid">
            {stacks.filter(stack => !filter || filter === stack.role_id).map(stack => <button
              className="stack-card" type="button" key={stack.id} disabled={stackControlsDisabled}
              aria-pressed={selectedOffer?.template === stack.id}
              onClick={() => selectStack({ template_id: stack.id }, stack)}>
              <span className="stack-card-name">{stack.name}{selectedOffer?.template === stack.id && <span>Selected</span>}</span>
              <span className="stack-muted">{roleName(stack.role_id)}</span>
              <span>{stack.technologies.map(technology => technology.technology_label).join(", ")}</span>
            </button>)}
          </div>
        </> : catalogueError?.resource !== domainId && <p role="status">Loading popular stacks…</p>}
      </section>
      <section className="onboarding-section" aria-labelledby="custom-heading">
        <h2 id="custom-heading">Custom technology stack</h2>
        <label className="stack-check">
          <input type="checkbox" checked={customOpen} disabled={stackControlsDisabled} onChange={event => {
            setCustomOpen(event.target.checked);
            setEditing(event.target.checked);
            setConsent(null);
            setFeedback(null);
            setFailure("");
          }} />
          Use a custom technology stack
        </label>
        {customOpen && <>
          <div className="onboarding-field">
            <label htmlFor="stack-description">Technology stack</label>
            <textarea ref={input} id="stack-description" maxLength={1000} rows={4} value={description}
              placeholder="e.g. MongoDB, Express.js, Node.js" disabled={stackControlsDisabled}
              aria-invalid={feedback?.status === "rejected" || undefined}
              aria-describedby={feedback ? "custom-help stack-feedback" : "custom-help"}
              onChange={event => updateDescription(event.target.value)} />
            <p id="custom-help" className="stack-muted">Separate technology names with commas or put one on each line. Keep punctuation inside names such as Node.js and C++. Add a short purpose for any technology whose role needs clarification.</p>
          </div>
          <p className="stack-muted">Your internship will involve practical tasks submitted as ZIP archives or supported single documents.</p>
          <ReviewFeedback result={feedback} onUseSuggestion={value => { updateDescription(value); input.current?.focus(); }} />
          <button className="onboarding-secondary stack-validate" type="button" disabled={stackControlsDisabled || !description.trim()}
            onClick={() => selectStack({ description: description.trim() })}>
            {busy === "Validating technology stack..." && <span className="onboarding-spinner" aria-hidden="true" />}
            {busy === "Validating technology stack..." ? busy : "Validate stack"}
          </button>
        </>}
        {editing && draft?.status === "accepted" && <button className="onboarding-secondary stack-validate" type="button"
          disabled={stackControlsDisabled} onClick={() => { setCustomOpen(false); setFailure(""); resetSelection(); }}>Keep saved stack</button>}
      </section>
    </>}
    {approved && <>
      <Scope candidate={approved} domain={domainName}
        title={selectedOffer?.title ?? approved.technologies.map(item => item.technology_label).join(", ")}
        role={roleName(approved.role_id)} />
      <label className="stack-check stack-confirm">
        <input type="checkbox" checked={confirmed} disabled={Boolean(busy || approved.confirmed)}
          onChange={event => setConsent(event.target.checked ? approved.candidate_id : null)} />
        I confirm this technology stack for my internship.
      </label>
    </>}
    <div className="stack-status" aria-live="polite">
      {busy && <p role="status" className={busy === "Validating technology stack..." ? "sr-only" : undefined}>
        <span className="onboarding-spinner" aria-hidden="true" />{busy}</p>}
      {notice && <p role="status">{notice}</p>}
    </div>
    {failure && <p role="alert" className="onboarding-error">{failure}</p>}
    {needsRefresh && <button className="onboarding-secondary" type="button" disabled={Boolean(busy)}
      onClick={() => run("Reloading setup...", options => refresh(options, { advance: true }))}>Reload saved setup</button>}
    <div className="onboarding-submit-row stack-navigation">
      <button type="button" className="onboarding-secondary" disabled={Boolean(busy)} onClick={onBack}>Back to student profile</button>
      <button type="button" className="onboarding-primary" disabled={!canContinue} onClick={confirm}>Continue</button>
    </div>
  </>;
}

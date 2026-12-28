import { useCallback, useEffect, useRef, useState } from "react";
import { apiClient } from "../api/client";
import { containsInternalDiagnostic, evaluationFailureMessage, historicalEvaluationMessage } from "../lib/submissionErrors";

const timeout = { timeout: 125_000 };
const readable = value => value?.replaceAll("_", " ").toLowerCase();

function EvaluationHistory({ model }) {
  const suspicious = model.submissions.filter(item => item.outcome === "UNRELATED" && containsInternalDiagnostic(item.evaluation)).length;
  const unrelatedCount = Math.max(0, model.unrelated_count - suspicious);
  return <>
    {unrelatedCount > 0 && <p role="status">
      {unrelatedCount} unrelated submission{unrelatedCount === 1 ? "" : "s"} recorded. Review the assigned task before revising.
    </p>}
    {model.submissions.length >= 5 && <p>Review the criteria and feedback before submitting another revision.</p>}
    {model.scores.initial != null && <p>
      Initial {model.scores.initial} · Latest {model.scores.latest} · First accepted {model.scores.first_accepted ?? "Pending"} · Final accepted {model.scores.final_accepted ?? "Pending"}
    </p>}
    <ul className="space-y-3">{model.submissions.map(item => <li className="rounded border border-current/20 p-3" key={item.id}>
      <h4 className="font-semibold">Version {item.version} · {containsInternalDiagnostic(item.evaluation) ? "review required" : readable(item.outcome ?? item.status)}</h4>
      {containsInternalDiagnostic(item.evaluation) && <p role="alert">{historicalEvaluationMessage}</p>}
      {item.excluded && <p>Historical evidence from a superseded task specification.</p>}
      {item.failure_code && <p role="alert">{item.failure_code === "provider_authentication_failed"
        ? "The evaluation provider rejected its credentials. Your submission is saved."
        : item.failure_code.startsWith("provider_") ? "The AI service is unavailable. Your submission is saved and can be retried." : evaluationFailureMessage}</p>}
      {item.evaluation && !containsInternalDiagnostic(item.evaluation) && <div className="space-y-2">
        {item.evaluation.score != null && <p><strong>Correctness {item.evaluation.score}/100</strong></p>}
        <p>{item.evaluation.justification}</p>
        <ul className="list-disc pl-5">{item.evaluation.findings.map(finding => <li key={finding.criterion_id}>
          <strong className="capitalize">{readable(finding.status)}</strong> · {finding.explanation}
          {finding.evidence.map(ref => <blockquote className="my-2 break-words border-l border-current/20 pl-3 text-sm" key={ref.path + ref.excerpt}><strong>{ref.path}</strong><p>{ref.excerpt}</p></blockquote>)}
        </li>)}</ul>
        <ul className="list-disc pl-5">{item.evaluation.feedback.map((line, index) => <li key={index}>{line}</li>)}</ul>
        {item.evaluation.limitations?.trim() && <details className="text-sm"><summary className="cursor-pointer">Evaluation scope</summary>
          <p className="mt-1">{item.evaluation.limitations}</p>
        </details>}
      </div>}
    </li>)}</ul>
  </>;
}

export default function InternshipSubmission({ path, onEvaluated, onReconcile, canEdit, canEvaluate, lifecycleRevision }) {
  const [model, setModel] = useState(null);
  const [document, setDocument] = useState("");
  const [file, setFile] = useState(null);
  const [error, setError] = useState(null);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [saving, setSaving] = useState(false);
  const [clock, setClock] = useState(Date.now());
  const requestId = useRef(null);
  const write = useRef(false);
  const [draftFailed, setDraftFailed] = useState(false);
  const [loadedRevision, setLoadedRevision] = useState(null);
  const documentLoaded = useRef(false);

  const refresh = useCallback(async (loadDocument = false) => {
    const { data } = await apiClient.get(path + "/submissions");
    setModel(data);
    if (loadDocument) setDocument(data.draft.document);
    return data;
  }, [path]);

  useEffect(() => {
    let current = true;
    refresh(!documentLoaded.current).then(() => {
      if (current) {
        documentLoaded.current = true;
        setLoadedRevision(lifecycleRevision);
      }
    }).catch(failure => { if (current) setError(failure.message); });
    return () => { current = false; };
  }, [refresh, lifecycleRevision]);
  const editable = canEdit && loadedRevision === lifecycleRevision && model?.can_submit;

  const latest = model?.submissions[0];
  const polling = latest?.status === "evaluating";
  useEffect(() => {
    if (!polling || busy) return undefined;
    const id = setInterval(() => refresh().then(data => {
      if (data.submissions[0]?.status === "completed") onEvaluated?.();
    }).catch(failure => setError(failure.message)), 2200);
    return () => clearInterval(id);
  }, [polling, busy, refresh, onEvaluated]);

  const seconds = model?.cooldown_until ? Math.max(0, Math.ceil((Date.parse(model.cooldown_until) - clock) / 1000)) : 0;
  const coolingDown = seconds > 0;
  useEffect(() => {
    if (!coolingDown) return undefined;
    const id = setInterval(() => setClock(Date.now()), 1000);
    return () => clearInterval(id);
  }, [coolingDown]);

  const dirty = model?.format === "document" && document !== model.draft.document;
  useEffect(() => {
    if (!dirty || saving || busy || draftFailed || !editable) return undefined;
    const id = setTimeout(async () => {
      if (write.current) return;
      write.current = true;
      setSaving(true);
      try {
        const { data } = await apiClient.put(path + "/draft", { revision: model.draft.revision, document });
        setModel(current => ({ ...current, draft: data }));
      } catch (failure) {
        setDraftFailed(true);
        setError(failure.code === "STALE_DOCUMENT_DRAFT"
          ? "This draft changed in another tab. Load the saved draft before editing again." : failure.message);
        if ([403, 409].includes(failure.status)) await onReconcile().catch(() => {});
      } finally {
        write.current = false;
        setSaving(false);
      }
    }, 600);
    return () => clearTimeout(id);
  }, [dirty, saving, busy, draftFailed, editable, model, document, path, onReconcile]);

  async function evaluate(id, retry = false) {
    const { data } = await apiClient.post(path + "/submissions/" + id + "/evaluate", {}, {
      ...timeout, params: { retry },
    });
    await refresh();
    if (data.status === "completed") onEvaluated?.();
  }

  async function action(fn) {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (failure) {
      setError(failure.message);
      await refresh().catch(() => {});
      if ([403, 409].includes(failure.status)) await onReconcile().catch(() => {});
    } finally {
      setBusy(false);
    }
  }

  function submit() {
    return action(async () => {
      requestId.current ??= crypto.randomUUID();
      const response = model.format === "document"
        ? await apiClient.post(path + "/submissions/document", { request_id: requestId.current, revision: model.draft.revision })
        : await apiClient.post(path + "/submissions/zip", file, {
          headers: { "Content-Type": "application/zip" }, params: { request_id: requestId.current },
        });
      requestId.current = null;
      setConfirming(false);
      setFile(null);
      await refresh();
      await evaluate(response.data.id);
    });
  }

  if (!model) return <p role={error ? "alert" : "status"}>{error ?? "Loading submission history…"}</p>;
  return <section className="space-y-3 rounded border border-current/15 p-4">
    <h3 className="font-semibold">Practical submission</h3>
    {error && <p role="alert">{error}</p>}
    {editable && <>
      {model.format === "document"
        ? <label className="block space-y-2">Document draft
          <textarea className="block w-full rounded border border-current/20 bg-transparent p-2" rows={8} value={document}
            maxLength={100000} onChange={event => {
              setDocument(event.target.value);
              setConfirming(false);
              requestId.current = null;
            }} />
        </label>
        : <label className="block space-y-2">ZIP archive
          <input key={latest?.id ?? "new"} className="block w-full" type="file" accept=".zip,application/zip"
            aria-describedby="practical-zip-help"
            onChange={event => { setFile(event.target.files[0] ?? null); setConfirming(false); requestId.current = null; }} />
          <span id="practical-zip-help" className="block text-sm text-text-muted">Include inspectable source, tests, SQL or small synthetic data files. For database evidence, include the schema or migrations and sample data.</span>
        </label>}
      {model.format === "document" && <p role="status">{saving || dirty ? "Draft has unsaved changes" : "Draft saved"}</p>}
      {draftFailed && <button className="btn-secondary" onClick={() => action(async () => {
        await refresh(true);
        setDraftFailed(false);
      })}>Load saved draft</button>}
      {seconds > 0 && <p role="status">Revision available in {seconds} seconds.</p>}
      {!confirming
        ? <button className="btn-secondary" disabled={busy || saving || dirty || seconds > 0 || (model.format === "document" ? !document.trim() : !file)}
          onClick={() => setConfirming(true)}>Review submission</button>
        : <div className="space-y-2"><p>This saves a permanent version for static technical evaluation.</p>
          <button className="btn-primary" disabled={busy || saving || dirty || seconds > 0} onClick={submit}>Confirm practical submission</button>
        </div>}
    </>}
    {busy || polling ? <p role="status">Checking submission and evaluation status…</p> : null}
    {canEvaluate && loadedRevision === lifecycleRevision && !latest?.excluded && ["submitted", "failed"].includes(latest?.status) &&
      <button className="btn-secondary" disabled={busy} onClick={() => action(() => evaluate(latest.id, latest.status === "failed"))}>
        {latest.status === "failed" ? "Retry evaluation" : "Evaluate saved submission"}
      </button>}
    <EvaluationHistory model={model} />
  </section>;
}

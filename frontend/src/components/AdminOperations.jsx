import { useEffect, useState } from "react";
import { Columns, Donut, MetricGrid, formatCount as number, formatLatency as time } from "./AdminCharts";
import { groupOperationOutcomes, outcomeGroup, outcomeGroups } from "../lib/adminOutcomes";
import { apiClient } from "../api/client";

const label = value => value.replaceAll("_", " ");
const metrics = { requests: "Request volume", tokens: "Token consumption", average_ms: "Average latency" };

export default function AdminOperations({ auditOnly = false }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [attempt, retry] = useState(0);
  const [metric, setMetric] = useState("requests");
  const [operation, setOperation] = useState("");
  const [outcome, setOutcome] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    apiClient.get("/api/admin/internships-v2", { params: { limit: 1 }, signal: controller.signal })
      .then(({ data }) => setData(data))
      .catch(err => { if (!controller.signal.aborted) setError(err.message); });
    return () => controller.abort();
  }, [attempt]);
  if (error) return <div role="alert">{error} <button className="btn-secondary" onClick={() => { setError(""); retry(attempt + 1); }}>Retry</button></div>;
  if (!data) return <p role="status">Loading {auditOnly ? "administrative history" : "AI telemetry"}…</p>;
  if (auditOnly) return <section className="card space-y-3 p-5">
    <h2 className="text-lg font-semibold">Recent administrative actions</h2>
    <p>Up to 25 recorded administrative actions.</p>
    {data.audit.length ? <ol className="space-y-2">{data.audit.map(item => <li key={item.id} className="rounded-lg border border-white/10 p-3">
      <div className="flex flex-wrap items-center gap-2"><strong className="capitalize">{label(item.action)}</strong>
        <span className="chip capitalize">{label(item.outcome)}</span>
        <time dateTime={item.occurred_at}>{new Date(item.occurred_at).toLocaleString()}</time></div>
      <p className="mt-1 break-words text-sm">{item.reason}</p>
    </li>)}</ol> : <p>No administrative actions recorded.</p>}
  </section>;
  const rows = data.operations.filter(row => !operation || row.operation === operation);
  const chartRows = rows.map(row => ({ ...row, name: label(row.operation) }));
  const breakdown = rows.map(row => ({ name: label(row.operation), ...groupOperationOutcomes(row, data.outcomes ?? []) }));
  const stackRows = breakdown.map(item => ({ name: item.name, ...item.counts }));
  const groups = outcomeGroups.map(group => ({ ...group, value: breakdown.reduce((sum, row) => sum + row.counts[group.key], 0) }));
  const consistent = breakdown.every(item => item.difference >= 0);
  const selectedGroup = groups.find(group => group.key === outcome);
  const donutRows = selectedGroup ? breakdown.map(row => ({ name: row.name, value: row.counts[outcome] })) : groups;
  const withTokens = rows.filter(row => row.tokens != null);
  const withLatency = rows.filter(row => row.average_ms != null && row.requests > 0);
  const latencyRequests = withLatency.reduce((sum, row) => sum + row.requests, 0);
  const requestCount = rows.reduce((sum, row) => sum + row.requests, 0);
  const tokenReported = rows.reduce((sum, row) => sum + (row.token_reported ?? 0), 0);
  const hasCoverage = rows.some(row => row.token_reported != null);
  const unit = { requests: "Requests", tokens: "Tokens", average_ms: "Latency (ms)" };
  const series = key => [{ key, name: metrics[key] }];
  return <div className="mc-page">
    <div className="mc-toolbar justify-between"><h1>AI Monitoring</h1>
      <label className="mc-control">Operation <select className="input" value={operation} onChange={event => { setOperation(event.target.value); setOutcome(""); }}>
        <option value="">All operations</option>{data.operations.map(row => <option key={row.operation} value={row.operation}>{label(row.operation)}</option>)}
      </select></label>
    </div>
    <MetricGrid items={[
      ["Recorded provider requests", number(requestCount)],
      ["Recorded tokens", withTokens.length ? number(withTokens.reduce((sum, row) => sum + row.tokens, 0)) : "Unavailable", "Provider usage where recorded"],
      ["Token reporting coverage", hasCoverage ? number(tokenReported) + " / " + number(requestCount) : "Unavailable"],
      ["Average request latency", latencyRequests ? time(withLatency.reduce((sum, row) => sum + row.average_ms * row.requests, 0) / latencyRequests) : "Unavailable", "Weighted by request count"],
    ]} />
    <div className="mc-chart-grid mc-outcomes">
      <section className="mc-section">
        <header><h2>Operation activity</h2><p>Compare requests, reported tokens, or average latency.</p></header>
        <label className="mc-control mc-inline-control">Metric <select className="input" value={metric} onChange={event => setMetric(event.target.value)}>
          {Object.entries(metrics).map(([id, title]) => <option key={id} value={id}>{title}</option>)}
        </select></label>
        <Columns title={metrics[metric] + " by operation"} data={chartRows} series={series(metric)} horizontal
          unit={unit[metric]} format={metric === "average_ms" ? time : number} />
      </section>
      <section className="mc-section">
        <header><h2>Response outcomes</h2><p>Requests grouped by their recorded outcome.</p></header>
        {!consistent ? <p role="status">Outcome details and request totals changed during loading. Refresh to reconcile the snapshot.</p> : <>
          <label className="mc-control mc-inline-control">Outcome <select className="input" value={outcome} onChange={event => setOutcome(event.target.value)}>
            <option value="">All outcomes</option>{groups.map(group => <option key={group.key} value={group.key}>{group.name}</option>)}
          </select></label>
          <Donut title={selectedGroup ? selectedGroup.name + " by operation" : "Response outcome mix"} unit="Requests" data={donutRows} />
        </>}
      </section>
    </div>
    {consistent && <section className="mc-section">
      <Columns title="Response outcomes by operation" data={stackRows} stacked horizontal series={outcomeGroups} unit="Requests" />
        <details className="mc-breakdown">
          <summary>Detailed response reasons</summary>
          <div className="overflow-x-auto"><table className="mc-table">
            <thead><tr>{["Operation", "Recorded reason", "Outcome group", "Requests"].map(title => <th key={title} scope="col">{title}</th>)}</tr></thead>
            <tbody>{breakdown.flatMap(item => [
              ...item.entries.map(row => ({ operation: item.name, reason: row.outcome, group: outcomeGroup(row.outcome), count: row.count })),
              ...(item.difference > 0 ? [{ operation: item.name, reason: "No recorded outcome detail", group: "other", count: item.difference }] : []),
            ]).map(row => <tr key={row.operation + ":" + row.reason}><td className="capitalize">{row.operation}</td><td>{label(row.reason)}</td>
              <td>{outcomeGroups.find(group => group.key === row.group).name}</td><td>{number(row.count)}</td></tr>)}</tbody>
          </table></div>
        </details>
    </section>}
    <section className="mc-section space-y-3">
      <h2>Operation totals</h2>
      <p className="mc-muted">Follow-up requests include review and corrective calls. Transport failures count recorded network errors and timeouts without an HTTP response. Other requests without a response can have an unknown cause.</p>
      <div className="overflow-x-auto"><table className="mc-table">
        <thead><tr>{["Operation", "Provider requests", "Follow-up requests", "Intermediate successes", "Validation rejections", "Provider failures", "Transport failures", "Without HTTP response", "Published operations"].map(title => <th scope="col" key={title}>{title}</th>)}</tr></thead>
        <tbody>{rows.map((row, index) => <tr key={row.operation}><td className="capitalize">{label(row.operation)}</td><td>{number(row.requests)}</td>
          <td>{number(row.retries)}</td><td>{number(breakdown[index].counts.intermediate)}</td>
          <td>{number(breakdown[index].counts.rejected)}</td><td>{number(breakdown[index].counts.provider)}</td>
          <td>{number(row.transport_failures)}</td><td>{number(row.no_http_response)}</td><td>{number(row.published_operations)}</td></tr>)}</tbody>
      </table></div>
    </section>
  </div>;
}

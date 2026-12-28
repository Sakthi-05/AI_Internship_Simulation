export const outcomeGroups = [
  { key: "validated", name: "Validated", color: "#146B58" },
  { key: "intermediate", name: "Intermediate success", color: "#2454A6" },
  { key: "rejected", name: "Validation/review rejected", color: "#B16A14" },
  { key: "provider", name: "Provider failure", color: "#A83946" },
  { key: "other", name: "Other/unclassified", color: "#63738C" },
];

export function outcomeGroup(reason) {
  if (reason === "validated") return "validated";
  if (reason === "provider_success") return "intermediate";
  if (/^provider_(failure|unavailable|timeout|network_error|authentication_failed|rate_limited|quota_exhausted|configuration_error|model_unavailable)$/.test(reason)) return "provider";
  if (/^(invalid_|incompatible_|unsupported_|incomplete_|insufficient_|duplicate_|demonstrated_requires_|workplace_behaviour_from_|event_)/.test(reason) || reason === "verification_rejected") return "rejected";
  return "other";
}

export function groupOperationOutcomes(operation, outcomes) {
  const counts = Object.fromEntries(outcomeGroups.map(({ key }) => [key, 0]));
  const entries = outcomes.filter(row => row.operation === operation.operation);
  for (const row of entries) counts[outcomeGroup(row.outcome)] += row.count;
  const difference = operation.requests - entries.reduce((total, row) => total + row.count, 0);
  if (difference > 0) counts.other += difference;
  return { counts, entries, difference };
}

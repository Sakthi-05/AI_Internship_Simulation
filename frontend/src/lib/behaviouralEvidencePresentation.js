export function workplaceEvidenceLabel(reference) {
  const match = /^(?:s(\d+):)?workplace:(?:(\d+):)?(\d+)$/.exec(reference);
  if (!match) return "Recorded workplace evidence";
  const [, reviewSprint, sourceSprint, index] = match;
  const sprint = reviewSprint || sourceSprint;
  return sprint ? `Sprint ${sprint} · Workplace observation ${index}` : `Workplace observation ${index}`;
}

export function presentBehaviouralNarrative(text) {
  if (typeof text !== "string") return text;
  if (/^bf:[a-f0-9]{24} \([^)]+\) — /.test(text)) {
    return text.replace(/^bf:[a-f0-9]{24} \(([^)]+)\) — /, (_, ref) => workplaceEvidenceLabel(ref) + " · ")
      .replace(/ Test execution and actual security incident status are unverified\.$/, " Test execution is unverified.");
  }
  if (text.startsWith("Recorded workplace facts: ")) {
    return text.replace(/(?:s\d+:)?workplace:\d+(?::\d+)?(?= \()/g, workplaceEvidenceLabel)
      .replace(/ Test execution and actual incidents are unverified\.$/, " Test execution is unverified.");
  }
  return text;
}

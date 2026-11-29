export const studentPath = "/api/students/me";
export const profilePath = studentPath + "/technical-profile-v2";
export const baselinePath = "/api/baseline-v2";

export function parseTechnologyChoices(raw) {
  const technologies = raw.split(/[,\n]+/).map(value => value.trim()).filter(Boolean).map(value => {
    const [technology, purposes = ""] = value.split(":");
    if (!technology.trim()) throw new Error("Each row needs a technology name or ID.");
    return { technology: technology.trim(), purposes: purposes.split("+").map(item => item.trim()).filter(Boolean) };
  });
  if (!technologies.length) throw new Error("Enter at least one technology.");
  return technologies;
}

export function ratingValue(value) {
  return value === "" || value == null ? null : Number(value);
}

export function confirmationFor(preview) {
  return Object.fromEntries(["candidate_id", "validation_id", "fingerprint", "preview_version"].map(key => [key, preview[key]]));
}

export function serverOffset(serverTime, localTime = Date.now()) {
  return Date.parse(serverTime) - localTime;
}

export function remainingSeconds(deadline, offset, localTime = Date.now()) {
  return Math.max(0, Math.ceil((Date.parse(deadline) - localTime - offset) / 1000));
}

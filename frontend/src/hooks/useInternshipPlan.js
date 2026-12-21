import { useEffect, useState } from "react";
import { apiClient } from "../api/client";
import { profilePath } from "../lib/phaseOne";

export default function useInternshipPlan(eligibility) {
  const { profile_revision_id: revisionId, confirmed_stack_id: stackId, skill_snapshot_id: snapshotId,
    role_id: roleId } = eligibility ?? {};
  const [summary, setSummary] = useState(null);
  const [failed, setFailed] = useState(false);
  const [request, setRequest] = useState(0);
  useEffect(() => {
    if (!revisionId) return undefined;
    const controller = new AbortController();
    const options = { signal: controller.signal };
    Promise.all([
      apiClient.get(profilePath, options),
      apiClient.get(`${profilePath}/drafts/${encodeURIComponent(revisionId)}`, options),
      apiClient.get(`/api/internships-v2/frameworks/${encodeURIComponent(roleId)}`, options),
    ]).then(([{ data: { finalized } }, { data: revision }, { data: framework }]) => {
      if (controller.signal.aborted) return;
      const stack = revision.candidates.find(candidate => candidate.id === finalized?.candidate_id
        && candidate.fingerprint === finalized.fingerprint);
      if (!stack || finalized.revision.id !== revisionId || finalized.confirmed_stack_id !== stackId
        || finalized.snapshot_id !== snapshotId || framework.role_id !== roleId) throw new Error("Internship details changed.");
      setSummary({ finalized, technologies: stack.submitted_choices.map(choice => choice.technology), sprints: framework.sprints });
    }).catch(() => { if (!controller.signal.aborted) setFailed(true); });
    return () => controller.abort();
  }, [revisionId, stackId, snapshotId, roleId, request]);

  function reload() {
    setFailed(false);
    setRequest(value => value + 1);
  }
  return { summary, failed, reload };
}

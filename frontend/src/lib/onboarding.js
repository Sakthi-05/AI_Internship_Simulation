import { profilePath, studentPath } from "./phaseOne";

export { studentPath };
export const configurationPath = profilePath + "/configuration";
export const careerGoalPath = profilePath + "/career-goal/validate";
export const popularStacksPath = domain => `${profilePath}/domains/${encodeURIComponent(domain)}/popular-stacks`;

export const skillGroups = [
  ["CRITICAL", "Mandatory skills"],
  ["INTERMEDIATE", "Secondary skills"],
  ["OPTIONAL", "Optional skills"],
];

export const isRatingStage = action => ["rate_skills", "finalize_profile"].includes(action);

export function confirmedRatingDraft(configuration) {
  const draft = configuration?.draft;
  return configuration && !configuration.draft_stale && isRatingStage(configuration.next_action)
    && draft?.confirmed && draft.candidate_id && draft.validation_id && draft.expected_version && draft.skills?.length
    ? draft : null;
}

export const ratingScope = draft => draft && JSON.stringify([draft.revision_id, draft.candidate_id, draft.validation_id]);

export const onboardingSteps = [
  { title: "Student profile", actions: ["validate_career_goal"] },
  { title: "Domain & stack", actions: ["select_domain", "select_stack", "confirm_stack"] },
  { title: "Skill ratings", actions: ["rate_skills"] },
  { title: "Review & confirm", actions: ["finalize_profile"] },
];

const demoPrefix = /^\[Synthetic demo\]\s*/i;

export const displayStudentTitle = value => value?.replace(demoPrefix, "");

export function isDemoAccount(auth, projectTitle) {
  return demoPrefix.test(auth?.fullName ?? "") || demoPrefix.test(projectTitle ?? "")
    || /^demo-[a-z0-9-]+@example\.invalid$/i.test(auth?.email ?? "");
}

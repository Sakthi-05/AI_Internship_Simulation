import { expect, test } from "@playwright/test";

const configPath = "/api/students/me/technical-profile-v2/configuration";
const finalPath = configPath + "/finalize";
const heading = { name: "Review your profile" };
const consent = page => page.getByRole("checkbox", { name: /I have reviewed my information/ });
const confirm = page => page.getByRole("button", { name: "Confirm & continue" });
const scale = ["Beginner", "Basic", "Intermediate", "Proficient", "Advanced"].map((label, index) => ({ value: index + 1, label }));
const skills = Array.from({ length: 12 }, (_, index) => ({
  id: `skill-${index}`, name: index === 0 ? "Implement reusable interface components with responsive state and accessible validation" : `Approved skill ${index + 1}`,
  importance: ["CRITICAL", "INTERMEDIATE", "OPTIONAL"][Math.floor(index / 4)],
}));
const technologies = [
  { technology_id: "react", technology_label: "React" },
  { technology_id: "javascript", technology_label: "JavaScript" },
];

async function fixture(page, full = true) {
  const approved = full ? skills : skills.slice(0, 2);
  const state = { posts: [], requests: [], hold: null, failure: 0, profileFailure: false, finalized: null,
    failHandoff: false,
    profile: { full_name: "Sam Example", career_goal: "I want to develop accessible web interfaces and build reusable components that remain easy to maintain across larger applications.",
      ...(full ? { college: "Example College", degree: "BSc Software Engineering", year_of_study: 3 } : {}) },
    draft: { revision_id: "revision", candidate_id: "candidate", validation_id: "validation", expected_version: "v1",
      confirmed: true, status: "accepted", domain_id: "web_development", role_id: "frontend_developer",
      feedback: "React with JavaScript for browser interfaces.", technologies: [...technologies, technologies[0]], skills: approved,
      ratings: Object.fromEntries(approved.map(({ id }, index) => [id, index % 5 + 1])) } };
  await page.addInitScript(() => localStorage.setItem("aiwse:auth", JSON.stringify({
    token: "fixture", studentId: "fixture", role: "student", email: "local-stale@example.invalid",
  })));
  await page.route(url => url.pathname.startsWith("/api/"), async route => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    state.requests.push({ path, method: request.method() });
    const reply = json => route.fulfill({ json });
    if (path === configPath) {
      if (state.finalized && state.failHandoff) {
        state.failHandoff = false;
        return route.fulfill({ status: 503, json: { detail: "Configuration temporarily unavailable." } });
      }
      return reply({
        next_action: state.finalized ? "prepare_baseline" : "finalize_profile", finalized: state.finalized,
        goal_approved: true, career_goal_review: { status: "approved" }, rating_scale: scale,
        draft: state.finalized ? null : state.draft,
      });
    }
    if (path === "/api/students/me") {
      if (state.profileFailure) return route.fulfill({ status: 503, json: { detail: "Profile temporarily unavailable." } });
      return reply(state.profile);
    }
    if (path === "/api/auth/me") return reply({ email: "sam@example.invalid" });
    if (path === "/api/technical-catalogue") return reply({
      domains: [{ id: "web_development", name: "Web Development", active: true }],
      roles: [{ id: "frontend_developer", name: "Frontend Developer" }],
    });
    if (path.endsWith("/popular-stacks")) return reply({ domain_id: "web_development", stacks: [] });
    if (path === "/api/baseline-v2/status") return reply({ attempt: null, blockers: [], eligible_to_prepare: true, legacy_unfinished_ids: [] });
    if (path === finalPath) {
      const body = request.postDataJSON();
      state.posts.push(body);
      if (state.hold) await state.hold;
      if (state.failure) return route.fulfill({ status: state.failure, json: { detail: "Temporary finalisation failure." } });
      expect(body).toEqual({ candidate_id: "candidate", validation_id: "validation", expected_version: state.draft.expected_version });
      state.finalized = { revision: { id: "revision", status: "finalized" }, candidate_id: "candidate", validation_id: "validation" };
      return reply(state.finalized);
    }
    throw Error(`Unexpected API request ${request.method()} ${path}`);
  });
  return state;
}

test("reviews the authoritative 12-skill configuration, edits each section and explicitly finalises once", async ({ page }, info) => {
  const state = await fixture(page);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/");
  await expect(page.getByRole("heading", heading)).toBeVisible();
  await expect(page.getByText("sam@example.invalid")).toBeVisible();
  await expect(page.getByText("BSc Software Engineering")).toBeVisible();
  await expect(page.getByText("Validated", { exact: true })).toBeVisible();
  await expect(page.getByText("Self-reported proficiency · 12 of 12 skills rated")).toBeVisible();
  await expect(page.getByRole("list", { name: "Approved technologies" }).getByRole("listitem")).toHaveCount(2);
  await expect(page.getByText("24 questions · 30 minutes")).toBeVisible();
  await expect(consent(page)).not.toBeChecked();
  await expect(confirm(page)).toBeDisabled();
  await page.screenshot({ path: info.outputPath("review-desktop-complete-profile-disabled.png"), fullPage: true });
  for (const width of [1440, 1280, 1024, 768, 390]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
    if (width === 390) await page.screenshot({ path: info.outputPath("review-mobile-twelve-skills.png"), fullPage: true });
  }
  await page.setViewportSize({ width: 1440, height: 1000 });
  await consent(page).check();
  await page.getByRole("button", { name: "Edit student profile" }).click();
  await expect(page.getByLabel("College")).toHaveValue("Example College");
  await page.getByRole("button", { name: "Back", exact: true }).click();
  await expect(consent(page)).not.toBeChecked();
  await page.getByRole("button", { name: "Edit domain & technology stack" }).click();
  await expect(page.getByRole("heading", { name: "Domain & technology stack" })).toBeVisible();
  await page.getByRole("button", { name: "Continue", exact: true }).click();
  await expect(page.getByRole("heading", heading)).toBeVisible();
  await page.getByRole("button", { name: "Edit skill ratings" }).click();
  await expect(page.getByRole("radio", { checked: true })).toHaveCount(12);
  await page.reload();
  await consent(page).check();
  await expect(confirm(page)).toBeEnabled();
  await page.screenshot({ path: info.outputPath("review-desktop-enabled.png"), fullPage: true });
  let release;
  state.hold = new Promise(resolve => { release = resolve; });
  await confirm(page).click();
  await expect(page.getByRole("button", { name: "Confirming profile..." })).toBeDisabled();
  await expect(page.getByRole("button", { name: "Edit student profile" })).toBeDisabled();
  await expect.poll(() => state.posts.length).toBe(1);
  await page.screenshot({ path: info.outputPath("review-desktop-finalising.png"), fullPage: true });
  release();
  await expect(page.getByRole("button", { name: "Start assessment" })).toBeVisible();
  expect(state.requests.filter(item => item.method !== "GET")).toEqual([{ path: finalPath, method: "POST" }]);
});

test("omits optional fields, recovers from profile and submit errors, and resets stale acknowledgement", async ({ page }, info) => {
  const state = await fixture(page, false);
  state.profileFailure = true;
  await page.goto("/");
  await expect(page.getByRole("alert")).toContainText("Profile temporarily unavailable");
  state.profileFailure = false;
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByText("sam@example.invalid")).toBeVisible();
  for (const label of ["College", "Degree", "Year of study", "Optional skills", "Secondary skills"]) {
    await expect(page.getByText(label, { exact: true })).toHaveCount(0);
  }
  await page.screenshot({ path: info.outputPath("review-optional-fields-omitted.png"), fullPage: true });
  await consent(page).check();
  state.draft.expected_version = "v2";
  state.profile.full_name = "Updated Example";
  await confirm(page).click();
  await expect(page.getByRole("alert")).toContainText("Your saved information changed");
  await expect(page.getByText("Updated Example")).toBeVisible();
  await expect(consent(page)).not.toBeChecked();
  expect(state.posts).toHaveLength(0);
  await consent(page).check();
  state.failure = 503;
  await confirm(page).click();
  await expect(page.getByRole("alert")).toContainText("Your saved information is still available");
  await expect(confirm(page)).toBeEnabled();
  await page.screenshot({ path: info.outputPath("review-finalisation-error.png"), fullPage: true });
  state.failure = 0;
  await confirm(page).click();
  await expect(page.getByRole("button", { name: "Start assessment" })).toBeVisible();
  expect(state.posts).toHaveLength(2);
});

test("requires new acknowledgement after a write conflict and retries only the final handoff", async ({ page }) => {
  const state = await fixture(page, false);
  state.failure = 409;
  await page.goto("/");
  await consent(page).check();
  await confirm(page).click();
  await expect(page.getByRole("alert")).toContainText("Review the refreshed details");
  await expect(consent(page)).not.toBeChecked();
  expect(state.posts).toHaveLength(1);
  state.failure = 0;
  state.failHandoff = true;
  await consent(page).check();
  await confirm(page).click();
  await page.getByRole("button", { name: "Refresh setup" }).click();
  await expect(page.getByRole("button", { name: "Start assessment" })).toBeVisible();
  expect(state.posts).toHaveLength(2);
});

import { expect, test } from "@playwright/test";

const profilePath = "/api/students/me";
const configPath = profilePath + "/technical-profile-v2/configuration";
const goalPath = profilePath + "/technical-profile-v2/career-goal/validate";
const personal = {
  full_name: "Taylor Morgan", college: "Northbridge College", degree: "BSc Computer Science",
  year_of_study: 3, career_goal: "I want to build reliable web applications.",
};
const email = "taylor.morgan@example.invalid";
const profileHeading = { name: "Student profile", exact: true };
const action = { name: "Validate & continue", exact: true };

async function mockProfile(page, initial = {}) {
  const state = {
    profile: { ...personal, ...initial }, review: null, nextAction: "validate_career_goal",
    result: "approved", calls: [], holdApproval: null, save: null,
  };
  await page.addInitScript(({ email }) => localStorage.setItem("aiwse:auth", JSON.stringify({
    token: "profile-test-token", studentId: "profile-test-student", role: "student", fullName: "Taylor Morgan", email,
  })), { email });
  await page.route(url => url.pathname.startsWith("/api/"), async route => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    state.calls.push([request.method(), path]);
    if (path === configPath) {
      if (state.nextAction === "select_domain" && state.holdApproval) await state.holdApproval;
      return route.fulfill({ json: {
        career_goal_review: state.review, goal_approved: state.review?.status === "approved",
        next_action: state.nextAction, draft: null, finalized: null,
      } });
    }
    if (path === profilePath) {
      if (request.method() === "PUT") {
        const submitted = request.postDataJSON();
        expect(submitted).not.toHaveProperty("email");
        if (state.save) await state.save;
        if (submitted.career_goal !== state.profile.career_goal) state.review = null;
        state.profile = submitted;
      }
      return route.fulfill({ json: state.profile });
    }
    if (path === goalPath) {
      if (state.result === "unavailable") {
        return route.fulfill({ status: 503, json: { detail: { code: "PROVIDER_UNAVAILABLE", retryable: true } } });
      }
      if (!state.review) {
        state.review = {
          status: state.result,
          feedback: {
            approved: "Your goal describes a clear technical career direction.",
            rejected: "This goal does not describe a technical career.",
            requires_clarification: "Tell us what kind of technology you want to work with.",
          }[state.result],
          reason: state.result === "approved" ? null : "The career direction needs more detail.",
        };
      }
      if (state.review.status === "approved") state.nextAction = "select_domain";
      return route.fulfill({ json: state.review });
    }
    if (path === "/api/internships-v2/current") return route.fulfill({ json: { id: "existing-workspace" } });
    if (path === "/api/technical-catalogue") return route.fulfill({ json: { domains: [], roles: [] } });
    if (path === "/api/internships-v2/history") return route.fulfill({ json: [] });
    if (path.startsWith("/api/internships-v2/workspaces/")) return route.fulfill({ status: 404, json: { detail: "Fixture" } });
    throw new Error(`Unexpected API call ${request.method()} ${path}`);
  });
  return state;
}

test("renders the saved profile at all target widths", async ({ page }, testInfo) => {
  const state = await mockProfile(page);
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  for (const width of [1440, 1280, 1024, 768, 390]) {
    await page.setViewportSize({ width, height: width === 390 ? 844 : 1000 });
    await page.goto("/");
    await expect(page.getByRole("heading", profileHeading)).toBeVisible();
    await expect(page.getByLabel("Full name")).toHaveValue(personal.full_name);
    await expect(page.getByLabel("Email address")).toHaveValue(email);
    await expect(page.getByLabel("Email address")).toHaveAttribute("readonly", "");
    await expect(page.getByLabel("Degree")).toHaveValue(personal.degree);
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
    if (width === 1440 || width === 390) {
      await page.evaluate(() => document.fonts.ready);
      await page.screenshot({ path: testInfo.outputPath(width === 390 ? "student-profile-mobile.png" : "student-profile-desktop.png"), fullPage: true });
    }
  }
  expect(state.calls.every(([, path]) => [configPath, profilePath].includes(path))).toBeTruthy();
  expect(errors).toEqual([]);
});

test("validates, recovers from review outcomes, and resumes the authorised stage", async ({ page }, testInfo) => {
  const state = await mockProfile(page, { full_name: "", career_goal: "" });
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/");
  const submit = page.getByRole("button", action);
  await submit.click();
  await expect(page.getByText("Enter your full name.")).toBeVisible();
  await expect(page.getByText("Describe your career goal.")).toBeVisible();
  await expect(page.getByLabel("Full name")).toBeFocused();
  expect(state.calls.some(([method]) => method === "PUT")).toBeFalsy();
  await page.getByLabel("Full name").fill("Taylor Morgan");
  await page.getByLabel("College").fill("");
  await page.getByLabel("Degree").fill("");
  await page.getByLabel("Year of study").selectOption("");

  for (const [result, goal, feedback] of [
    ["rejected", "I want to become a chef.", "This goal does not describe a technical career."],
    ["requires_clarification", "I would like to do something.", "Tell us what kind of technology you want to work with."],
    ["unavailable", "I want to explore software development.", "Career goal validation is temporarily unavailable. Please try again."],
  ]) {
    state.result = result;
    await page.getByLabel("Career goal").fill(goal);
    await submit.click();
    await expect(page.getByText(feedback, { exact: true })).toBeVisible();
    await expect(page.getByLabel("Career goal")).toHaveValue(goal);
    await page.screenshot({ path: testInfo.outputPath(result === "unavailable" ? "profile-retry.png" : `profile-${result}.png`), fullPage: true });
  }
  expect(state.profile).toMatchObject({ college: null, degree: null, year_of_study: null });
  await page.getByLabel("College").fill("Updated College");
  await page.getByLabel("Degree").fill("BSc");
  await page.getByLabel("Year of study").selectOption("2");
  state.result = "approved";
  let releaseSave;
  let releaseApproval;
  state.save = new Promise(resolve => { releaseSave = resolve; });
  state.holdApproval = new Promise(resolve => { releaseApproval = resolve; });
  const start = state.calls.filter(([method]) => method === "PUT").length;
  await submit.click();
  await expect(page.getByRole("button", { name: "Saving profile..." })).toBeDisabled();
  await page.locator("form").evaluate(form => form.requestSubmit());
  await expect.poll(() => state.calls.filter(([method]) => method === "PUT").length).toBe(start + 1);
  releaseSave();
  await expect(page.getByText("Your goal describes a clear technical career direction.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Validating career goal..." })).toBeDisabled();
  await page.screenshot({ path: testInfo.outputPath("profile-approved.png"), fullPage: true });
  releaseApproval();
  await expect(page.getByRole("heading", { name: "Domain & technology stack" })).toBeVisible();
  expect(state.profile).toMatchObject({ college: "Updated College", degree: "BSc", year_of_study: 2 });
  await page.reload();
  await expect(page.getByRole("heading", { name: "Domain & technology stack" })).toBeVisible();
  await page.getByRole("button", { name: "Back to student profile" }).click();
  await expect(page.getByText("Approved", { exact: true })).toBeVisible();
  await page.getByLabel("Degree").fill("BSc Computing");
  await expect(page.getByText("Approved", { exact: true })).toBeVisible();
  await page.getByLabel("Career goal").fill("I would like to learn data analysis.");
  await expect(page.getByText("Approved", { exact: true })).toHaveCount(0);
  expect(state.calls.some(([, path]) => path.includes("/drafts"))).toBeFalsy();
});

test("resumes an active v2 internship without reading the onboarding profile", async ({ page }) => {
  const state = await mockProfile(page);
  state.nextAction = "resume_internship";
  await page.goto("/");
  await expect(page).toHaveURL(/\/internships\?workspace=existing-workspace$/);
  expect(state.calls.some(([, path]) => path === profilePath || path.includes("/drafts"))).toBeFalsy();
});

test("registers and saves through the real profile API and Gemini", async ({ page }) => {
  test.skip(process.env.PROFILE_LIVE !== "1", "Requires disposable backend with live Gemini");
  const calls = [];
  page.on("request", request => calls.push(new URL(request.url()).pathname));
  await page.goto("/register");
  await page.getByLabel("Full name").fill("Live Browser Student");
  await page.getByLabel("Email address").fill(`profile-verification-${Date.now()}@example.invalid`);
  await page.getByLabel("Password", { exact: true }).fill("Disposable-test-password");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", profileHeading)).toBeVisible();
  await expect(page.getByLabel("Full name")).toHaveValue("Live Browser Student");
  await page.getByLabel("College").fill("Example College");
  await page.getByLabel("Year of study").selectOption("3");
  await page.getByLabel("Career goal").fill("I want to explore software development and learn to build backend web applications.");
  await page.getByRole("button", action).click();
  await expect(page.getByRole("heading", { name: "Domain & technology stack" })).toBeVisible({ timeout: 85000 });
  await page.reload();
  await page.getByRole("button", { name: "Back to student profile" }).click();
  await expect(page.getByLabel("College")).toHaveValue("Example College");
  await expect(page.getByText("Approved", { exact: true })).toBeVisible();
  expect(calls).toContain(goalPath);
  expect(calls.every(path => !path.includes("/drafts"))).toBeTruthy();
});

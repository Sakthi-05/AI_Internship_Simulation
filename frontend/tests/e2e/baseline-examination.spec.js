import { chromium, expect, test } from "@playwright/test";

const base = "/api/baseline-v2";
const questions = Array.from({ length: 24 }, (_, i) => ({
  id: `q${i}`, order: i + 1, primary_skill_id: "api",
  prompt: i ? `Persisted question ${i + 1}` : "Read this example.\n```python\nif ready:\n    return response\n```",
  options: ["A", "B", "C", "D"].map(id => ({ id, text: `Option ${id}` })),
}));
const radio = (page, id) => page.getByRole("radio", { name: `Option ${id}`, exact: true });

test("disposable backend countdown expires naturally and restores persisted results", async ({ page, baseURL }, info) => {
  const { BASELINE_LIVE_TEST_URL: api, BASELINE_LIVE_TEST_AUTH: session, BASELINE_LIVE_TEST_EMAIL: email } = process.env;
  test.skip(!api || !session, "Run via the disposable PostgreSQL baseline browser integration fixture");
  await page.addInitScript(auth => localStorage.setItem("aiwse:auth", auth), session);
  const errors = [];
  async function connect(browserPage) {
    browserPage.on("pageerror", failure => errors.push(failure.message));
    await browserPage.route(url => url.pathname.startsWith("/api/"), async route => {
      const url = new URL(route.request().url());
      const response = await route.fetch({ url: api + url.pathname + url.search });
      await route.fulfill({ response });
    });
  }
  await connect(page);
  await page.goto("/");
  const timer = page.getByRole("timer");
  await expect(timer).toBeVisible();
  await expect(timer).toHaveText(/0:[0-5][0-9] remaining/);
  await expect(page.getByRole("heading", { name: "Assessment time has ended" })).toBeVisible();
  await page.screenshot({ path: info.outputPath("backend-countdown-finalization.png"), fullPage: true });
  await expect(page.getByRole("heading", { name: "Your assessment results" })).toBeVisible();
  await expect(page.locator(".result-counts dd")).toHaveText(["24", "1", "0", "23"]);
  await page.reload();
  await expect(page.getByRole("heading", { name: "Your assessment results" })).toBeVisible();
  const storageState = await page.context().storageState();
  await page.close();
  const restarted = await chromium.launch({ channel: "msedge" });
  try {
    const context = await restarted.newContext({ baseURL, storageState });
    const restored = await context.newPage();
    await connect(restored);
    await restored.goto("/");
    await expect(restored.getByRole("heading", { name: "Your assessment results" })).toBeVisible();
    await restored.getByRole("button", { name: "Sign out" }).click();
    await restored.getByLabel("Email address").fill(email);
    await restored.getByLabel("Password", { exact: true }).fill("Disposable-test-password");
    await restored.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(restored.getByRole("heading", { name: "Your assessment results" })).toBeVisible();
    await restored.getByRole("button", { name: "Continue to internships" }).click();
    await expect(restored).toHaveURL(/\/internships$/);
  } finally { await restarted.close(); }
  expect(errors).toEqual([]);
});

async function setup(page, minutes = 20, historical = false) {
  const deadline = Date.now() + minutes * 60000;
  const saved = new Map();
  const state = { writes: [], fail: false, hold: null, interrupted: false, finalized: false, serverShift: 0,
    holdResult: null, failResult: false, continued: false, holdSubmit: null };
  const breakdown = { correct: 0, total: 24, incorrect: 0, unanswered: 24 };
  const result = { attempt_id: "attempt", profile_revision_id: "revision", scoring_version: historical ? "2.0.0" : "3.0.0", score: {
    raw: breakdown, weighted_earned: 0, weighted_maximum: 48, weighted_percentage: 0, initial_difficulty: "BEGINNER",
    classification_explanation: "Fixture result", complexity: {}, importance: {}, skill_observations: [], review: [],
  } };
  await page.addInitScript(() => localStorage.setItem("aiwse:auth", JSON.stringify({ token: "fixture", studentId: "fixture", role: "student" })));
  await page.route(url => url.pathname.startsWith("/api/"), async route => {
    const path = new URL(route.request().url()).pathname;
    const reply = json => route.fulfill({ json });
    if (path.endsWith("/configuration")) return reply({
      next_action: state.finalized ? "check_internship_eligibility" : "prepare_baseline",
      pending_baseline_result_id: state.finalized && !state.continued ? "attempt" : null, finalized: {
      revision: { id: "revision", status: "finalized", domain_label: "Web Development", role_label: "Backend Developer" },
      skills: [{ id: "api", name: "API development" }],
    } });
    if (path === base + "/status") {
      const now = Date.now() + state.serverShift;
      if (now >= deadline) state.finalized = true;
      return reply({ blockers: [], attempt: { id: "attempt", status: state.finalized ? "finalized" : "started",
        assessment_version: historical ? "baseline-v2.2" : "baseline-v2.3", question_count: 24,
        server_time: new Date(now).toISOString(), deadline_at: new Date(deadline).toISOString(),
        questions: state.finalized ? [] : questions, saved_answers: state.finalized ? [] : [...saved.values()] } });
    }
    if (path === base + "/attempt/result") {
      await state.holdResult;
      if (state.failResult) return route.fulfill({ status: 503, json: { detail: "Fixture unavailable" } });
      return reply(result);
    }
    if (path === base + "/attempt/result/continue") {
      state.continued = true;
      return route.fulfill({ status: 204 });
    }
    if (path.endsWith("/eligibility")) return reply({ role_id: "backend_developer" });
    if (path.endsWith("/history") || path.endsWith("/blueprints")) return reply([]);
    if (path.includes("/answers/")) {
      const id = path.split("/").at(-1);
      const data = route.request().postDataJSON();
      state.writes.push({ id, ...data });
      expect(data.expected_saved_at).toBe(saved.get(id)?.saved_at ?? null);
      await state.hold;
      if (state.fail) return route.abort();
      const answer = { question_id: id, selected_option_id: data.option_id, saved_at: new Date().toISOString() };
      saved.set(id, answer);
      return reply(answer);
    }
    if (path === base + "/attempt/submit") {
      state.writes.push("submit");
      await state.holdSubmit;
      state.finalized = true;
      return state.interrupted ? route.abort() : reply(result);
    }
    throw Error(`Unexpected endpoint ${path}`);
  });
  return state;
}

for (const action of ["save", "submit"]) {
  test(`deadline reconciles during a pending ${action}`, async ({ page }) => {
    const state = await setup(page, 4);
    state.serverShift = 200000;
    const errors = [];
    page.on("pageerror", failure => errors.push(failure.message));
    await page.goto("/");
    await expect(page.getByRole("timer")).toHaveAttribute("data-warning", "critical");
    let release;
    const pending = new Promise(resolve => { release = resolve; });
    try {
      if (action === "save") {
        state.hold = pending;
        state.fail = true;
        await radio(page, "A").check();
      } else {
        state.holdSubmit = pending;
        state.interrupted = true;
        await page.getByRole("button", { name: "Submit assessment" }).click();
        await page.getByRole("button", { name: "Confirm submission" }).click();
      }
      await expect.poll(() => state.writes.length).toBe(1);
      state.serverShift = 250000;
      await page.clock.install();
      await page.clock.fastForward(50000);
      await expect(page.getByRole("heading", { name: "Assessment time has ended" })).toBeVisible();
      await expect(page.getByRole("radio")).toHaveCount(0);
    } finally { release(); }
    await expect(page.getByRole("heading", { name: "Your assessment results" })).toBeVisible();
    expect(state.writes).toHaveLength(1);
    expect(errors).toEqual([]);
  });
}

test("navigates, serializes saves, recovers failures, and submits a partial attempt", async ({ page }, info) => {
  const state = await setup(page);
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Question 1 of 24" })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Question navigation" }).getByRole("button")).toHaveCount(24);
  await expect(page.getByText("API development")).toBeVisible();
  await expect(page.locator("pre code")).toHaveText("if ready:\n    return response\n");
  await expect(page.getByRole("button", { name: "Previous question" })).toBeDisabled();
  let release;
  state.hold = new Promise(resolve => { release = resolve; });
  await radio(page, "A").check();
  await expect(radio(page, "B")).toBeDisabled();
  await page.getByRole("button", { name: "Next question" }).click();
  await expect(radio(page, "B")).toBeDisabled();
  release();
  await expect(page.getByText("1 of 24 answered")).toBeVisible();
  await page.getByRole("button", { name: "Previous question" }).click();
  await radio(page, "B").check();
  await expect(page.getByText("Response saved.")).toBeVisible();
  await page.getByRole("button", { name: "Clear response" }).click();
  await expect(page.getByText("0 of 24 answered")).toBeVisible();
  state.fail = true;
  await radio(page, "C").check();
  await expect(page.getByRole("alert")).toContainText("could not be saved");
  await expect(page.getByRole("button", { name: "Submit assessment" })).toBeDisabled();
  state.fail = false;
  await page.getByRole("button", { name: "Retry save" }).click();
  await expect(page.getByText("1 of 24 answered")).toBeVisible();
  await page.reload();
  await expect(radio(page, "C")).toBeChecked();
  await expect(page.getByRole("button", { name: "Question 1, answered" })).toHaveAttribute("aria-current", "step");
  for (const width of [1440, 1280, 1024, 768, 390]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
    if ([1440, 390].includes(width)) await page.screenshot({ path: info.outputPath(`exam-${width}.png`), fullPage: true });
  }
  await page.getByRole("button", { name: "Question 24, unanswered" }).click();
  await page.getByRole("button", { name: "Review submission" }).click();
  await expect(page.getByRole("dialog")).toContainText("1 answered · 23 unanswered");
  await page.screenshot({ path: info.outputPath("confirmation.png"), fullPage: true });
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).not.toBeVisible();
  state.interrupted = true;
  await page.getByRole("button", { name: "Submit assessment" }).click();
  await page.getByRole("button", { name: "Confirm submission" }).click();
  await expect(page.getByRole("heading", { name: "Your assessment results" })).toBeVisible();
  expect(state.writes.filter(write => write === "submit")).toHaveLength(1);
});

test("warns about time and reconciles expiry of a historical attempt without submitting twice", async ({ page }, info) => {
  const state = await setup(page, 4, true);
  await page.goto("/");
  await expect(page.getByRole("timer")).toHaveAttribute("data-warning", "low");
  await page.screenshot({ path: info.outputPath("timer-amber.png"), fullPage: true });
  state.serverShift = 200000;
  await page.reload();
  await expect(page.getByRole("timer")).toHaveAttribute("data-warning", "critical");
  await page.screenshot({ path: info.outputPath("timer-red.png"), fullPage: true });
  await page.getByRole("button", { name: "Submit assessment" }).click();
  state.serverShift = 250000;
  let release;
  state.holdResult = new Promise(resolve => { release = resolve; });
  const errors = [];
  page.on("pageerror", failure => errors.push(failure.message));
  await page.clock.install();
  await page.clock.fastForward(50000);
  await expect(page.getByRole("heading", { name: "Assessment time has ended" })).toBeVisible();
  await page.screenshot({ path: info.outputPath("timeout-finalization.png"), fullPage: true });
  state.failResult = true;
  release();
  await expect(page.getByRole("heading", { name: "Unable to load your assessment results" })).toBeVisible();
  await page.screenshot({ path: info.outputPath("timeout-recovery.png"), fullPage: true });
  state.failResult = false;
  await page.getByRole("button", { name: "Retry loading results" }).click();
  await expect(page.getByRole("heading", { name: "Your assessment results" })).toBeVisible();
  await page.screenshot({ path: info.outputPath("timeout-results.png"), fullPage: true });
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Your assessment results" })).toBeVisible();
  await expect(page.getByRole("radio")).toHaveCount(0);
  expect(state.writes).toEqual([]);
  expect(errors).toEqual([]);
  await page.getByRole("button", { name: "Continue to internships" }).click();
  await expect(page).toHaveURL(/\/internships$/);
  await page.goto("/");
  await expect(page).toHaveURL(/\/internships$/);
});

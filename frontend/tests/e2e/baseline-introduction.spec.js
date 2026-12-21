import { expect, test } from "@playwright/test";

const base = "/api/baseline-v2";
const title = { name: "Assess your technical skills" };
const acknowledge = page => page.getByRole("checkbox", { name: /I have read the instructions/ });
const start = page => page.getByRole("button", { name: "Start assessment" });

async function setup(page, mode) {
  const finalized = {
    revision: { id: "revision", status: "finalized", domain_label: "Web Development", role_label: "Backend Developer" },
    skills: Array.from({ length: 12 }, (_, i) => ({ id: `skill-${i}`, name: `Approved implementation skill ${i + 1}`, self_rating: 3 })),
  };
  const attempt = {
    id: "attempt", status: "ready", question_count: 24, duration_seconds: 1800, assessment_version: "baseline-v2.3",
    server_time: new Date().toISOString(), started_at: null, deadline_at: null, questions: [], saved_answers: [],
  };
  const state = { attempt: mode === "prepared" ? attempt : null, calls: [], hold: null };
  await page.addInitScript(() => localStorage.setItem("aiwse:auth", JSON.stringify({
    studentId: "fixture", token: "fixture", role: "student",
  })));
  await page.route(url => url.pathname.startsWith("/api/"), async route => {
    const path = new URL(route.request().url()).pathname;
    const method = route.request().method();
    const reply = json => route.fulfill({ json });
    if (path.endsWith("/configuration")) return reply({ next_action: "prepare_baseline", goal_approved: true, finalized });
    if (path === base + "/status") return reply({ attempt: state.attempt, blockers: [], legacy_unfinished_ids: [],
      eligible_to_prepare: !state.attempt || state.attempt.status === "generation_failed" });
    state.calls.push(path);
    expect(method).toBe("POST");
    if (path === base + "/prepare") {
      await state.hold;
      state.attempt = { ...attempt, status: "generation_failed" };
      return reply(state.attempt);
    }
    if (path === base + "/attempt/retry") {
      state.attempt = attempt;
      return reply(attempt);
    }
    if (path === base + "/attempt/start") {
      expect(state.attempt.started_at).toBeNull();
      state.attempt = { ...attempt, status: "started", started_at: new Date().toISOString(),
        deadline_at: new Date(Date.now() + 1800000).toISOString(), answered_count: 0, unanswered_count: 24,
        questions: [{ id: "q", prompt: "Persisted examination question", options: [{ id: "A", text: "An answer" }] }] };
      if (mode === "prepared") return route.abort();
      return reply(state.attempt);
    }
    throw new Error(`Unexpected request: ${path}`);
  });
  return state;
}

test("acknowledges, prepares, retries, and starts only after verification", async ({ page }, info) => {
  const state = await setup(page);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/");
  await expect(page.getByRole("heading", title)).toBeVisible();
  await expect(page.getByRole("list", { name: "Approved skills" }).getByRole("listitem")).toHaveCount(12);
  await expect(start(page)).toBeDisabled();
  expect(state.calls).toEqual([]);
  for (const width of [1440, 1280, 1024, 768, 390]) {
    await page.setViewportSize({ width, height: 1000 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
    if ([1440, 390].includes(width)) await page.screenshot({ path: info.outputPath(`intro-${width}.png`), fullPage: true });
  }
  await page.setViewportSize({ width: 1440, height: 1000 });
  await acknowledge(page).focus();
  await page.keyboard.press("Space");
  await expect(start(page)).toBeEnabled();
  let release;
  state.hold = new Promise(resolve => { release = resolve; });
  await start(page).click();
  await expect(page.getByRole("heading", { name: "Preparing your assessment" })).toBeVisible();
  await expect(page.getByText("Your assessment timer has not started.")).toBeVisible();
  await expect(start(page)).toBeDisabled();
  await expect(page.getByRole("radio")).toHaveCount(0);
  await page.screenshot({ path: info.outputPath("preparing.png"), fullPage: true });
  release();
  await expect(page.getByRole("alert")).toContainText("could not be prepared");
  await page.screenshot({ path: info.outputPath("preparation-error.png"), fullPage: true });
  await page.getByRole("button", { name: "Retry preparation" }).click();
  await expect(page.getByText(/Persisted examination question/)).toBeVisible();
  expect(state.calls).toEqual([base + "/prepare", base + "/attempt/retry", base + "/attempt/start"]);
});

test("reuses prepared questions, recovers an interrupted start, and resumes the same deadline", async ({ page }, info) => {
  const state = await setup(page, "prepared");
  await page.goto("/");
  await expect(page.getByText("Your assessment is ready. Your timer has not started.")).toBeVisible();
  await page.screenshot({ path: info.outputPath("ready.png"), fullPage: true });
  await acknowledge(page).check();
  await start(page).click();
  await expect(page.getByText(/Persisted examination question/)).toBeVisible();
  const deadline = state.attempt.deadline_at;
  await page.reload();
  await expect(page.getByText(/Persisted examination question/)).toBeVisible();
  await expect(page.getByText(/remaining$/)).toBeVisible();
  expect(state.attempt.deadline_at).toBe(deadline);
  expect(state.calls).toEqual([base + "/attempt/start"]);
});

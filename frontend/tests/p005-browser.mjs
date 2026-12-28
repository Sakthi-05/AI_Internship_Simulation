import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { chromium, expect } from "@playwright/test";

const cases = JSON.parse(readFileSync(process.env.P005_BROWSER_FIXTURES, "utf8"));
const origin = process.env.M1_BASE_URL;
const api = process.env.VITE_API_BASE_URL;
assert.equal(api, "http://127.0.0.1:8008");
assert.match(origin, /^http:\/\/127\.0\.0\.1:\d+$/);
assert.equal(cases.length, 10);
const browser = await chromium.launch({ channel: "msedge" });
const failures = [];
try {
  for (const [index, { role, mode, email, skills }] of cases.entries()) {
    const context = await browser.newContext({ baseURL: origin });
    const page = await context.newPage();
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    try {
      const login = async account => {
        await page.getByLabel("Email address").fill(account);
        await page.getByLabel("Password", { exact: true }).fill("Disposable-test-password");
        await page.getByRole("button", { name: "Sign in", exact: true }).click();
      };
      await page.goto("/login");
      await login(email);
      const acknowledged = page.getByRole("checkbox", { name: /I have read the instructions/ });
      await acknowledged.check();
      const start = page.waitForResponse(res => /\/api\/baseline-v2\/[^/]+\/start$/.test(res.url()));
      await page.getByRole("button", { name: "Start assessment" }).click();
      if (index === 0) {
        await expect(page.getByRole("alert")).toContainText("could not be prepared");
        await expect(page.getByRole("timer")).toHaveCount(0);
        await page.getByRole("button", { name: "Retry preparation" }).click();
      }
      const attempt = await (await start).json();
      assert.equal(attempt.questions.length, 24);
      assert.equal(new Set(attempt.questions.map(question => question.id)).size, 24);
      assert.equal(new Set(attempt.questions.map(question => question.primary_skill_id)).size, skills);
      assert(attempt.questions.every(question => question.options.length === 4
        && !("correct_option_id" in question) && !("explanation" in question)));
      assert.equal(Date.parse(attempt.deadline_at) - Date.parse(attempt.started_at), 1800000);
      await expect(page.getByRole("timer")).toHaveText(/remaining$/);
      const question = (n, status) => page.getByRole("button", { name: `Question ${n}, ${status}`, exact: true });
      const selection = key => page.getByRole("radio", { name: `Fixture option ${key}`, exact: true });
      await selection("A").check();
      await expect(question(1, "answered")).toBeVisible();
      await page.getByRole("button", { name: "Next question" }).click();
      await selection("B").check();
      await expect(question(2, "answered")).toBeVisible();
      await page.reload();
      await question(1, "answered").click();
      await expect(selection("A")).toBeChecked();
      await question(2, "answered").click();
      await expect(selection("B")).toBeChecked();
      const auth = await page.evaluate(() => JSON.parse(localStorage.getItem("aiwse:auth")));
      assert(!JSON.stringify(await page.evaluate(() => ({ ...sessionStorage, ...localStorage }))).includes("correct_option_id"));
      const headers = { Authorization: `Bearer ${auth.token}` };
      const path = api + "/api/baseline-v2/" + attempt.id;
      const resumed = await (await page.request.get(path, { headers })).json();
      assert.equal(resumed.deadline_at, attempt.deadline_at);
      assert.equal((await page.request.get(path + "/result", { headers })).status(), 409);
      if (index === 0) {
        const other = await page.request.post(api + "/api/auth/login", {
          data: { email: cases[1].email, password: "Disposable-test-password" },
        });
        const otherHeaders = { Authorization: `Bearer ${(await other.json()).access_token}` };
        assert.equal((await page.request.get(path, { headers: otherHeaders })).status(), 404);
        assert.equal((await page.request.post(path + "/submit", { headers: otherHeaders })).status(), 404);
      }
      await page.getByRole("button", { name: "Submit assessment" }).click();
      const completed = page.waitForResponse(res => res.url() === path + "/submit");
      await page.getByRole("button", { name: "Confirm submission" }).click();
      const result = await (await completed).json();
      await expect(page.getByRole("heading", { name: "Your assessment results" })).toBeVisible();
      await expect(page.locator(".result-counts dd")).toHaveText(["24", "1", "1", "22"]);
      const mark = { FOUNDATIONAL: 1, APPLICATION: 2, ANALYTICAL: 3 };
      assert.equal(result.score.weighted_earned, mark[attempt.questions[0].complexity]);
      assert.equal(result.score.weighted_maximum, attempt.questions.reduce((sum, item) => sum + mark[item.complexity], 0));
      assert.equal(result.score.initial_difficulty, "BEGINNER");
      assert.deepEqual(await (await page.request.post(path + "/submit", { headers })).json(), result);
      await page.reload();
      await expect(page.getByRole("heading", { name: "Your assessment results" })).toBeVisible();
      await page.getByRole("button", { name: "Sign out" }).click();
      await login(email);
      await expect(page.getByRole("heading", { name: "Your assessment results" })).toBeVisible();
      await page.getByRole("button", { name: "Continue to internships" }).click();
      await expect(page).toHaveURL(/\/internships$/);
      assert.deepEqual(errors, []);
      console.log(JSON.stringify({ role, mode, skills, status: "passed", difficulty: result.score.initial_difficulty }));
    } catch (error) {
      failures.push(`${role}/${mode}`);
      console.error(JSON.stringify({ role, mode, error: error.message, errors }));
    } finally {
      await context.close();
    }
  }
} finally {
  await browser.close();
}
assert.deepEqual(failures, []);

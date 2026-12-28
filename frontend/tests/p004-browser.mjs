import assert from "node:assert/strict";
import { randomUUID } from "node:crypto";
import { chromium, expect } from "@playwright/test";

const origin = process.env.M1_BASE_URL;
const api = process.env.VITE_API_BASE_URL;
assert.match(origin, /^http:\/\/127\.0\.0\.1:\d+$/);
assert.match(api, /^http:\/\/127\.0\.0\.1:\d+$/);
const cases = [
  ["Frontend Developer", "frontend_developer", "web_development", "React frontend", "HTML, CSS, TypeScript, Angular"],
  ["Backend Developer", "backend_developer", "web_development", "Python backend", "JavaScript, Node.js, Express.js, MongoDB"],
  ["Full Stack Developer", "full_stack_developer", "web_development", "React and Python", "HTML, CSS, TypeScript, Angular, Java, Spring Boot, MySQL"],
  ["Data Analyst", "data_analyst", "data_analytics", "Python analytics", "R, SQL, tidyverse, ggplot2, SQLite"],
  ["Mobile Application Developer", "mobile_app_developer", "mobile_app_development", "Flutter", "JavaScript, React Native"],
];
const browser = await chromium.launch({ channel: "msedge" });
const failures = [];
try {
  for (const [name, role, domain, template, stack] of cases) {
    for (const custom of [false, true]) {
      const context = await browser.newContext({ baseURL: origin });
      const page = await context.newPage();
      const errors = [];
      const rejected = [];
      page.on("pageerror", error => errors.push(error.message));
      page.on("console", message => { if (message.type() === "error") errors.push(message.text()); });
      page.on("response", res => { if (res.status() >= 400) rejected.push([new URL(res.url()).pathname, res.status()]); });
      try {
        const email = `p004-browser-${randomUUID()}@example.invalid`;
        const password = "Disposable-fixture-password";
        const credentials = async () => {
          await page.getByLabel("Email address").fill(email);
          await page.getByLabel("Password", { exact: true }).fill(password);
        };
        const login = async () => {
          await page.getByRole("button", { name: "Sign out" }).click();
          await expect(page.getByRole("button", { name: "Sign in", exact: true })).toBeVisible();
          await credentials();
          await page.getByRole("button", { name: "Sign in", exact: true }).click();
        };
        const endpoint = suffix => page.waitForResponse(response =>
          new URL(response.url()).pathname.endsWith(suffix) && response.request().method() === "POST");
        await page.goto("/register");
        await page.getByLabel("Full name").fill("Synthetic Browser Learner");
        await credentials();
        await page.getByRole("button", { name: "Create account" }).click();
        await expect(page.getByLabel("Career goal")).toBeVisible();
        await login();
        await page.getByLabel("Career goal").fill(`I want to work as a ${name} and practise the associated technical skills.`);
        await page.getByRole("button", { name: "Validate & continue" }).click();
        await page.getByLabel("Select a technical domain").selectOption(domain);
        if (domain === "web_development") await page.getByRole("button", { name, exact: true }).click();
        let stackResponse;
        if (custom) {
          await page.getByRole("checkbox", { name: "Use a custom technology stack" }).check();
          const input = page.getByRole("textbox", { name: "Technology stack", exact: true });
          const validate = page.getByRole("button", { name: "Validate stack", exact: true });
          await expect(validate).toBeDisabled();
          await input.fill(role === "mobile_app_developer" ? "HTML, CSS, Vue.js" : "Flutter, Dart");
          const invalid = endpoint("/configuration/stack");
          await validate.click();
          assert.equal((await (await invalid).json()).status, "rejected");
          await expect(page.getByRole("button", { name: "Continue", exact: true })).toBeDisabled();
          await input.fill(stack);
          stackResponse = endpoint("/configuration/stack");
          await validate.click();
        } else {
          stackResponse = endpoint("/configuration/stack");
          await page.getByRole("button", { name: new RegExp(template, "i") }).click();
        }
        const approved = await (await stackResponse).json();
        assert.equal(approved.status, "accepted");
        assert.equal(approved.role_id, role);
        await page.getByRole("checkbox", { name: "I confirm this technology stack for my internship." }).check();
        await page.getByRole("button", { name: "Continue", exact: true }).click();
        await expect(page.getByRole("radiogroup")).toHaveCount(approved.skills.length);
        for (const skill of approved.skills) {
          const row = page.getByRole("radiogroup", { name: skill.name, exact: true });
          await row.getByRole("radio", { name: "3 — Intermediate" }).focus();
          await page.keyboard.press("Space");
        }
        await page.getByRole("button", { name: "Save & continue" }).click();
        const list = page.getByRole("list", { name: "Approved technologies" });
        for (const tech of approved.technologies) await expect(list).toContainText(tech.technology_label);
        await page.getByRole("checkbox", { name: /I have reviewed my information/ }).check();
        const published = endpoint("/configuration/finalize");
        await page.getByRole("button", { name: "Confirm & continue" }).click();
        const profile = await (await published).json();
        assert.equal(profile.revision.status, "finalized");
        assert.equal(profile.baseline_assessment_required, true);
        const ready = page.getByRole("button", { name: "Start assessment" });
        const saved = async () => {
          await expect(ready).toBeVisible();
          const auth = await page.evaluate(() => JSON.parse(localStorage.getItem("aiwse:auth")));
          const headers = { Authorization: `Bearer ${auth.token}` };
          const status = await page.request.get(api + "/api/baseline-v2/status", { headers });
          const baseline = await status.json();
          assert.equal(baseline.eligible_to_prepare, true);
          assert.equal(baseline.attempt, null);
          const result = await page.request.get(api + "/api/students/me/technical-profile-v2", { headers });
          assert.deepEqual((await result.json()).finalized, profile);
        };
        await page.reload();
        await saved();
        await login();
        await saved();
        console.log(JSON.stringify({ role, custom, status: "passed", technologies: approved.technologies, errors, rejected }));
      } catch (error) {
        failures.push(`${role}/${custom}`);
        console.error(JSON.stringify({ role, custom, status: "failed", error: error.message, errors, rejected }));
      } finally {
        await context.close();
      }
    }
  }
} finally {
  await browser.close();
}
assert.deepEqual(failures, []);

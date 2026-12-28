import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { chromium, expect } from "@playwright/test";

const summary = JSON.parse(readFileSync(process.env.P005_LIVE_OUTPUT + "/live_summary.json", "utf8"));
const evidence = JSON.parse(readFileSync(process.env.P005_LIVE_OUTPUT + "/evidence.json", "utf8"));
const origin = process.env.M1_BASE_URL;
const browser = await chromium.launch({ channel: "msedge" });
const failures = [];
try {
  const context = await browser.newContext({ baseURL: origin });
  const page = await context.newPage();
  const errors = [];
  const apiCalls = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("request", request => {
    if (request.url().includes("/api/")) apiCalls.push([request.method(), new URL(request.url()).pathname]);
  });
  await page.goto("/login");
  await page.getByLabel("Email address").fill(evidence.student_email);
  await page.getByLabel("Password", { exact: true }).fill("Disposable-test-password");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(page).not.toHaveURL(/\/login$/);
  await page.goto("/?baselineResult=" + evidence.attempt_id);
  await expect(page.getByRole("heading", { name: "Your assessment results" })).toBeVisible();
  const expectedPercentage = Number(summary.expected.weighted_percentage).toFixed(2) + "%";
  await expect(page.getByText(expectedPercentage, { exact: true })).toBeVisible();
  await expect(page.getByText(summary.expected.weighted_earned + " / " + summary.expected.weighted_maximum, { exact: true })).toBeVisible();
  await expect(page.locator(".result-level")).toHaveText(summary.expected.initial_difficulty.toLowerCase());
  await expect(page.locator(".result-counts dd")).toHaveText(["24", "11", "7", "6"]);
  await expect(page.getByText("Skill performance", { exact: true })).toBeVisible();
  await page.getByText("Review your answers", { exact: true }).click({ force: true });
  await expect(page.locator(".result-review li")).toHaveCount(24);
  await page.getByRole("button", { name: "Continue to internships" }).click();
  await expect(page).toHaveURL(/\/internships$/);
  await expect(page.getByRole("heading", { name: "Your internship awaits" })).toBeVisible();
  assert.deepEqual(errors, []);
  assert(!apiCalls.some(([method, path]) => method === "POST" && (path.endsWith("/prepare") || path.endsWith("/blueprints/prepare"))));
  console.log(JSON.stringify({ status: "browser_live_passed", percentage: expectedPercentage, difficulty: summary.expected.initial_difficulty, apiCalls }));
} catch (error) {
  failures.push(error.message);
  console.error(error);
} finally {
  await browser.close();
}
assert.deepEqual(failures, []);

import { expect, test } from "@playwright/test";

const skills = Array.from({ length: 12 }, (_, index) => ({
  id: `skill-${index}`, name: `Approved technical skill ${index + 1}`, self_rating: 5,
  importance: ["CRITICAL", "INTERMEDIATE", "OPTIONAL"][index % 3],
}));
const review = Array.from({ length: 24 }, (_, index) => ({
  question_id: `question-${index}`, primary_skill_id: skills[index % 12].id,
  prompt: index === 0 ? "First question\n```python\nif ready:\n    return value\n```" : `Question ${index + 1}`,
  options: "ABCD".split("").map(id => ({ id, text: `Option ${id}` })),
  correct_option_id: "B", selected_option_id: "D", complexity: "ANALYTICAL", weight: 3,
  explanation: index === 0 ? "The condition must be true. Otherwise the function reaches the next statement." : "This option matches the specified behavior.",
}));

for (const [difficulty, historical] of [["BEGINNER", true], ["INTERMEDIATE", false], ["ADVANCED", false]]) {
  test(`renders persisted ${difficulty.toLowerCase()} results with protected, collapsed answer review`, async ({ page }, info) => {
    let fail = difficulty === "INTERMEDIATE";
    const calls = [];
    const finalized = { revision: { id: "revision", status: "finalized" }, skills };
    await page.addInitScript(() => localStorage.setItem("aiwse:auth", JSON.stringify({
      token: "fixture", studentId: "fixture", role: "student",
    })));
    await page.route(url => url.pathname.startsWith("/api/"), async route => {
      const path = new URL(route.request().url()).pathname;
      calls.push([route.request().method(), path]);
      const reply = json => route.fulfill({ json });
      if (path.endsWith("/configuration")) return reply({ next_action: "check_internship_eligibility", goal_approved: true, finalized });
      if (path.endsWith("/attempt/result/continue")) return route.fulfill({ status: 204 });
      if (path.endsWith("/attempt/result")) {
        if (fail) {
          fail = false;
          return route.fulfill({ status: 503, json: { detail: "Fixture unavailable" } });
        }
        return reply({ attempt_id: "attempt", profile_revision_id: "revision", scoring_version: historical ? "2.0.0" : "3.0.0", score: {
          weighted_percentage: "83.3333", weighted_earned: 40, weighted_maximum: 48, initial_difficulty: difficulty,
          raw: { total: 24, correct: 17, incorrect: 0, unanswered: 7 }, review,
          complexity: { ANALYTICAL: { accuracy_percentage: 100 } },
          skill_observations: skills.map((skill, index) => ({ skill_id: skill.id, assigned: 2,
            ...(!historical && { weighted_percentage: index < 4 ? "100.0000" : "75.0000",
              weighted_earned: index < 4 ? 4 : 3, weighted_maximum: 4 }) })),
        } });
      }
      if (path.endsWith("/eligibility")) return reply({ initial_difficulty: difficulty, role_id: "backend_developer" });
      if (path.endsWith("/blueprints") || path.endsWith("/history")) return reply([]);
      throw Error(`Unexpected endpoint ${path}`);
    });
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto("/?baselineResult=attempt");
    if (difficulty === "INTERMEDIATE") {
      await expect(page.getByRole("alert")).toContainText("could not be loaded");
      await page.getByRole("button", { name: "Retry loading results" }).click();
    }
    await expect(page.getByRole("heading", { name: "Your assessment results" })).toBeVisible();
    await expect(page.getByText("83.33%", { exact: true })).toBeVisible();
    await expect(page.getByText("40 / 48", { exact: true })).toBeVisible();
    await expect(page.locator(".result-level")).toHaveText(difficulty.toLowerCase());
    await expect(page.locator(".result-counts dd")).toHaveText(["24", "17", "0", "7"]);
    await expect(page.getByText("Weighted score unavailable")).toHaveCount(historical ? 12 : 0);
    await expect(page.getByText("75.00%")).toHaveCount(historical ? 0 : 8);
    await expect(page.getByText("ANALYTICAL", { exact: true })).toHaveCount(0);
    await expect(page.getByText("Question 24", { exact: true })).not.toBeVisible();
    if (difficulty === "ADVANCED") await page.screenshot({ path: info.outputPath("results-desktop-collapsed.png"), fullPage: true });
    await page.getByText("Review your answers", { exact: true }).click();
    await expect(page.locator(".result-review li")).toHaveCount(24);
    await expect(page.locator(".result-review li").last()).toContainText("Question 24");
    await expect(page.getByText("Option B", { exact: true })).toHaveCount(24);
    await expect(page.getByText("Option D", { exact: true })).toHaveCount(0);
    await expect(page.locator(".result-review pre code")).toHaveText("if ready:\n    return value\n");
    for (const width of [1440, 1280, 1024, 768, 390]) {
      await page.setViewportSize({ width, height: 900 });
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
      if (width === 390 && difficulty === "ADVANCED") await page.screenshot({ path: info.outputPath("results-mobile-expanded.png"), fullPage: true });
    }
    await page.reload();
    await expect(page.getByText("83.33%", { exact: true })).toBeVisible();
    await expect(page.getByText("Question 24", { exact: true })).not.toBeVisible();
    await page.getByRole("button", { name: "Continue to internships" }).click();
    await expect(page.getByRole("heading", { name: "Your internship awaits" })).toBeVisible();
    expect(calls.filter(([method]) => method !== "GET")).toEqual([["POST", "/api/baseline-v2/attempt/result/continue"]]);
  });
}

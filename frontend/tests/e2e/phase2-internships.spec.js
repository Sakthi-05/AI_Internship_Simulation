import { expect, test } from "@playwright/test";

test("student reviews a verified blueprint, resumes after task generation fails, and starts the task", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.addInitScript(() => localStorage.setItem("aiwse:auth", JSON.stringify({
    studentId: "browser-test-student", role: "student", token: "browser-fixture-token",
  })));
  const blueprint = {
    title: "Community Library",
    workplace_context: "A simulated library team",
    scenario: "Manage event reservations locally.",
    objectives: ["Track capacity"],
    scope_boundaries: ["One branch"],
    out_of_scope: ["Paid integrations"],
    milestones: Array.from({ length: 4 }, (_, index) => ({ sprint_number: index + 1, description: "Build the next project capability" })),
    slots: [{ artifact_categories: ["project_readme"] }],
    technology_ids: ["react", "javascript"],
  };
  const original = { id: "original", original_id: null, status: "verified", blueprint };
  const alternate = {
    id: "alternate", original_id: "original", status: "verified",
    blueprint: { ...blueprint, title: "Community Workshop" },
  };
  let candidates = [];
  let workspace = null;
  let task = null;
  await page.route("**/api/internships-v2/**", async route => {
    const request = route.request();
    const endpoint = new URL(request.url()).pathname.split("/api/internships-v2")[1];
    const isPost = request.method() === "POST";
    if (endpoint === "/history") return route.fulfill({ json: workspace ? [workspace] : [] });
    if (endpoint === "/eligibility") return route.fulfill({
      json: { role_id: "frontend_developer", initial_difficulty: "BEGINNER" },
    });
    if (endpoint === "/blueprints") return route.fulfill({ json: candidates });
    if (isPost && endpoint === "/blueprints/prepare") {
      candidates = [original];
      return route.fulfill({ json: original });
    }
    if (isPost && endpoint === "/blueprints/original/alternative") {
      candidates = [original, alternate];
      return route.fulfill({ json: alternate });
    }
    if (isPost && endpoint === "/blueprints/alternate/confirm") {
      workspace = {
        id: "workspace", title: alternate.blueprint.title, status: "active",
        locked_stack: [{ technology_id: "react" }],
        sprints: alternate.blueprint.milestones.map(item => ({
          ...item, number: item.sprint_number, name: "Sprint " + item.sprint_number,
          milestone: item.description, status: item.sprint_number === 1 ? "active" : "locked",
          planned_days: 7, slots: [],
        })),
      };
      task = { status: "generation_failed", failure_code: "provider_authentication_failed" };
      return route.fulfill({ json: workspace });
    }
    if (endpoint === "/workspaces/workspace") return route.fulfill({ json: workspace });
    if (endpoint === "/workspaces/workspace/artifacts") return route.fulfill({ json: [] });
    if (endpoint === "/workspaces/workspace/submitted-tasks") return route.fulfill({ json: [] });
    if (endpoint === "/workspaces/workspace/workplace/chat") return route.fulfill({ json: {
      agents: [], messages: [], can_send: false, remaining: 0,
    } });
    if (endpoint === "/workspaces/workspace/workplace/events") return route.fulfill({ json: { events: [], eligible: false } });
    if (endpoint === "/workspaces/workspace/task/task/submissions") return route.fulfill({ json: {
      format: "zip", draft: { revision: 0, document: "" }, submissions: [], can_submit: true, scores: {}, unrelated_count: 0,
    } });
    if (endpoint === "/workspaces/workspace/task") return route.fulfill({ json: task });
    if (isPost && endpoint === "/workspaces/workspace/task/retry") {
      task = { status: "available", task_id: "task", dependencies: {}, task: {
        title: "Set up the project", workplace_context: "Prepare a reproducible foundation.",
        objective: "Set up the React project.", difficulty: "BEGINNER",
        expected_hours: [2, 4], submission_format: "zip",
        requirements: [{ id: "r1", description: "Document local setup." }], deliverable: "Project archive",
        criteria: [{ id: "c1", description: "Provide the README", classification: "mandatory", expected_evidence: "README.md" }],
      } };
      return route.fulfill({ json: task });
    }
    if (isPost && endpoint === "/workspaces/workspace/task/task/start") {
      task.status = "started";
      return route.fulfill({ json: task });
    }
    return route.fulfill({ status: 404, json: { detail: "Unexpected fixture endpoint " + endpoint } });
  });

  await page.goto("/internships");
  await page.getByRole("button", { name: "Generate blueprint" }).click();
  await expect(page.getByRole("heading", { name: "Community Library" })).toBeVisible();
  await page.getByRole("button", { name: "Generate one alternative" }).click();
  await page.getByRole("radio", { name: "Community Workshop" }).check();
  await page.getByRole("button", { name: "Review start" }).click();
  await expect(page.getByText("Starting locks this blueprint and technology stack for the internship.")).toBeVisible();
  await page.getByRole("button", { name: "Confirm and start internship" }).click();
  await expect(page.getByText("The AI provider rejected the configured credentials. Your progress is saved.")).toBeVisible();
  await page.getByRole("button", { name: "Retry task generation" }).click();
  await expect(page.getByRole("heading", { name: "Set up the project" })).toBeVisible();
  await page.getByRole("button", { name: "Start task" }).click();
  await expect(page.getByText("Task in progress.", { exact: false })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "Community Workshop" })).toBeVisible();
  await expect(page.getByText("Task in progress.", { exact: false })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Internship sprints" })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.screenshot({ path: testInfo.outputPath("internship-workspace-mobile.png"), fullPage: true });
})

import { join } from "node:path";
import { chromium, expect, test } from "@playwright/test";

const workspaceFixtures = {
  "/timing": { sprints: [], elapsed_seconds: 0, pause_count: 0 },
  "/workplace/chat": { agents: [], messages: [], can_send: false, remaining: 0 },
  "/workplace/events": { events: [], eligible: false },
};

const additionalOperations = [
  "baseline_generation", "blueprint_generation", "defence_questions", "task_evaluation",
  "workplace_chat", "workplace_event", "workplace_response",
].map((operation, index) => ({ operation, requests: 12 + index, retries: 4, unvalidated: 4,
  tokens: index === 4 ? null : 18400 + index * 9300, average_ms: 840 + index * 268, published_operations: 5 }));
const additionalOutcomes = additionalOperations.flatMap(row => [
  { operation: row.operation, outcome: "validated", count: row.requests - 4 },
  { operation: row.operation, outcome: "provider_success", count: 2 },
  { operation: row.operation, outcome: "verification_rejected", count: 1 },
  { operation: row.operation, outcome: "not_validated", count: 1 },
]);
const sampleWorkspaces = ["Frontend Developer", "Full Stack Developer", "Data Analyst", "Mobile App Developer"].flatMap((role, index) =>
  Array.from({ length: index + 2 }, (_, n) => ({
    id: `mock-workspace-${index}-${n}`, student: `Sample learner ${index + 1}–${n + 1}`, role, status: "active",
    sprints: [1, 2, 3, 4].map(number => ({ number, status: number <= index ? "completed" : number === index + 1 ? "active" : "locked" })),
    task_counts: { accepted: index * 5 + 2, locked: 18 - index * 5 }, coverage_blockers: [], recoverable: [],
  })));

test("student monitoring prefers canonical internship records and keeps initial difficulty separate", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("aiwse:auth", JSON.stringify({
    studentId: "admin-fixture", role: "administrator", token: "synthetic",
  })));
  const record = {
    id: "modern", project: "Community marketplace", role: "Full Stack Developer", status: "active",
    current_sprint: 2, initial_difficulty: "INTERMEDIATE", current_difficulty: "ADVANCED",
    stack: [{ technology_label: "React" }], approved_tasks: 5, task_total: 20, evaluation_count: 7,
    sprints: [{ number: 1, status: "completed" }], satisfaction: "Neutral",
    adaptations: [{ type: "Sprint", sequence: 1, difficulty: "ADVANCED", rationale: "Recorded recommendation" }],
    competencies: [{ id: "communication", score: null }], competency_labels: { communication: "Communication" },
  };
  await page.route(url => url.pathname.startsWith("/api/"), route => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/activity")) return route.fulfill({ json: { events: [] } });
    if (path.endsWith("/internships-v2")) return route.fulfill({ json: { items: [{ ...record, title: record.project }] } });
    if (path.endsWith("/students/example")) return route.fulfill({ json: {
      profile: { name: "[Synthetic demo] Sample", role: record.role }, versioned: record,
      baseline: { status: "finalized", score: 77.78, question_count: 24, answered_count: 24 },
      baseline_skill_scores: { "Component Development": 63.64 }, competencies: {},
      simulation_summary: { adaptive_transitions: [] }, feedback: {}, simulations: [],
    } });
    return route.fulfill({ json: {} });
  });
  await page.goto("/admin/students/example");
  await expect(page.getByText("Community marketplace", { exact: true })).toBeVisible();
  await expect(page.getByText("5/20", { exact: true })).toBeVisible();
  await expect(page.getByText("intermediate", { exact: true })).toBeVisible();
  await expect(page.getByText("advanced", { exact: true })).toBeVisible();
  await expect(page.getByText("Demo", { exact: true })).toBeVisible();
  await page.getByText("Latest cumulative competency assessment", { exact: false }).click();
  await expect(page.getByText("Communication · Unassessed")).toBeVisible();
  await page.getByRole("link", { name: "Baseline Assessment" }).click();
  await expect(page.getByText("77.78%", { exact: true })).toBeVisible();
  await expect(page.getByText("Recorded skill scores", { exact: true })).toBeVisible();
});
test("admin login lands directly in Mission Control", async ({ page }) => {
  await page.route(url => url.pathname.startsWith("/api/"), route => {
    const path = new URL(route.request().url()).pathname;
    return route.fulfill({ json: path === "/api/auth/login"
      ? { access_token: "synthetic-admin-login", student_id: "admin-login", role: "admin" }
      : path === "/api/admin/internships-v2" ? { counts: {}, items: [], operations: [], outcomes: [], audit: [] } : {} });
  });
  await page.goto("/login");
  await page.getByLabel("Email address").fill("admin@example.test");
  await page.getByLabel("Password", { exact: true }).fill("synthetic-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/admin$/);
  await expect(page.getByRole("navigation", { name: "Administration" })).toBeVisible();
  await expect(page.getByText("Open administration")).toHaveCount(0);
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
});

for (const viewport of [{ width: 1366, height: 768 }, { width: 1024, height: 768 }]) {
test(`admin internship coverage and operations at ${viewport.width}px`, async ({ page }) => {
  await page.setViewportSize(viewport);
  async function capture(name) {
    const pageWidth = await page.evaluate(() => ({
      overflow: document.documentElement.scrollWidth - innerWidth,
      elements: [...document.querySelectorAll("main *")].filter(element =>
        element.getBoundingClientRect().right > innerWidth + 1
        && !element.closest(".overflow-x-auto")).slice(0, 10).map(element => element.getAttribute("class")),
    }));
    expect(pageWidth.overflow, name + " " + pageWidth.elements.join(", ")).toBeLessThanOrEqual(0);
    if (viewport.width === 1366 && process.env.MC_SCREENSHOT_DIR) {
      await page.evaluate(() => window.scrollTo({ top: 0, behavior: "instant" }));
      await page.screenshot({ path: join(process.env.MC_SCREENSHOT_DIR, name + ".png"), fullPage: name.endsWith("monitoring") || name.endsWith("overview") });
    }
  }
  await page.addInitScript(() => localStorage.setItem("aiwse:auth", JSON.stringify({
    studentId: "fixture-admin", role: "administrator", token: "synthetic",
  })));
  await page.route(url => url.pathname.startsWith("/api/"), async route => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/admin/internships-v2") return route.fulfill({ json: {
      counts: { active: 11, sprint_review: 5, completed: 8, paused: 2 },
      operations: [{ operation: "final_synthesis", requests: 4, retries: 1, unvalidated: 0, tokens: 12500, average_ms: 1250 },
        { operation: "task_generation", requests: 18, retries: 5, unvalidated: 3, tokens: 38620, average_ms: 2100 },
        { operation: "sprint_assessment", requests: 9, retries: 2, unvalidated: 2, tokens: 24190, average_ms: 1740 }, ...additionalOperations],
      outcomes: [{ operation: "final_synthesis", outcome: "validated", count: 4 },
        { operation: "task_generation", outcome: "validated", count: 15 },
        { operation: "task_generation", outcome: "provider_failure", count: 3 },
        { operation: "sprint_assessment", outcome: "validated", count: 7 },
        { operation: "sprint_assessment", outcome: "invalid_response", count: 2 }, ...additionalOutcomes],
      audit: [{ id: "audit-1", occurred_at: "2026-07-15T00:00:00Z", action: "reconcile_timing", outcome: "success", reason: "Checked sprint timing" }],
      items: [{ id: "fixture-workspace", student: "Synthetic student", status: "sprint_review",
        baseline: 93.567, role: "Backend Developer", domain: "Web Development",
        sprints: [1, 2, 3, 4].map(number => ({ number, status: "completed" })), task_counts: { accepted: 20 },
        coverage_blockers: [{ code: "competency_coverage", competency: "backend_developer_custom_3a98",
          label: "PostgreSQL data modelling" }], can_recover_final: true,
        recoverable: [{ id: "failed-task", action: "recover_task_evaluation", failure: "provider_unavailable" }],
        report_available: false }, { id: "paused-fixture", student: "Suspended learner", role: "Data Analyst",
        status: "paused", suspended: true, sprints: [], task_counts: {}, coverage_blockers: [], recoverable: [] }, ...sampleWorkspaces],
    } });
    if (path === "/api/admin/dashboard") return route.fulfill({ json: {
      total_students: 44, active_students: 32, baseline_completed: 29, simulations_in_progress: 12,
      average_readiness: 74.35, average_competency: 78.6, students_needing_attention: 1,
      attention_students: [{ student_id: "fixture-student", name: "Jordan Rivera", reasons: ["Sprint review pending"], readiness_score: 76 }],
      students_completed_simulations: 10, assessments_completed: 36, feedback_reports: 24,
    } });
    if (path === "/api/admin/analytics") return route.fulfill({ json: {
      versioned_overview: {
        lifecycle: { active: 29, completed: 9 }, tracks: [{ name: "Backend Developer", count: 38 }],
        sprints: [{ number: 1, status: "completed", count: 38 }], blockers: [],
      },
      versioned_difficulties: [{ difficulty: "EXPERT", count: 1 }],
      versioned_baseline_performance: [{ range: "80–100", count: 38 }],
      versioned_practical_performance: [{ range: "80–100", count: 42 }],
      versioned_competencies: [{ competency: "Code Quality", score: 89, assessed: 38 }],
      versioned_competency_distribution: [{ range: "80–100", count: 38 }],
      difficulty_distribution: [{ difficulty: "beginner", count: 12 }, { difficulty: "intermediate", count: 9 }, { difficulty: "advanced", count: 5 }],
      average_competencies: [{ competency: "Code quality", score: 83 }, { competency: "Problem solving", score: 74 }],
      baseline_performance: [{ range: "60–79", count: 14 }, { range: "80–100", count: 10 }],
      simulation_performance: [{ range: "60–79", count: 7 }, { range: "80–100", count: 19 }],
    } });
    if (path === "/api/admin/students") return route.fulfill({ json: {
      students: [
        { student_id: "fixture-student", name: "Jordan Rivera", email: "jordan@example.test", baseline_status: "completed", baseline_score: 82,
          role: "Backend Developer", versioned: true, approved_tasks: 20, current_difficulty: "INTERMEDIATE", internship_status: "sprint_review", last_activity: "2026-07-15T00:00:00Z", simulation_status: "not_started", simulation_count: 0, overall_status: "Baseline Completed" },
        { student_id: "fixture-student-2", name: "Casey Morgan", email: "casey@example.test", baseline_status: "completed", baseline_score: 91,
          role: "Full Stack Developer", versioned: true, approved_tasks: 12, current_difficulty: "ADVANCED", internship_status: "active", last_activity: "2026-07-14T00:00:00Z", simulation_status: "not_started", simulation_count: 0, overall_status: "Baseline Completed" },
        { student_id: "fixture-student-3", name: "Taylor Patel", email: "taylor@example.test", baseline_status: "not_started", internship_status: "not_started", overall_status: "Not Started" },
      ], pagination: { total: 3, page: 1, pages: 1 },
    } });
    if (path === "/api/admin/students/fixture-student") return route.fulfill({ json: {
      profile: { name: "Jordan Rivera", email: "jordan@example.test", registered_at: "2026-07-01T10:00:00Z", target_role: "Backend Developer" },
      baseline: { status: "finalized", score: 82, answered_count: 24, question_count: 24, recommended_level: "intermediate",
        completed_at: "2026-07-03T10:00:00Z", strengths: ["Schema design"], weaknesses: ["API design"] },
      baseline_skill_scores: { schema_design: 84, API_design: 76, testing: 81 },
      versioned: { project: "Fixture internship", role: "Backend Developer", status: "active", stack: [], approved_tasks: 20, task_total: 20, evaluation_count: 20, adaptations: [], sprints: [] },
      competencies: { baseline: { schema_design: 84, API_design: 76, testing: 81 }, current: { schema_design: 88, API_design: 82, testing: 85 } }, internship: null, simulations: [], simulation_summary: { count: 0, evaluations: [], adaptive_transitions: [], responses: [] },
      feedback: {}, readiness: {},
    } });
    if (path.endsWith("/records")) return route.fulfill({ json: {
      submissions: [{ id: "sub", task: "Persisted API task", version: 2, score: 85 }], workplace: [], reviews: [], reports: [],
    } });
    return route.fulfill({ json: {} });
  });
  await page.goto("/");
  await expect(page).toHaveURL(/\/admin$/);
  await expect(page.getByText("Open administration")).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Internship lifecycle", exact: true })).toBeVisible();
  await expect(page.getByRole("img", { name: /Career tracks/ })).toBeVisible();
  await expect(page.getByRole("img", { name: /Latest assigned difficulty/ })).toBeVisible();
  await expect(page.getByRole("img", { name: /Internship lifecycle/ })).toBeVisible();
  await expect(page.getByText("Legacy baseline and practical performance", { exact: true })).toHaveCount(0);
  await capture("mission-control-overview");
  await page.getByRole("link", { name: "Students", exact: true }).click();
  await expect(page.getByRole("row").filter({ hasText: "Jordan Rivera" })).toBeVisible();
  await expect(page.getByText("Company Templates", { exact: true })).toHaveCount(0);
  await expect(page.getByText("Assessment Bank", { exact: true })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Internship operations" })).toHaveCount(0);
  await page.getByText("Advanced filters", { exact: true }).click();
  for (const [name, value] of [
    ["Baseline status", "completed"], ["Internship status", "sprint_review"],
    ["Difficulty", "expert"], ["Recorded activity", "active"],
    ["Sort students", "last_activity"], ["Sort direction", "asc"],
  ]) {
    await page.getByRole("combobox", { name, exact: true }).selectOption(value);
  }
  await page.getByText("Advanced filters", { exact: true }).click();
  await capture("mission-control-students");
  await page.getByRole("row").filter({ hasText: "Jordan Rivera" }).getByRole("link", { name: "View profile" }).click();
  await page.getByRole("link", { name: "Internship", exact: true }).click();
  await expect(page.getByText(/93\.57%/)).toBeVisible();
  await expect(page.getByText(/20 approved core tasks/)).toBeVisible();
  await page.getByRole("listitem").filter({ hasText: "Synthetic student" }).getByRole("button", { name: "Suspend access" }).click();
  await expect(page.getByRole("dialog", { name: "suspend" })).toBeVisible();
  await page.getByRole("button", { name: "Cancel" }).click();
  await expect(page.getByRole("dialog")).toHaveCount(0);
  for (const action of [/Reconcile timing/, /Recover final report/, /recover task evaluation/, /Restore access/]) {
    await page.getByRole("button", { name: action }).first().click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await page.getByRole("button", { name: "Cancel" }).click();
  }
  await page.getByRole("link", { name: "Baseline Assessment" }).click();
  await expect(page.getByText("82.00%", { exact: true })).toBeVisible();
  await expect(page.getByRole("img", { name: /Recorded skill scores/ })).toBeVisible();
  await capture("mission-control-student-detail");
  await page.getByRole("link", { name: "Submissions", exact: true }).click();
  await expect(page.getByRole("cell", { name: "Persisted API task", exact: true })).toBeVisible();
  await page.reload();
  await expect(page).toHaveURL(/\/admin\/students\/fixture-student\/submissions$/);
  await expect(page.getByRole("cell", { name: "Persisted API task", exact: true })).toBeVisible();
  for (const tab of ["Workplace", "Defence/Reviews", "Reports"]) {
    await page.getByRole("link", { name: tab, exact: true }).click();
    await expect(page.getByRole("heading", { name: tab + " · Versioned internships" })).toBeVisible();
  }
  await page.getByRole("link", { name: "AI Monitoring" }).click();
  await expect(page.getByRole("img", { name: /Request volume by operation/ })).toBeVisible();
  await expect(page.getByRole("img", { name: "Response outcome mix: 136 requests" })).toBeVisible();
  await page.getByText("Detailed response reasons", { exact: true }).click();
  await expect(page.getByRole("cell", { name: "verification rejected", exact: true }).first()).toBeVisible();
  await page.getByText("Detailed response reasons", { exact: true }).click();
  await capture("mission-control-ai-monitoring");
  await page.getByRole("combobox", { name: /^Operation/ }).selectOption("final_synthesis");
  await expect(page.locator(".mc-chart-key").getByText("Validated", { exact: true })).toBeVisible();
  await page.getByRole("combobox", { name: /^Metric/ }).selectOption("tokens");
  await expect(page.getByText("12,500", { exact: true }).first()).toBeVisible();
  await page.getByRole("combobox", { name: /^Metric/ }).selectOption("average_ms");
  await expect(page.getByText("1.25 s", { exact: true }).first()).toBeVisible();
  await page.getByRole("link", { name: "Activity Logs" }).click();
  await expect(page.getByText("Checked sprint timing")).toBeVisible();
  await capture("mission-control-activity");
  await expect(page.getByRole("button", { name: "Sign out" })).toBeVisible();
});
}

test("accepted task shows the authoritative revised specification and change submission", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("aiwse:auth", JSON.stringify({
    studentId: "change-student", role: "student", token: "synthetic",
  })));
  const original = { title: "Accepted API", objective: "Validate input", deliverable: "Original ZIP",
    requirements: [{ id: "r1", description: "Validate input" }], criteria: [{ id: "c1", description: "Input checks" }] };
  const effective = { ...original, objective: "Add idempotent requests", deliverable: "Revised ZIP",
    requirements: [...original.requirements, { id: "r2", description: "Handle duplicate requests" }] };
  const event = { id: "event-1", sprint_number: 1, category: "substantial", status: "delivered", acknowledged_at: "2026-01-01",
    specification: { mode: "technical_change", event_type: "requirement_change", agent_id: "technical_lead",
      description: "New request rule", acknowledgement_hours: 24, change: { format: "zip", criteria: [],
        canonical: { target_task_id: "accepted-task", original, effective,
          delta: [{ id: "r2", operation: "add", description: "Handle duplicate requests" }],
          evaluation_criteria: [...original.criteria, { id: "c2", description: "Duplicate request checks" }] } } } };
  let submitted = 0, evaluated = 0;
  let responses = [];
  await page.route(url => url.pathname.startsWith("/api/"), route => {
    const suffix = new URL(route.request().url()).pathname.split("/workspaces/change-demo")[1];
    if (suffix === "") return route.fulfill({ json: { id: "change-demo", title: "Change project", status: "active",
      locked_stack: [], sprints: [{ number: 1, name: "Foundation", status: "active", slots: [
        { id: "slot1", status: "accepted", objective: "Build API" },
      ] }] } });
    if (suffix === "/task") return route.fulfill({ body: "null", contentType: "application/json" });
    if (suffix === "/submitted-tasks") return route.fulfill({ json: [{ task_id: "accepted-task", slot_id: "slot1",
      sequence: 1, title: "Accepted API", specification_revision: 1, status: "accepted" }] });
    if (suffix === "/task/accepted-task/submissions") return route.fulfill({ json: {
      format: "zip", can_submit: false, submissions: [], scores: {}, unrelated_count: 0,
    } });
    if (suffix === "/workplace/events") return route.fulfill({ json: { events: [event], eligible: false } });
    if (suffix === "/workplace/events/event-1/responses") return route.fulfill({ json: responses });
    if (suffix === "/workplace/events/event-1/responses/zip") {
      submitted++;
      responses = [{ id: "change-submission", version: 1, status: "submitted", format: "zip" }];
      return route.fulfill({ json: responses[0] });
    }
    if (suffix === "/workplace/events/event-1/responses/change-submission/evaluate") {
      evaluated++;
      event.status = "resolved";
      responses = [{ ...responses[0], status: "completed", evaluation: { verdict: "ACCEPTED", feedback: "Change approved." } }];
      return route.fulfill({ json: responses[0] });
    }
    return route.fulfill({ json: workspaceFixtures[suffix] ?? [] });
  });
  await page.goto("/internships?workspace=change-demo&section=tasks");
  await page.getByRole("button", { name: /Task 1.*Accepted API/ }).click();
  await expect(page.getByRole("heading", { name: /Revised task specification/ })).toBeVisible();
  await expect(page.getByText("Add idempotent requests", { exact: true })).toBeVisible();
  await expect(page.getByText("Revised ZIP", { exact: true })).toBeVisible();
  await expect(page.getByText("Duplicate request checks", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Submit revised deliverable" })).toBeDisabled();
  await page.getByText("Original accepted specification", { exact: true }).click();
  await expect(page.getByText("Original ZIP", { exact: true })).toBeVisible();
  const changePanel = page.locator("section").filter({ has: page.getByRole("heading", { name: /Revised task specification/ }) });
  await changePanel.getByLabel("Updated artifact ZIP").setInputFiles({
    name: "revised.zip", mimeType: "application/zip", buffer: Buffer.from("synthetic archive fixture"),
  });
  await changePanel.getByRole("button", { name: "Submit revised deliverable" }).click();
  await expect(changePanel.getByText("Change approved.", { exact: true })).toBeVisible();
  expect(submitted).toBe(1);
  expect(evaluated).toBe(1);
});

async function openWorkspaceSection(page, name) {
  const nav = page.getByRole("navigation", { name: "Internship navigation", exact: true });
  await expect(page.getByRole("button", { name: "Toggle workspace navigation" })).toBeVisible();
  if (await nav.isVisible()) {
    await nav.getByRole("link", { name, exact: true }).click();
  } else {
    await page.getByRole("button", { name: "Toggle workspace navigation" }).click();
    await page.getByRole("dialog", { name: "Workspace navigation" }).getByRole("link", { name, exact: true }).click();
  }
}

test("final assessment distinguishes evidence rejection from provider failure and retries explicitly", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("aiwse:auth", JSON.stringify({
    studentId: "final-retry", role: "student", token: "synthetic",
  })));
  let posts = 0;
  await page.route(url => url.pathname.startsWith("/api/"), route => {
    const suffix = new URL(route.request().url()).pathname.split("/workspaces/final-retry")[1];
    if (suffix === "") return route.fulfill({ json: {
      id: "final-retry", title: "Final assessment fixture", status: "sprint_review", locked_stack: [],
      sprints: Array.from({ length: 4 }, (_, i) => ({
        number: i + 1, name: "Sprint " + (i + 1), status: "completed", accepted_tasks: 5,
        slots: Array.from({ length: 5 }, (_, j) => ({ id: `${i}-${j}`, status: "accepted", objective: "Test" })),
      })),
    } });
    if (suffix === "/final") {
      if (route.request().method() === "POST") posts++;
      return route.fulfill({ json: { status: "failed", stage: "synthesis",
        failure_code: posts ? "provider_unavailable" : "incompatible_workplace_competencies_evidence_basis" } });
    }
    if (suffix === "/task" || suffix?.endsWith("/defence")) return route.fulfill({ body: "null", contentType: "application/json" });
    return route.fulfill({ json: workspaceFixtures[suffix] ?? [] });
  });
  await page.goto("/internships?workspace=final-retry&section=reviews");
  await expect(page.getByText("The generated assessment could not be verified against your evidence.", { exact: false })).toBeVisible();
  await page.getByRole("button", { name: "Retry final evaluation" }).click();
  await expect(page.getByText("The assessment service could not complete the request.", { exact: false })).toBeVisible();
  expect(posts).toBe(1);
});

test("completed sprint explains workplace blocker, resolves it and unlocks the next sprint after Defence", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("aiwse:auth", JSON.stringify({
    studentId: "sprint-gate", role: "student", token: "synthetic",
  })));
  let stage = "blocked";
  let deliveredToNotifications = false;
  let overdue = false;
  let defence = null;
  let evaluationAttempts = 0;
  const event = { id: "ack", sprint_number: 1, category: "light", status: "delivered", acknowledged_at: null,
    specification: { mode: "acknowledgement", event_type: "requirement_clarification",
      description: "Manager requests confirmation of validation steps.", action: "Acknowledge these steps.",
      acknowledgement_hours: 24, resolution_policy: "within_24_active_hours" } };
  const state = () => stage === "review" ? "sprint_review" : "active";
  await page.route(url => url.pathname.startsWith("/api/"), route => {
    const suffix = new URL(route.request().url()).pathname.split("/workspaces/sprint-gate")[1];
    const method = route.request().method();
    if (suffix === "") return route.fulfill({ json: {
      id: "sprint-gate", title: "Backend project", status: state(), locked_stack: [],
      sprints: [1, 2, 3, 4].map(number => ({
        number, name: "Sprint " + number, planned_days: 7,
        status: number === 1 ? (stage === "next" ? "completed" : stage === "review" ? "review" : "active")
          : number === 2 && stage === "next" ? "active" : "locked",
        accepted_tasks: number === 1 ? 5 : 0, review_ready: number === 1 && stage === "review",
        outstanding_workplace_actions: number === 1 && stage === "blocked" ?
          [{ id: event.id, mode: event.specification.mode, status: event.status, description: event.specification.description,
            action: event.specification.action, acknowledged: false }] : [],
        slots: Array.from({ length: 5 }, (_, index) => ({ id: number + "-" + index, objective: "Core task",
          status: number === 1 ? "accepted" : number === 2 && stage === "next" && index === 0 ? "eligible" : "locked" })),
      })),
    } });
    if (suffix === "/timing") {
      if (method === "POST") overdue = false;
      return route.fulfill({ json: { status: state(), planned_seconds: 2419200, elapsed_seconds: 20, pause_count: 0,
        sprints: [{ number: 1, overdue, elapsed_seconds: 20, remaining_seconds: overdue ? 0 : 100 }] } });
    }
    if (suffix === "/task") return route.fulfill({ json: stage === "next" ? { status: "eligible" } : null });
    if (suffix === "/workplace/notifications") return route.fulfill({ json: deliveredToNotifications && event.status === "delivered" ? [{
      id: event.id, sprint_number: 1, event_type: "requirement_clarification", agent_id: "manager",
      competencies: ["communication"], acknowledgement_hours: 24, resolution_policy: "within_24_active_hours",
      acknowledged: false, action: "Acknowledge these steps.",
    }] : [] });
    if (suffix === "/workplace/events") return route.fulfill({ json: { events: [event], eligible: false } });
    if (suffix === "/workplace/events/ack/acknowledge") {
      event.status = "resolved";
      event.acknowledged_at = new Date().toISOString();
      stage = "review";
      overdue = true;
      return route.fulfill({ json: event });
    }
    if (suffix === "/sprints/1/defence") return route.fulfill({ json: defence });
    if (suffix?.startsWith("/sprints/1/defence/")) {
      const now = new Date();
      if (suffix.endsWith("/prepare")) defence = { id: "review", status: "ready", questions: [], answers: {},
        answer_revision: 0, accepted_work: [], server_time: now.toISOString() };
      if (suffix.endsWith("/start")) defence = { ...defence, status: "started",
        questions: [{ id: "q1", text: "Explain the API." }], deadline_at: new Date(now.getTime() + 1800000).toISOString() };
      if (suffix.endsWith("/submit")) defence = { ...defence, status: "submitted" };
      if (suffix.endsWith("/evaluate")) {
        if (++evaluationAttempts === 1) {
          defence = { ...defence, status: "evaluation_failed", failure_kind: "processing",
            failure_code: "demonstrated_requires_specific_answer_evidence" };
          return route.fulfill({ json: defence });
        }
        stage = "next";
        defence = { ...defence, status: "reviewed", failure_kind: null, failure_code: null, competency_labels: {}, assessment: { review_performance: 90,
          findings: [{ question_id: "q1", status: "demonstrated", feedback: "Explained request validation.",
            answer_excerpts: ["The route validates the request before saving it."] }],
          sprint_competencies: [], cumulative_competencies: [], levels: { sprint: {}, cumulative: {} },
          satisfaction: { category: "Neutral", reasons: [] }, learning: [], coverage_plan: [],
          adaptation: { difficulty: "INTERMEDIATE", rationale: "Progress demonstrated" } } };
      }
      return route.fulfill({ json: defence });
    }
    return route.fulfill({ json: workspaceFixtures[suffix] ?? [] });
  });
  await page.goto("/internships?workspace=sprint-gate&section=tasks");
  await expect(page.getByText("5 of 5 core tasks fully approved.")).toBeVisible();
  await expect(page.getByText("Acknowledgement required")).toBeVisible();
  await expect(page.getByRole("button", { name: "Workplace notifications, 0 pending actions" })).toBeVisible();
  deliveredToNotifications = true;
  await page.evaluate(() => window.dispatchEvent(new Event("focus")));
  await page.getByRole("button", { name: "Workplace notifications, 1 pending action" }).click();
  const notifications = page.getByRole("region", { name: "Pending workplace actions" });
  await expect(notifications.getByText("Competency: communication")).toBeVisible();
  await expect(notifications.getByText(/Acknowledge within 24 active hours/)).toBeVisible();
  await notifications.getByRole("link").click();
  await expect(page).toHaveURL(/view=inbox&event=ack/);
  await expect(page.getByRole("button", { name: "Acknowledge event" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("button", { name: "Workplace notifications, 1 pending action" })).toBeVisible();
  await page.getByRole("button", { name: "Acknowledge event" }).click();
  await expect(page.getByRole("button", { name: "Workplace notifications, 0 pending actions" })).toBeVisible();
  await openWorkspaceSection(page, "Sprint reviews");
  await expect(page.getByRole("button", { name: "Prepare defence" })).toBeVisible();
  await expect(page.getByText(/sprint time budget is overdue/)).toBeVisible();
  await page.getByRole("button", { name: "Prepare defence" }).click();
  await expect(page.getByRole("button", { name: "Start defence" })).toBeDisabled();
  await page.getByRole("link", { name: "Open timing and extension controls" }).click();
  await page.getByRole("button", { name: "Request extension" }).click();
  await page.getByLabel("Reason and recovery plan").fill("Complete Defence");
  await page.getByRole("button", { name: "Submit recovery plan" }).click();
  await openWorkspaceSection(page, "Sprint reviews");
  await expect(page.getByRole("button", { name: "Start defence" })).toBeEnabled();
  await page.getByRole("button", { name: "Start defence" }).click();
  await page.getByRole("button", { name: "Finalize saved answers" }).click();
  await page.getByRole("button", { name: "Evaluate defence" }).click();
  await expect(page.getByText(/Your submitted answers are saved/)).toBeVisible();
  await expect(page.getByText("demonstrated requires specific answer evidence")).toHaveCount(0);
  await expect(page.getByText("View saved Defence answers")).toBeVisible();
  await page.getByRole("button", { name: "Retry evaluation" }).click();
  await expect(page.getByRole("heading", { name: "Question 1" })).toBeVisible();
  await page.getByText("Cited passages from your answer").click();
  await expect(page.getByText("The route validates the request before saving it.")).toBeVisible();
  await page.getByRole("link", { name: "Open Sprint 2 tasks" }).click();
  await expect(page.getByRole("button", { name: "Prepare task" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("button", { name: "Prepare task" })).toBeVisible();
});

test("versioned shell preserves section URLs, drafts and Defence across navigation", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.addInitScript(() => localStorage.setItem("aiwse:auth", JSON.stringify({
    studentId: "shell-student", role: "student", token: "synthetic", fullName: "Synthetic Student",
  })));
  const title = "Community Library Reservations and Accessibility Improvement Project";
  let status = "active";
  let sprintStatus = "active";
  const started = new Date();
  const deadline = new Date(started.getTime() + 30 * 60 * 1000).toISOString();
  const reads = [];
  const writes = [];
  const sprintNames = ["Foundation", "Feature development", "Refinement", "Integration and completion"];
  const milestones = sprintNames.map((name, index) => ({ sprint_number: index + 1, description: `${name} for the library catalogue.` }));
  await page.route(url => url.pathname.startsWith("/api/"), route => {
    const path = new URL(route.request().url()).pathname;
    const suffix = path.split("/workspaces/shell")[1];
    const method = route.request().method();
    if (method === "GET") reads.push(path);
    else writes.push(path);
    if (path.endsWith("/technical-profile-v2/history")) return route.fulfill({ json: [{
      revision: { id: "profile", role_label: "Full Stack Developer — Accessible Digital Services" },
    }] });
    if (path === "/api/students/me") return route.fulfill({ json: { full_name: "Synthetic Student", college: "Example College" } });
    if (path === "/api/baseline-v2/pinned-attempt/result" && method === "GET") return route.fulfill({ json: {
      attempt_id: "pinned-attempt", profile_revision_id: "profile",
      score: { weighted_percentage: 75, weighted_earned: 36, weighted_maximum: 48, initial_difficulty: "BEGINNER",
        raw: { total: 24, correct: 18, incorrect: 6, unanswered: 0 }, review: [], skill_observations: [] },
    } });
    if (path.endsWith("/history")) return route.fulfill({ json: [{ id: "shell", title, status }] });
    if (suffix === "") return route.fulfill({ json: {
      id: "shell", title, status, profile_revision_id: "profile", baseline_attempt_id: "pinned-attempt", initial_difficulty: "BEGINNER",
      locked_stack: [{ technology_id: "react", technology_label: "React", purposes: [] }],
      blueprint: { title, scenario: "Coordinate library catalogue access.", technology_ids: ["react"],
        milestones, slots: [{ slot_id: "framework-slot-0-0", artifact_categories: ["project_readme"] }],
      },
      sprints: sprintNames.map((name, index) => ({
        number: index + 1, name, milestone: milestones[index].description, planned_days: 7,
        status: status === "completed" ? "completed" : index === 0 ? sprintStatus : "locked",
        slots: Array.from({ length: 5 }, (_, slot) => ({
          id: `slot-${index}-${slot}`, framework_slot_id: `framework-slot-${index}-${slot}`,
          status: status === "completed" || (sprintStatus === "review" && index === 0) ? "accepted"
            : index === 0 && slot === 0 ? "started" : "locked",
          objective: index === 0 && slot === 0 ? "Implement catalogue" : "Complete the assigned core task",
        })),
      })),
    } });
    if (suffix === "/task") return route.fulfill({ json: status === "active" ? {
      task_id: "draft-task", status: "started", task: { title: "Build catalogue", difficulty: "BEGINNER",
        expected_hours: [3, 5], submission_format: "document", requirements: [], criteria: [] },
    } : null });
    if (suffix === "/task/draft-task/submissions") return route.fulfill({ json: {
      format: "document", can_submit: true, draft: { revision: 1, document: "Saved introduction" },
      scores: {}, unrelated_count: 0, submissions: [],
    } });
    if (suffix === "/task/draft-task/draft") {
      return route.fulfill({ status: 503, json: { detail: "Simulated draft interruption" } });
    }
    if (suffix === "/timing") return route.fulfill({ json: { status, planned_seconds: 2419200, elapsed_seconds: 90, pause_count: 0, sprints: [] } });
    if (suffix === "/final") return route.fulfill({ json: {
      status: "completed", id: "report", generated_at: deadline,
      data: { title, role: "Full Stack Developer", domain: "Web Development", stack: [], tasks: [], reviews: [{ sprint: 4, defence: [],
        review_performance: 81, sprint_competencies: [], cumulative_competencies: [{ id: "communication", score: 35 }],
        coverage: { communication: { independent_observations: 2, evidence_sufficient: true } }, satisfaction: { category: "Neutral", reasons: ["Balanced recorded conduct."] }, events: [], learning: [], system_unavailable_events: [{ id: "unavailable", reason: "provider_unavailable" }] }],
        planned_days: 28, active_duration: 90, baseline: { weighted_percentage: 70 }, initial_difficulty: "BEGINNER",
        workplace_methodology: "workplace-behaviour-v1", final_levels: { communication: "Weak" },
        final_competencies: [{ id: "communication", score: 35, justification: "Two independent responses omitted required handoff details.", evidence_refs: ["workplace:1"] }], skills: [], workplace_dimensions: ["communication"], reference_index: {} },
      synthesis: {},
    } });
    if (suffix === "/sprints/1/defence" && status === "completed") return route.fulfill({ json: {
      status: "reviewed", questions: [], answers: {}, accepted_work: [], server_time: deadline,
      competency_labels: { TC01: "Code quality", communication: "Communication", catalogue: "Catalogue design" },
      assessment: { review_performance: 81, findings: [], sprint_competencies: [], cumulative_competencies: [
        { id: "TC01", score: 85 }, { id: "communication", score: 35, justification: "Two independent responses omitted required handoff details.", evidence_refs: ["workplace:1", "workplace:2"],
          behavioural_judgment: { facts: [{ id: "bf:fixture-intent", source_ref: "workplace:1", kind: "observed_communication", excerpt: "I will include the status in the handoff notes.", recorded_review: "accepted_response" }] } }, { id: "collaboration", score: null }, { id: "catalogue", score: 76 },
      ], workplace_methodology: "workplace-behaviour-v1", coverage: { communication: { independent_observations: 2, evidence_sufficient: true }, collaboration: { independent_observations: 0, evidence_sufficient: false } }, levels: { sprint: {}, cumulative: { TC01: "assessed", catalogue: "assessed", communication: "Weak" } },
      satisfaction: { category: "Neutral", reasons: [] }, learning: [], coverage_plan: [] },
    } });
    if (suffix === "/sprints/1/defence") return route.fulfill({ json: {
      status: "started", questions: [{ id: "Q1", text: "Explain your catalogue requirements." }],
      answers: { Q1: "Previously saved answer" }, accepted_work: [], answer_revision: 1,
      deadline_at: deadline, started_at: started.toISOString(), server_time: new Date().toISOString(),
    } });
    if (suffix?.endsWith("/defence")) return route.fulfill({ json: null });
    return route.fulfill({ json: workspaceFixtures[suffix] ?? [] });
  });

  await page.goto("/internships?workspace=shell&section=bad-section");
  await expect(page).toHaveURL(/workspace=shell&section=overview/);
  await expect(page.getByRole("heading", { name: "Overview", exact: true })).toBeVisible();
  const nav = page.getByRole("navigation", { name: "Internship navigation", exact: true });
  await expect(nav.getByText("Full Stack Developer — Accessible Digital Services")).toBeVisible();
  const toggle = page.getByRole("button", { name: "Toggle workspace navigation" });
  await page.screenshot({ path: testInfo.outputPath("workspace-overview-expanded.png"), fullPage: true });
  await toggle.focus();
  await page.keyboard.press("Enter");
  await expect(toggle).toHaveAttribute("aria-expanded", "false");
  await expect(nav.getByRole("link", { name: "Overview", exact: true })).toHaveAttribute("title", "Overview");
  await page.screenshot({ path: testInfo.outputPath("workspace-overview-collapsed.png"), fullPage: true });
  await toggle.click();
  const coreReads = () => reads.filter(path => ["/api/internships-v2/history", "/api/internships-v2/workspaces/shell"].includes(path)).length;
  const beforeNavigation = coreReads();
  await openWorkspaceSection(page, "Tasks");
  await expect(page.getByRole("heading", { name: "Current task" })).toBeVisible();
  const draft = page.getByLabel("Document draft");
  await draft.fill("An unsaved working draft");
  await page.screenshot({ path: testInfo.outputPath("workspace-tasks.png"), fullPage: true });
  await openWorkspaceSection(page, "Virtual workplace");
  await expect(page.getByRole("heading", { name: "Team chat" })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("workspace-workplace.png"), fullPage: true });
  await page.goBack();
  await expect(draft).toHaveValue("An unsaved working draft");
  await page.goForward();
  await expect(page).toHaveURL(/section=workplace/);
  await openWorkspaceSection(page, "Sprint reviews");
  await expect(page.getByRole("heading", { name: "Sprint progression" })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("workspace-reviews.png"), fullPage: true });
  await openWorkspaceSection(page, "Performance");
  await expect(page.getByText(/after your first finalized sprint review/)).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("workspace-performance.png"), fullPage: true });
  await openWorkspaceSection(page, "Project brief");
  await expect(page.getByText("Coordinate library catalogue access.")).toBeVisible();
  await expect(page.getByText("React", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: /Request alternative|Accept & start/ })).toHaveCount(0);
  await page.screenshot({ path: testInfo.outputPath("workspace-brief.png"), fullPage: true });
  await openWorkspaceSection(page, "My Internships");
  await expect(page.getByRole("link", { name: title })).toHaveAttribute("aria-current", "page");
  await openWorkspaceSection(page, "Profile");
  await expect(page.getByText("Example College")).toBeVisible();
  await openWorkspaceSection(page, "View Baseline Results");
  await expect(page.getByText("75.00%")).toBeVisible();
  await expect(page.getByRole("button", { name: "Continue to internships" })).toHaveCount(0);
  expect(reads).toContain("/api/baseline-v2/pinned-attempt/result");
  expect(coreReads()).toBe(beforeNavigation);
  expect(writes.every(path => path.endsWith("/draft"))).toBe(true);
  await openWorkspaceSection(page, "Project brief");
  await page.reload();
  await expect(page).toHaveURL(/workspace=shell&section=brief/);
  await expect(page.getByText("Coordinate library catalogue access.")).toBeVisible();

  for (const width of [1440, 1280, 1024, 768, 390]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
  }
  await toggle.click();
  const dialog = page.getByRole("dialog", { name: "Workspace navigation" });
  await expect(dialog).toBeVisible();
  await expect(dialog.getByRole("link", { name: "Project brief" })).toHaveAttribute("aria-current", "page");
  await page.screenshot({ path: testInfo.outputPath("workspace-mobile-drawer.png"), fullPage: true });
  await page.keyboard.press("Escape");
  await expect(dialog).not.toBeVisible();
  await expect(toggle).toBeFocused();

  status = "sprint_review";
  sprintStatus = "review";
  await page.reload();
  await openWorkspaceSection(page, "Sprint reviews");
  await expect(page.getByRole("timer")).toBeVisible();
  const defenceReads = () => reads.filter(path => path.endsWith("/defence")).length;
  const beforeDefenceNavigation = defenceReads();
  await openWorkspaceSection(page, "Overview");
  await expect(page.getByRole("button", { name: "Pause internship" })).toBeDisabled();
  await openWorkspaceSection(page, "Sprint reviews");
  await expect(page.getByLabel("Explain your catalogue requirements.")).toHaveValue("Previously saved answer");
  expect(defenceReads()).toBe(beforeDefenceNavigation);
  expect(writes.some(path => path.endsWith("/defence/start"))).toBe(false);

  status = "completed";
  sprintStatus = "completed";
  await page.reload();
  await expect(page.getByRole("button", { name: /Download.*PDF/i })).toBeVisible();
  await expect(page.getByText("35/100 · Weak", { exact: true }).filter({ visible: true })).toBeVisible();
  await expect(page.getByText(/system-unavailable opportunities. No student failure recorded/)).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("phase4-final-assessment.png"), fullPage: true });
  await openWorkspaceSection(page, "Performance");
  await page.getByText(/Cumulative assessment through Sprint/).click();
  await expect(page.getByText("Code quality · 85/100", { exact: true })).toBeVisible();
  await expect(page.getByText("35/100 · Weak", { exact: true }).filter({ visible: true })).toBeVisible();
  await expect(page.getByText("Low proficiency with sufficient evidence.").filter({ visible: true })).toBeVisible();
  await expect(page.getByText("Unassessed · Insufficient evidence", { exact: true }).filter({ visible: true })).toBeVisible();
  await expect(page.getByText("Two independent responses omitted required handoff details.").filter({ visible: true })).toBeVisible();
  await page.getByText("Recorded behavioural facts", { exact: true }).filter({ visible: true }).click();
  await expect(page.getByText("I will include the status in the handoff notes.", { exact: true }).filter({ visible: true })).toBeVisible();
  await expect(page.getByText(/Recorded review: accepted response. Test execution unverified/).filter({ visible: true })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("phase4-cumulative-assessment.png"), fullPage: true });
  await openWorkspaceSection(page, "Virtual workplace");
  await page.getByRole("link", { name: "Workplace Inbox" }).click();
  await expect(page.getByText("35/100 · Weak", { exact: true }).filter({ visible: true })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("phase4-workplace-assessment.png"), fullPage: true });
  await openWorkspaceSection(page, "Performance");
  await page.getByText(/Cumulative assessment through Sprint/).click();
  await expect(page.getByText("Catalogue design · 76/100", { exact: true })).toBeVisible();
});

test("an unauthorized workspace does not open the shell or expose its content", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("aiwse:auth", JSON.stringify({
    studentId: "unauthorized", role: "student", token: "synthetic",
  })));
  await page.route("**/api/internships-v2/**", route => {
    const path = new URL(route.request().url()).pathname;
    return path.endsWith("/history") ? route.fulfill({ json: [] })
      : route.fulfill({ status: 404, json: { detail: { code: "INTERNSHIP_NOT_FOUND" } } });
  });
  await page.goto("/internships?workspace=another-student&section=brief");
  await expect(page.getByRole("alert")).toContainText("INTERNSHIP_NOT_FOUND");
  await expect(page.getByRole("navigation", { name: "Internship navigation" })).toHaveCount(0);
});

test("reconciles lifecycle writes and locks controls while the outcome is unresolved", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("aiwse:auth", JSON.stringify({
    studentId: "lifecycle", role: "student", token: "synthetic",
  })));
  let status = "active";
  let interrupted = true;
  let failCheck = false;
  let commit = true;
  let writes = 0;
  let reviewing = false;
  const path = "/api/internships-v2/workspaces/lifecycle";
  await page.route(url => url.pathname.startsWith("/api/internships-v2/"), route => {
    const url = new URL(route.request().url());
    const suffix = url.pathname.replace(path, "");
    if (suffix === "/timing" && route.request().method() === "POST") {
      writes++;
      const action = route.request().postDataJSON().action;
      if (commit) status = { pause: "paused", resume: reviewing ? "sprint_review" : "active", discontinue: "discontinued" }[action];
      if (interrupted) return route.abort();
    }
    if (suffix === "/timing") {
      if (failCheck) return route.abort();
      return route.fulfill({ json: { status, planned_seconds: 2419200, elapsed_seconds: status === "paused" ? 3600 : 7200,
        pause_count: Number(status === "paused"), sprints: [] } });
    }
    if (suffix === "") return route.fulfill({ json: {
      id: "lifecycle", title: "Lifecycle project", status, locked_stack: [], initial_difficulty: "BEGINNER",
      sprints: [{ number: 1, name: "Foundation", planned_days: 7, status: reviewing ? "review" : "active", slots: [
        { id: "task-slot", objective: "Implement foundation", status: "started" },
        { id: "conditional-slot", objective: "Check quality", status: "conditional_pass" },
        { id: "accepted-slot", objective: "Supply evidence", status: "accepted" },
      ] }],
    } });
    if (suffix.endsWith("/defence")) return route.fulfill({ json: {
      status: "ready", questions: [], answers: {}, accepted_work: [], server_time: new Date().toISOString(),
    } });
    if (suffix === "/task") return route.fulfill({ json: { task_id: "historical-task", status: "started", task: {
      title: "Current fixture task", difficulty: "INTERMEDIATE", expected_hours: [2, 4], requirements: [], criteria: [],
      submission_format: "document",
    } } });
    if (suffix === "/submitted-tasks") return route.fulfill({ json: [{
      task_id: "historical-task", slot_id: "task-slot", sequence: 1, title: "Historical task evidence", status: "started",
    }] });
    if (suffix.endsWith("/submissions")) return route.fulfill({ json: {
      format: "document", can_submit: true, draft: { revision: 1, document: "Saved work" }, scores: {},
      unrelated_count: 0, submissions: [{ id: "saved-submission", version: 1, status: "failed" }],
    } });
    if (suffix === "/workplace/chat") return route.fulfill({ json: { ...workspaceFixtures[suffix], can_send: true, remaining: 4 } });
    if (suffix === "/workplace/events") return route.fulfill({ json: { events: [], eligible: true } });
    const fixture = workspaceFixtures[suffix];
    return route.fulfill({ json: fixture ?? [] });
  });
  await page.goto("/internships?workspace=lifecycle");
  await expect(page.getByText("Initial baseline difficulty · beginner")).toBeVisible();
  await expect(page.getByText("Current fixture task · Current task difficulty · intermediate", { exact: true })).toBeVisible();
  await expect(page.getByText(/1 of 3 core tasks fully approved.*1 conditionally approved/)).toBeVisible();
  await openWorkspaceSection(page, "Tasks");
  await expect(page.getByLabel("Document draft")).toBeVisible();
  await openWorkspaceSection(page, "Virtual workplace");
  await expect(page.getByRole("button", { name: "Send workplace message" })).toBeVisible();
  await openWorkspaceSection(page, "Overview");
  const pause = page.getByRole("button", { name: "Pause internship" });
  const resume = page.getByRole("button", { name: "Resume internship" });
  await pause.click();
  await expect(resume).toBeVisible();
  await expect(page.getByText(/1.0 hours actionable elapsed/)).toBeVisible();
  await openWorkspaceSection(page, "Tasks");
  await expect(page.getByLabel("Document draft")).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Retry evaluation" })).toHaveCount(0);
  await openWorkspaceSection(page, "Virtual workplace");
  await expect(page.getByRole("button", { name: "Send workplace message" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Check for a workplace event" })).toHaveCount(0);
  await openWorkspaceSection(page, "Overview");
  failCheck = true;
  await resume.click();
  await expect(page.getByRole("button", { name: "Retry status check" })).toBeVisible();
  await expect(resume).toBeDisabled();
  await expect(page.getByRole("button", { name: "Discontinue internship" })).toBeDisabled();
  failCheck = false;
  await page.getByRole("button", { name: "Retry status check" }).click();
  await expect(pause).toBeEnabled();
  expect(writes).toBe(2);
  commit = false;
  await pause.click();
  await expect(pause).toBeEnabled();
  await expect(resume).toHaveCount(0);
  commit = true;
  interrupted = false;
  await pause.click();
  await expect(resume).toBeEnabled();
  await resume.click();
  await expect(pause).toBeEnabled();
  reviewing = true;
  status = "sprint_review";
  await page.reload();
  await openWorkspaceSection(page, "Sprint reviews");
  await expect(page.getByRole("button", { name: "Start defence" })).toBeEnabled();
  await openWorkspaceSection(page, "Overview");
  await pause.click();
  await expect(resume).toBeEnabled();
  await openWorkspaceSection(page, "Sprint reviews");
  await expect(page.getByRole("button", { name: "Start defence" })).toHaveCount(0);
  await openWorkspaceSection(page, "Overview");
  interrupted = true;
  await page.getByRole("button", { name: "Discontinue internship" }).click();
  await page.getByLabel("Reason for discontinuing").fill("Synthetic audit case");
  await page.getByRole("button", { name: "Confirm discontinuation" }).click();
  await expect(page.getByText(/discontinued ·/)).toBeVisible();
  await expect(page.getByText("Task in progress.")).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Current task" })).toHaveCount(0);
  await openWorkspaceSection(page, "Tasks");
  await page.getByRole("button", { name: /Historical task evidence/ }).click();
  await expect(page.getByText("Practical submission")).toBeVisible();
  await expect(page.getByLabel("Document draft")).toHaveCount(0);
  status = "completed";
  await openWorkspaceSection(page, "Overview");
  await page.reload();
  await expect(page.getByText(/completed ·/)).toBeVisible();
  await expect(page.getByRole("button", { name: "Discontinue internship" })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Current task" })).toHaveCount(0);
});

test("a late generation read cannot update a different workspace", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("aiwse:auth", JSON.stringify({
    studentId: "lifecycle", role: "student", token: "synthetic",
  })));
  let firstReads = 0;
  let release;
  const delayed = new Promise(resolve => { release = resolve; });
  let pollingStarted;
  const polling = new Promise(resolve => { pollingStarted = resolve; });
  await page.route("**/api/internships-v2/**", async route => {
    const suffix = new URL(route.request().url()).pathname.split("/api/internships-v2")[1];
    if (suffix === "/history") return route.fulfill({ json: [
      { id: "first", title: "First workspace", status: "active" },
      { id: "second", title: "Second workspace", status: "completed" },
    ] });
    const [, , id, resource] = suffix.split("/");
    const status = id === "first" ? "active" : "completed";
    if (!resource) return route.fulfill({ json: { id, title: id === "first" ? "First workspace" : "Second workspace",
      status, locked_stack: [], sprints: [] } });
    if (resource === "timing") return route.fulfill({ json: { status, planned_seconds: 2419200, sprints: [] } });
    if (resource === "task" && id === "first") {
      firstReads++;
      if (firstReads > 1) {
        pollingStarted();
        await delayed;
      }
      return route.fulfill({ json: { status: firstReads === 1 ? "generating" : "generation_failed" } }).catch(() => {});
    }
    if (resource === "task") return route.fulfill({ json: null });
    return route.fulfill({ json: workspaceFixtures[suffix.replace(`/workspaces/${id}`, "")] ?? [] });
  });
  await page.goto("/internships?workspace=first&section=tasks");
  try {
    await expect(page.getByText("Generating and independently verifying the task…")).toBeVisible();
    await polling;
    await openWorkspaceSection(page, "My Internships");
    await page.getByRole("link", { name: "Second workspace" }).click();
    await expect(page.getByRole("heading", { name: "Second workspace" })).toBeVisible();
  } finally { release(); }
  await page.waitForTimeout(2700);
  expect(firstReads).toBe(2);
  await expect(page.getByRole("heading", { name: "Second workspace" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Retry task generation" })).toHaveCount(0);
});

test("generation polling reads only the task until a terminal result", async ({ page }, testInfo) => {
  await page.addInitScript(() => localStorage.setItem("aiwse:auth", JSON.stringify({
    studentId: "polling", role: "student", token: "synthetic",
  })));
  const reads = [];
  let taskReads = 0;
  let retries = 0;
  let status = "generating";
  let workspaceStatus = "active";
  const prefix = "/api/internships-v2";
  const workspacePath = "/workspaces/polling";
  await page.route(url => url.pathname.startsWith(prefix), route => {
    const path = new URL(route.request().url()).pathname.slice(prefix.length);
    reads.push(path);
    const suffix = path.replace(workspacePath, "");
    if (path === workspacePath) return route.fulfill({ json: {
      id: "polling", title: "Polling project", status: workspaceStatus, locked_stack: [], sprints: [],
    } });
    if (suffix === "/task") {
      taskReads++;
      return route.fulfill({ json: { status: taskReads >= 4 ? status === "generating" ? "generation_failed" : status : "generating",
        task_id: status === "available" ? "generated-task" : null, task: status === "available" ? {
          title: "Generated task", difficulty: "BEGINNER", expected_hours: [2, 4], requirements: [], criteria: [],
        } : null,
      } });
    }
    if (suffix === "/timing") return route.fulfill({ json: { status: workspaceStatus, planned_seconds: 2419200, elapsed_seconds: 0, pause_count: 0, sprints: [] } });
    if (suffix === "/task/retry") {
      retries++;
      return route.fulfill({ json: { status: "available" } });
    }
    return route.fulfill({ json: workspaceFixtures[suffix] ?? [] });
  });
  await page.goto("/internships?workspace=polling&section=tasks");
  await expect(page.getByText("Generating and independently verifying the task…")).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("assignment-preparing.png") });
  reads.length = 0;
  await openWorkspaceSection(page, "Overview");
  await openWorkspaceSection(page, "Tasks");
  await expect(page.getByRole("button", { name: "Retry task generation" })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("assignment-failed.png") });
  const measured = reads.filter(path => !path.includes("/workplace/"));
  expect(measured).toEqual([workspacePath + "/task", workspacePath + "/task", workspacePath + "/task", workspacePath]);
  await page.waitForTimeout(2700);
  expect(taskReads).toBe(4);
  // Replay the previous refresher's exact sequence against the same intercepted endpoints.
  reads.length = 0;
  await page.evaluate(async ({ prefix, workspacePath }) => {
    for (let tick = 0; tick < 3; tick++) {
      await fetch(prefix + "/history");
      await Promise.all(["", "/task", "/artifacts", "/submitted-tasks"].map(suffix => fetch(prefix + workspacePath + suffix)));
    }
  }, { prefix, workspacePath });
  expect(reads).toHaveLength(15);
  console.log(`Generation status window: ${reads.length} prior-sequence requests; ${measured.length} current requests.`);
  await openWorkspaceSection(page, "Overview");
  await expect(page.getByRole("heading", { name: "Unable to prepare your assignment" })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("assignment-retry-from-overview.png") });
  status = "available";
  await page.getByRole("button", { name: "Retry task generation" }).click();
  await expect(page.getByRole("button", { name: "Start task" })).toBeVisible();
  expect(retries).toBe(1);
  await openWorkspaceSection(page, "Tasks");
  await expect(page.getByRole("heading", { name: "Generated task" })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("assignment-available.png") });
  status = "generation_failed";
  workspaceStatus = "paused";
  await page.reload();
  await expect(page.getByText("Resume the internship from Overview to retry assignment preparation.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Retry task generation" })).toHaveCount(0);
  await expect(page.getByRole("link", { name: "Open internship overview" })).toBeVisible();
  workspaceStatus = "discontinued";
  await page.reload();
  await openWorkspaceSection(page, "Overview");
  await expect(page.getByRole("heading", { name: "Polling project" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Retry task generation" })).toHaveCount(0);
});

const eligible = {
  profile_revision_id: "fixture-revision", confirmed_stack_id: "fixture-stack", skill_snapshot_id: "fixture-skills",
  baseline_attempt_id: "fixture-baseline", domain_id: "web_development", role_id: "frontend_developer",
  initial_difficulty: "BEGINNER",
};
const framework = { role_id: eligible.role_id, sprints: Array.from({ length: 4 }, (_, index) => ({
  number: index + 1, name: ["Foundation", "Feature development", "Refinement", "Handoff"][index],
  planned_days: 7, slots: Array.from({ length: 5 }, () => ({ artifact_categories: ["source_code"] })),
})) };

async function installPreparationProfile(page) {
  await page.route("**/api/students/me/technical-profile-v2", route => route.fulfill({ json: {
    finalized: {
      revision: { id: eligible.profile_revision_id, domain_label: "Web Development", role_label: "Frontend Developer" },
      confirmed_stack_id: eligible.confirmed_stack_id, snapshot_id: eligible.skill_snapshot_id,
      candidate_id: "fixture-confirmed", fingerprint: "fixture-fingerprint",
      skills: Array.from({ length: 12 }, (_, index) => ({
        id: `skill-${index}`, name: index === 0 ? "Accessible component design" : `Approved implementation skill ${index + 1}`,
        self_rating: 5,
      })),
    },
  } }));
  await page.route("**/api/students/me/technical-profile-v2/drafts/fixture-revision", route => route.fulfill({ json: {
    candidates: [
      { id: "fixture-rejected", submitted_choices: [{ technology: "Discarded prototype" }] },
      { id: "fixture-confirmed", fingerprint: "fixture-fingerprint",
        submitted_choices: ["Svelte", "TypeScript", "UnoCSS"].map(technology => ({ technology })) },
    ],
  } }));
}

const restoredProject = {
  id: "prepared-original", original_id: null, status: "verified", blueprint: {
    title: "Library reservations", workplace_context: "Library staff", scenario: "Manage bookings.",
    technology_ids: ["svelte", "typescript", "unocss"], objectives: ["Track availability"],
    scope_boundaries: ["Local only"], out_of_scope: ["External services"], milestones: [], slots: [],
  },
};

test("restores an in-flight alternative without replaying its request", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("aiwse:auth", JSON.stringify({
    studentId: "briefing-fixture", role: "student", token: "fixture",
  })));
  await installPreparationProfile(page);
  const alternative = { id: "saved-alternative", original_id: restoredProject.id, status: "generating" };
  const writes = [];
  await page.route("**/api/internships-v2/**", route => {
    const endpoint = new URL(route.request().url()).pathname.split("/api/internships-v2")[1];
    if (route.request().method() === "POST") writes.push(endpoint);
    if (endpoint === "/eligibility") return route.fulfill({ json: eligible });
    if (endpoint === "/frameworks/frontend_developer") return route.fulfill({ json: framework });
    if (endpoint === "/blueprints") return route.fulfill({ json: [restoredProject, alternative] });
    if (endpoint === "/blueprints/saved-alternative/retry") {
      alternative.status = "verified";
      alternative.blueprint = {
        ...restoredProject.blueprint, title: "Equipment checkout",
        business_domain: "Workshop inventory",
        milestones: framework.sprints.map(sprint => ({
          sprint_number: sprint.number, description: `Checkout milestone ${sprint.number}`,
          deliverables: [`Checkout evidence ${sprint.number}`],
        })),
      };
      return route.fulfill({ json: alternative });
    }
    return route.fulfill({ json: [] });
  });
  await page.goto("/internships");
  await expect(page.getByText("Preparing your alternative project…")).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: restoredProject.blueprint.title })).toBeVisible();
  await expect(page.getByText("Preparing your alternative project…")).toBeVisible();
  await expect(page.getByRole("button", { name: "Accept & start internship" })).toBeDisabled();
  alternative.status = "failed";
  alternative.failure_kind = "semantic";
  alternative.retryable = true;
  await expect(page.getByRole("button", { name: "Retry alternative blueprint" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Request alternative project" })).toHaveCount(0);
  expect(writes).toEqual([]);
  await expect(page.getByRole("alert")).toContainText("didn’t pass project verification");
  await page.getByRole("button", { name: "Retry alternative blueprint" }).click();
  await page.getByRole("radio", { name: /Equipment checkout/ }).check();
  await expect(page.getByText("Workshop inventory")).toBeVisible();
  const sprints = page.locator(".briefing-roadmap summary");
  await expect(sprints).toHaveCount(4);
  for (let index = 0; index < 4; index++) {
    if (index > 0) await sprints.nth(index).click();
    await expect(page.getByText(`Checkout evidence ${index + 1}`, { exact: true })).toBeVisible();
  }
  expect(writes).toEqual(["/blueprints/saved-alternative/retry"]);
});

test("renders the confirmed custom stack and framework, then tracks generation and retry", async ({ page }, testInfo) => {
  await page.addInitScript(() => localStorage.setItem("aiwse:auth", JSON.stringify({
    studentId: "preparation-fixture", role: "student", token: "fixture",
  })));
  await installPreparationProfile(page);
  let candidates = [];
  let prepares = 0;
  let retries = 0;
  let confirms = 0;
  let release;
  const generating = new Promise(resolve => { release = resolve; });
  await page.context().route("**/api/internships-v2/**", async route => {
    const endpoint = new URL(route.request().url()).pathname.split("/api/internships-v2")[1];
    if (endpoint === "/eligibility") return route.fulfill({ json: { ...eligible, initial_difficulty: "INTERMEDIATE" } });
    if (endpoint === "/frameworks/frontend_developer") return route.fulfill({ json: framework });
    if (endpoint === "/blueprints") return route.fulfill({ json: candidates });
    if (endpoint === "/blueprints/prepare") {
      prepares++;
      candidates = [{ ...restoredProject, status: "generating", blueprint: null }];
      await generating;
      return route.fulfill({ json: candidates[0] });
    }
    if (endpoint === "/blueprints/prepared-original/retry") {
      retries++;
      candidates = [restoredProject];
      return route.fulfill({ json: restoredProject });
    }
    if (endpoint.endsWith("/confirm")) confirms++;
    return route.fulfill({ json: [] });
  });
  await page.goto("/internships");
  try {
    await expect(page.getByRole("heading", { name: "You are ready to begin" })).toBeVisible();
    await expect(page.getByText("Web Development", { exact: true })).toBeVisible();
    await expect(page.getByText("Frontend Developer", { exact: true })).toBeVisible();
    await expect(page.getByText("Svelte, TypeScript, UnoCSS")).toBeVisible();
    await expect(page.getByText("Discarded prototype")).toHaveCount(0);
    await expect(page.getByText("Intermediate", { exact: true })).toBeVisible();
    await expect(page.getByText("Approved implementation skill 12")).toBeVisible();
    await expect(page.getByText("28 days", { exact: true })).toBeVisible();
    await expect(page.getByRole("region", { name: "Internship structure" }).getByText("4", { exact: true })).toBeVisible();
    await expect(page.getByText("20", { exact: true })).toBeVisible();
    await expect(page.getByRole("listitem").filter({ hasText: "Project briefing" })).toHaveAttribute("aria-current", "step");
    expect(prepares).toBe(0);
    for (const width of [1440, 1280, 1024, 768, 390]) {
      await page.setViewportSize({ width, height: 900 });
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
      if (width === 1440 || width === 390) {
        await page.screenshot({ path: testInfo.outputPath(`internship-preparation-${width}.png`), fullPage: true });
      }
    }
    await page.keyboard.press("Tab");
    await expect(page.getByRole("button", { name: "Sign out" })).toBeFocused();
    await page.keyboard.press("Tab");
    const generate = page.getByRole("button", { name: "Generate internship project" });
    await expect(generate).toBeFocused();
    await expect(generate).toHaveCSS("outline-style", "solid");
    await page.keyboard.press("Enter");
    await expect(page.getByRole("heading", { name: "Preparing your internship project" })).toBeVisible();
    await expect(generate).toHaveCount(0);
    await page.keyboard.press("Enter");
    await expect.poll(() => prepares).toBe(1);
    const resumed = await page.context().newPage();
    try {
      await resumed.goto("/internships");
      await expect(resumed.getByText("Your internship has not started yet.")).toBeVisible();
      await resumed.setViewportSize({ width: 1440, height: 900 });
      await resumed.screenshot({ path: testInfo.outputPath("internship-preparation-loading.png"), fullPage: true });
    } finally {
      await resumed.close();
    }
    candidates = [{ ...restoredProject, status: "failed", failure_code: "invalid_skill_opportunity", blueprint: null }];
    release();
    await expect(page.getByRole("heading", { name: "Unable to prepare your project" })).toBeVisible();
    await page.screenshot({ path: testInfo.outputPath("internship-preparation-failure.png"), fullPage: true });
    await page.getByRole("button", { name: "Retry blueprint" }).click();
    await expect(page.getByRole("heading", { name: restoredProject.blueprint.title })).toBeVisible();
    await page.reload();
    await expect(page.getByRole("heading", { name: restoredProject.blueprint.title })).toBeVisible();
    expect([prepares, retries, confirms]).toEqual([1, 1, 0]);
  } finally {
    release();
  }
});

test("reconciles an interrupted preparation without preparing or accepting again", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("aiwse:auth", JSON.stringify({
    studentId: "preparation-fixture", role: "student", token: "fixture",
  })));
  await installPreparationProfile(page);
  let submitted = false;
  let listingUnavailable = true;
  const operations = [];
  await page.route("**/api/internships-v2/**", route => {
    const endpoint = new URL(route.request().url()).pathname.split("/api/internships-v2")[1];
    if (route.request().method() === "POST") operations.push(endpoint);
    if (endpoint === "/eligibility") return route.fulfill({ json: eligible });
    if (endpoint === "/frameworks/frontend_developer") return route.fulfill({ json: framework });
    if (endpoint === "/blueprints") {
      if (submitted && listingUnavailable) {
        listingUnavailable = false;
        return route.abort();
      }
      return route.fulfill({ json: submitted ? [restoredProject] : [] });
    }
    if (endpoint === "/blueprints/prepare") {
      submitted = true;
      return route.abort();
    }
    return route.fulfill({ json: [] });
  });
  await page.goto("/internships");
  await page.getByRole("button", { name: "Generate internship project" }).click();
  await expect(page.getByRole("heading", { name: "Check your project status" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Retry blueprint" })).toHaveCount(0);
  await page.getByRole("button", { name: "Check project status" }).click();
  await expect(page.getByRole("heading", { name: restoredProject.blueprint.title })).toBeVisible();
  expect(operations).toEqual(["/blueprints/prepare"]);
});

test("waits for eligibility and hides generation when prerequisites are incomplete", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("aiwse:auth", JSON.stringify({
    studentId: "preparation-fixture", role: "student", token: "fixture",
  })));
  let release;
  const waiting = new Promise(resolve => { release = resolve; });
  await page.route("**/api/internships-v2/**", async route => {
    if (new URL(route.request().url()).pathname.endsWith("/eligibility")) {
      await waiting;
      return route.fulfill({ status: 409, json: { detail: { code: "CURRENT_BASELINE_REQUIRED" } } });
    }
    return route.fulfill({ json: [] });
  });
  await page.goto("/internships");
  try {
    await expect(page.getByText("Checking internship eligibility…")).toBeVisible();
    await expect(page.getByText("You are ready to begin")).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Generate internship project" })).toHaveCount(0);
  } finally {
    release();
  }
  await expect(page.getByRole("link", { name: "Return to internship setup" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Generate internship project" })).toHaveCount(0);
});

test("signing out from preparation preserves the saved candidate for re-login", async ({ page }) => {
  const candidate = { id: "saved-failure", original_id: null, status: "failed", failure_code: "invalid_skill_opportunity", blueprint: null };
  const mutations = [];
  await page.route(url => url.pathname.startsWith("/api/"), route => {
    const path = new URL(route.request().url()).pathname;
    if (path === "/api/auth/login") return route.fulfill({ json: {
      student_id: "saved-student", access_token: "fixture", role: "student", email: "student@example.invalid",
    } });
    if (route.request().method() !== "GET") mutations.push(path);
    if (path.endsWith("/configuration")) return route.fulfill({ json: { next_action: "check_internship_eligibility" } });
    if (path.endsWith("/eligibility")) return route.fulfill({ json: eligible });
    if (path.endsWith("/blueprints")) return route.fulfill({ json: [candidate] });
    return route.fulfill({ json: [] });
  });
  async function signIn() {
    await page.getByLabel("Email address").fill("student@example.invalid");
    await page.getByLabel("Password", { exact: true }).fill("fixture-password-1234");
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Unable to prepare your project" })).toBeVisible();
  }
  await page.goto("/login");
  await signIn();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Welcome back" })).toBeVisible();
  await signIn();
  await expect(page.getByRole("button", { name: "Retry blueprint" })).toBeVisible();
  expect(mutations).toEqual([]);
});

test("student reviews a verified blueprint, resumes after task generation fails, and starts the task", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.addInitScript(() => localStorage.setItem("aiwse:auth", JSON.stringify({
    studentId: "browser-test-student", role: "student", token: "browser-fixture-token",
  })));
  const blueprint = {
    title: "Community Library",
    workplace_context: "A simulated library team",
    scenario: "Manage event reservations locally.",
    problem_statement: "Staff cannot reliably track remaining venue capacity.",
    stakeholders: ["Booking coordinators"],
    objectives: ["Track capacity"],
    modules: ["Reservations · Maintain local bookings."],
    functional_requirements: ["Record a booking."],
    nonfunctional_requirements: ["Maintain a reproducible local setup."],
    resources: { development_environment: "local", dataset_strategy: "synthetic", assumptions: ["Sample bookings can be prepared locally."] },
    scope_boundaries: ["One branch"],
    out_of_scope: ["Paid integrations"],
    milestones: Array.from({ length: 4 }, (_, index) => ({ sprint_number: index + 1, description: "Build the next project capability" })),
    slots: [{ artifact_categories: ["project_readme"], context: "Hidden future task instructions" }],
    technology_ids: ["svelte", "typescript", "unocss"],
  };
  const original = { id: "original", original_id: null, status: "verified", blueprint };
  const alternate = {
    id: "alternate", original_id: "original", status: "verified",
    blueprint: { ...blueprint, title: "Community Workshop Enrollment and Equipment Reservations", scenario: "Coordinate workshop enrollment." },
  };
  let candidates = [];
  let workspace = null;
  let task = null;
  let blueprintRetries = 0;
  let releaseAlternative;
  const waitForAlternative = new Promise(resolve => { releaseAlternative = resolve; });
  let releaseConfirmation;
  const waitForConfirmation = new Promise(resolve => { releaseConfirmation = resolve; });
  let confirmations = 0;
  await installPreparationProfile(page);
  await page.route("**/api/internships-v2/**", async route => {
    const request = route.request();
    const endpoint = new URL(request.url()).pathname.split("/api/internships-v2")[1];
    const isPost = request.method() === "POST";
    if (endpoint === "/history") return route.fulfill({ json: workspace ? [workspace] : [] });
    if (endpoint === "/eligibility") return route.fulfill({
      json: eligible,
    });
    if (endpoint === "/frameworks/frontend_developer") return route.fulfill({ json: framework });
    if (endpoint === "/blueprints") return route.fulfill({ json: candidates });
    if (isPost && endpoint === "/blueprints/prepare") {
      const failed = { id: original.id, original_id: null, status: "failed", failure_code: "invalid_skill_opportunity" };
      candidates = [failed];
      return route.fulfill({ json: failed });
    }
    if (isPost && endpoint === "/blueprints/original/retry") {
      blueprintRetries++;
      candidates = [original];
      return route.fulfill({ json: original });
    }
    if (isPost && endpoint === "/blueprints/original/alternative") {
      await waitForAlternative;
      candidates = [original, alternate];
      return route.fulfill({ json: alternate });
    }
    if (isPost && endpoint === "/blueprints/alternate/confirm") {
      confirmations++;
      await waitForConfirmation;
      workspace = {
        id: "workspace", blueprint_id: alternate.id, title: alternate.blueprint.title, status: "active",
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
    const workspaceFixture = workspaceFixtures[endpoint.replace("/workspaces/workspace", "")];
    if (workspaceFixture) return route.fulfill({ json: workspaceFixture });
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
  await page.getByRole("button", { name: "Generate internship project" }).click();
  await expect(page.getByRole("alert")).toContainText("Your technical profile and assessment results are safe");
  await expect(page.getByRole("button", { name: "Accept & start internship" })).toHaveCount(0);
  await page.getByRole("button", { name: "Retry blueprint" }).click();
  await expect(page.getByRole("heading", { name: "Community Library" })).toBeVisible();
  expect(blueprintRetries).toBe(1);
  await expect(page.getByText(blueprint.problem_statement)).toBeVisible();
  await expect(page.getByText(blueprint.scenario)).toBeVisible();
  await expect(page.getByText("Booking coordinators")).toBeVisible();
  await expect(page.getByText(blueprint.modules[0])).toBeVisible();
  await expect(page.getByText(blueprint.functional_requirements[0])).toBeVisible();
  await expect(page.getByText("Svelte", { exact: true })).toBeVisible();
  await expect(page.getByText("Beginner", { exact: true })).toBeVisible();
  await expect(page.getByText("Hidden future task instructions")).toHaveCount(0);
  const sprints = page.locator(".briefing-roadmap summary");
  await expect(sprints).toHaveCount(4);
  await sprints.nth(1).focus();
  await page.keyboard.press("Enter");
  await expect(sprints.nth(1).locator("..")).toHaveAttribute("open", "");
  for (const width of [1440, 1280, 1024, 768, 390]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width);
    if (width === 1440 || width === 390) await page.screenshot({
      path: testInfo.outputPath(`project-briefing-${width}.png`), fullPage: true,
    });
  }
  await sprints.nth(2).click();
  await sprints.nth(3).click();
  await page.locator(".briefing-roadmap").locator("..").screenshot({ path: testInfo.outputPath("project-roadmap-expanded.png") });
  const accept = page.getByRole("button", { name: "Accept & start internship" });
  const acknowledge = page.getByRole("checkbox", { name: /I have reviewed the project scope/ });
  await expect(accept).toBeDisabled();
  try {
    await page.getByRole("button", { name: "Request alternative project" }).click();
    await expect(page.getByText("Preparing your alternative project…")).toBeVisible();
    await expect(page.getByRole("heading", { name: "Community Library" })).toBeVisible();
    await expect(accept).toBeDisabled();
    await page.screenshot({ path: testInfo.outputPath("project-alternative-generating.png"), fullPage: true });
  } finally { releaseAlternative(); }
  await expect(page.getByRole("radio", { name: /Community Workshop/ })).toBeVisible();
  await acknowledge.check();
  await page.getByRole("radio", { name: /Community Library/ }).focus();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByRole("heading", { name: "Community Workshop" })).toBeVisible();
  await expect(page.getByText(alternate.blueprint.scenario)).toBeVisible();
  await expect(page.getByText(blueprint.scenario)).toHaveCount(0);
  await expect(acknowledge).not.toBeChecked();
  await expect(page.getByRole("button", { name: "Request alternative project" })).toHaveCount(0);
  await page.screenshot({ path: testInfo.outputPath("project-alternative-selected.png"), fullPage: true });
  await page.reload();
  await expect(page.getByRole("radio", { name: /Community Library/ })).toBeChecked();
  await expect(acknowledge).not.toBeChecked();
  await page.getByRole("radio", { name: /Community Workshop/ }).check();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await acknowledge.check();
  try {
    await accept.click();
    await expect(page.getByText("Confirming your project…")).toBeVisible();
    await expect(accept).toBeDisabled();
    await page.screenshot({ path: testInfo.outputPath("project-confirmation.png"), fullPage: true });
  } finally { releaseConfirmation(); }
  await expect(page.getByRole("heading", { name: "Overview", exact: true })).toBeVisible();
  await openWorkspaceSection(page, "Tasks");
  await expect(page.getByText("The AI provider rejected the configured credentials. Your progress is saved.")).toBeVisible();
  await page.getByRole("button", { name: "Retry task generation" }).click();
  await expect(page.getByRole("heading", { name: "Set up the project" })).toBeVisible();
  await page.getByRole("button", { name: "Start task" }).click();
  await expect(page.getByText("Task in progress.", { exact: false })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "Tasks", exact: true })).toBeVisible();
  await expect(page.getByText("Task in progress.", { exact: false })).toBeVisible();
  await expect(page.getByRole("navigation", { name: "Internship sprints" })).toBeVisible();
  expect(confirmations).toBe(1);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.screenshot({ path: testInfo.outputPath("internship-workspace-mobile.png"), fullPage: true });
});

for (const outcome of ["committed", "still generating", "no workspace", "check unavailable", "stale"]) {
  test(`recovers an ambiguous confirmation: ${outcome}`, async ({ page }, testInfo) => {
    await installPreparationProfile(page);
    await page.addInitScript(() => localStorage.setItem("aiwse:auth", JSON.stringify({
      studentId: "fixture", role: "student", token: "fixture",
    })));
    const candidate = {
      id: "original", original_id: null, status: "verified", blueprint: {
        title: "Library reservations", workplace_context: "Library staff", scenario: "Manage bookings.",
        technology_ids: ["react"], objectives: ["Track books"], scope_boundaries: ["Local only"],
        out_of_scope: ["Paid integrations"], milestones: [], slots: [],
      },
    };
    const workspace = {
      id: "workspace", blueprint_id: candidate.id, title: candidate.blueprint.title,
      status: "active", locked_stack: [], sprints: [],
    };
    let available = [candidate];
    let current = null;
    let confirmations = 0;
    let checks = 0;
    let alternative = false;
    await page.route("**/api/internships-v2/**", async route => {
      const path = new URL(route.request().url()).pathname.split("/api/internships-v2")[1];
      if (path === "/current") {
        checks++;
        if (outcome === "check unavailable" && checks === 1) return route.abort();
        return route.fulfill({ json: current });
      }
      if (path === "/history") return route.fulfill({ json: current ? [current] : [] });
      if (path === "/eligibility") return route.fulfill({ json: eligible });
      if (path === "/frameworks/frontend_developer") return route.fulfill({ json: framework });
      if (path === "/blueprints") return route.fulfill({ json: available });
      if (path === "/blueprints/original/alternative") {
        alternative = true;
        const failed = { id: "alternative", original_id: candidate.id, status: "failed", failure_code: "invalid_skill_opportunity" };
        available = [candidate, failed];
        return route.fulfill({ json: failed });
      }
      if (path === "/blueprints/prepare") {
        available = [candidate];
        return route.fulfill({ json: candidate });
      }
      if (path === "/blueprints/original/confirm") {
        confirmations++;
        if (outcome === "stale") {
          available = [];
          return route.fulfill({ status: 409, json: { detail: { code: "STALE_BLUEPRINT" } } });
        }
        if (outcome !== "no workspace") current = workspace;
        return route.abort();
      }
      if (path === "/workspaces/workspace") return route.fulfill({ json: workspace });
      if (path === "/workspaces/workspace/task") return route.fulfill({ json: outcome === "still generating"
        ? { status: "generating" } : { status: "generation_failed", failure_code: "provider_authentication_failed" } });
      const workspaceFixture = workspaceFixtures[path.replace("/workspaces/workspace", "")];
      if (workspaceFixture) return route.fulfill({ json: workspaceFixture });
      return route.fulfill({ json: [] });
    });
    await page.goto("/internships");
    await expect(page.getByRole("heading", { name: candidate.blueprint.title })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Business problem" })).toHaveCount(0);
    if (outcome === "committed") {
      await page.getByRole("button", { name: "Request alternative project" }).click();
      await expect(page.getByRole("button", { name: "Retry alternative blueprint" })).toBeVisible();
      await expect(page.getByRole("heading", { name: candidate.blueprint.title })).toBeVisible();
      expect(alternative).toBe(true);
    }
    await page.getByRole("checkbox", { name: /I have reviewed the project scope/ }).check();
    await page.getByRole("button", { name: "Accept & start internship" }).click();
    if (outcome === "check unavailable") {
      await expect(page.getByText("We could not confirm whether your internship started.", { exact: false })).toBeVisible();
      await expect(page.getByRole("button", { name: "Accept & start internship" })).toBeDisabled();
      await page.screenshot({ path: testInfo.outputPath("project-confirmation-recovery.png"), fullPage: true });
      await page.getByRole("button", { name: "Retry status check" }).click();
    }
    if (outcome === "no workspace") {
      await expect(page.getByRole("alert")).toContainText("No internship was found");
      await expect(page.getByRole("button", { name: "Accept & start internship" })).toBeDisabled();
    } else if (outcome === "stale") {
      await expect(page.getByRole("button", { name: "Accept & start internship" })).toHaveCount(0);
      await page.getByRole("button", { name: "Generate internship project" }).click();
      await expect(page.getByRole("heading", { name: candidate.blueprint.title })).toBeVisible();
    } else {
      await expect(page).toHaveURL(/workspace=workspace/);
      await openWorkspaceSection(page, "Tasks");
      if (outcome === "still generating") {
        await expect(page.getByText("Generating and independently verifying the task…")).toBeVisible();
      } else {
        await expect(page.getByRole("button", { name: "Retry task generation" })).toBeVisible();
        await page.reload();
        await expect(page.getByRole("button", { name: "Retry task generation" })).toBeVisible();
      }
    }
    expect(confirmations).toBe(1);
  });
}

test("restores the backend workspace after a browser restart and explicit sign-out and re-login", async ({ baseURL }) => {
  const workspace = {
    id: "resume-workspace", title: "Library reservations", status: "active", sprints: [], locked_stack: [],
  };
  let loginCount = 0;
  async function installRoutes(context) {
    await context.route(url => url.pathname.startsWith("/api/"), async route => {
      const path = new URL(route.request().url()).pathname;
      if (path.endsWith("/auth/login")) {
        loginCount++;
        return route.fulfill({ json: {
          student_id: "fixture", access_token: `fixture-${loginCount}`, role: "student", email: "student@example.invalid",
        } });
      }
      if (path.endsWith("/configuration")) {
        return route.fulfill({ json: { next_action: "resume_internship" } });
      }
      if (path.endsWith("/eligibility")) {
        return route.fulfill({ status: 409, json: { detail: { code: "ACTIVE_INTERNSHIP" } } });
      }
      if (path.endsWith("/current") || path.endsWith("/resume-workspace")) return route.fulfill({ json: workspace });
      if (path.endsWith("/task")) return route.fulfill({ json: { status: "generation_failed" } });
      const workspaceFixture = workspaceFixtures[path.split("/resume-workspace")[1]];
      if (workspaceFixture) return route.fulfill({ json: workspaceFixture });
      return route.fulfill({ json: [] });
    });
  }
  async function signIn(page) {
    await page.getByLabel("Email address").fill("student@example.invalid");
    await page.getByLabel("Password", { exact: true }).fill("fixture-password-1234");
    await page.getByRole("button", { name: "Sign in", exact: true }).click();
    await expect(page).toHaveURL(/workspace=resume-workspace/);
    await expect(page.getByRole("heading", { name: workspace.title })).toBeVisible();
    await expect(page.getByRole("button", { name: "Retry task generation" })).toBeVisible();
  }
  const first = await chromium.launch({ channel: "msedge" });
  let storageState;
  try {
    const context = await first.newContext({ baseURL });
    await installRoutes(context);
    const page = await context.newPage();
    await page.goto("/login");
    await signIn(page);
    storageState = await context.storageState();
  } finally {
    await first.close();
  }
  const restarted = await chromium.launch({ channel: "msedge" });
  try {
    const context = await restarted.newContext({ baseURL, storageState });
    await installRoutes(context);
    const page = await context.newPage();
    await page.goto("/internships");
    await expect(page).toHaveURL(/workspace=resume-workspace/);
    await expect(page.getByRole("heading", { name: workspace.title })).toBeVisible();
    await expect(page.getByRole("button", { name: "Retry task generation" })).toBeVisible();
    await page.getByRole("button", { name: "Sign out", exact: true }).click();
    await signIn(page);
    expect(loginCount).toBe(2);
  } finally {
    await restarted.close();
  }
});


test("workplace distinguishes chat restrictions and filters event history on mobile", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.addInitScript(() => localStorage.setItem("aiwse:auth", JSON.stringify({
    studentId: "workplace-audit", role: "student", token: "synthetic",
  })));
  let status = "active";
  const time = "2026-10-01T09:00:00Z";
  await page.route(url => url.pathname.startsWith("/api/"), route => {
    const suffix = new URL(route.request().url()).pathname.split("/workspaces/workplace-audit")[1];
    if (suffix === "") return route.fulfill({ json: {
      id: "workplace-audit", title: "Backend project", status, locked_stack: [],
      sprints: [1, 2, 3, 4].map(number => ({ number, name: "Sprint " + number,
        status: number === 1 ? "completed" : number === 2 ? status === "active" ? "active" : "review" : "locked",
        slots: [], accepted_tasks: 0 })),
    } });
    if (suffix === "/workplace/chat") return route.fulfill({ json: {
      can_send: status === "active", remaining: status === "active" ? 0 : null, message_limit: 10,
      unavailable_reason: status === "active" ? "allowance_exhausted" : "sprint_review",
      agents: [{ id: "manager", name: "Manager" }, { id: "technical_lead", name: "Technical Lead" },
        { id: "quality_reviewer", name: "QA Engineer" }, { id: "peer", name: "Peer Teammate" }],
      messages: [{ id: "qa", agent_id: "quality_reviewer", status: "completed",
        message: "How should I verify ownership?", reply: "**Review both allowed and forbidden cases.**", created_at: time, finished_at: time }],
    } });
    if (suffix === "/workplace/events") return route.fulfill({ json: { eligible: status === "active", recovery: { unavailable: 1, required: status === "active", eligible: status === "active", missing: ["adaptability"] }, events: [
      { id: "resolved", sprint_number: 1, category: "light", status: "resolved",
        delivered_at: time, resolved_at: time,
        opportunity_plan: { assigned_dimensions: ["communication"] },
        specification: { mode: "informational", agent_id: "manager", event_type: "requirement_clarification", description: "Review the milestone." } },
      { id: "skipped", sprint_number: 2, category: "substantial", status: "skipped", failure_code: "event_references_invalid", system_unavailable: true },
      { id: "reserved", sprint_number: 3, category: "light", status: "reserved",
        opportunity_plan: { assigned_dimensions: ["collaboration", "communication"] } },
    ] } });
    if (suffix === "/task" || suffix?.endsWith("/defence")) return route.fulfill({ json: null });
    return route.fulfill({ json: workspaceFixtures[suffix] ?? [] });
  });
  await page.goto("/internships?workspace=workplace-audit&section=workplace");
  await expect(page.getByText("You have used all ten messages for this task.")).toBeVisible();
  await page.getByRole("button", { name: "QA Engineer" }).click();
  await expect(page.getByText("Review both allowed and forbidden cases.")).toBeVisible();
  await expect(page.locator(`time[datetime="${time}"]:visible`)).toHaveCount(2);
  await page.getByRole("link", { name: "Workplace Inbox" }).click();
  await expect(page.getByRole("button", { name: "Prepare replacement assessment" })).toBeVisible();
  await expect(page.getByText("Evidence still needed: adaptability.")).toBeVisible();
  await page.getByText("requirement clarification").click();
  const notice = page.locator("details").filter({ hasText: "Review the milestone." });
  await expect(notice.getByText("Informational", { exact: true })).toBeVisible();
  await expect(notice.getByText("No acknowledgement or response required.")).toBeVisible();
  await expect(notice.locator("time")).toHaveCount(1);
  await expect(notice.getByText("Planned competency opportunities", { exact: false })).toHaveCount(0);
  await page.getByLabel("Sprint", { exact: true }).selectOption("2");
  await page.getByLabel("Event status").selectOption("skipped");
  await page.getByText("substantial workplace event").click();
  await expect(page.getByText("The generated event cited invalid project evidence.")).toBeVisible();
  await expect(page.getByText("requirement clarification")).toHaveCount(0);
  await page.getByLabel("Sprint", { exact: true }).selectOption("3");
  await page.getByLabel("Event status").selectOption("reserved");
  await page.getByText("light workplace event", { exact: true }).click();
  await expect(page.getByText("Assessment depends on demonstrated evidence.", { exact: false })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.getByRole("link", { name: "Team Chat" }).click();
  await expect(page.getByRole("complementary", { name: "Team members" })).toBeVisible();
  status = "sprint_review";
  await page.reload();
  await expect(page.getByText("Team chat is unavailable during sprint review.")).toBeVisible();
  await expect(page.getByText(/messages remaining for this core task/)).toHaveCount(0);
});


test("passive timing outage recovers and never hides a finalized Defence retry", async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem("aiwse:auth", JSON.stringify({
    studentId: "defence-connectivity", role: "student", token: "synthetic",
  })));
  let timingUnavailable = false;
  let posted = 0;
  let finishEvaluation;
  const evaluationResponse = new Promise(resolve => { finishEvaluation = resolve; });
  const defence = { id: "defence", status: "evaluation_failed", failure_code: "invalid_assessment_contract",
    questions: [{ id: "q1", text: "Explain the transaction." }], answers: { q1: "Saved answer." },
    answer_revision: 5, accepted_work: [], server_time: new Date().toISOString() };
  await page.route(url => url.pathname.startsWith("/api/"), async route => {
    const suffix = new URL(route.request().url()).pathname.split("/workspaces/connectivity")[1];
    if (suffix === "") return route.fulfill({ json: {
      id: "connectivity", title: "Connectivity fixture", status: "sprint_review", locked_stack: [],
      sprints: [{ number: 3, name: "Sprint 3", status: "review", planned_days: 7, accepted_tasks: 5,
        review_ready: true, slots: Array.from({ length: 5 }, (_, index) => ({ id: String(index), status: "accepted", objective: "Test" })) }],
    } });
    if (suffix === "/timing") {
      if (timingUnavailable) return route.abort("connectionrefused");
      return route.fulfill({ json: { status: "sprint_review", planned_seconds: 2419200, elapsed_seconds: 20,
        pause_count: 0, sprints: [{ number: 3, overdue: false, remaining_seconds: 100 }] } });
    }
    if (suffix === "/sprints/3/defence") return route.fulfill({ json: defence });
    if (suffix === "/sprints/3/defence/evaluate") {
      expect(route.request().method()).toBe("POST");
      posted++;
      await evaluationResponse;
      return route.abort("connectionrefused");
    }
    if (suffix === "/task") return route.fulfill({ json: null });
    return route.fulfill({ json: workspaceFixtures[suffix] ?? [] });
  });
  await page.goto("/internships?workspace=connectivity&section=reviews");
  const retry = page.getByRole("button", { name: "Retry evaluation" });
  await expect(retry).toBeEnabled();
  timingUnavailable = true;
  const warning = page.getByText("Could not refresh internship timing.", { exact: false });
  await expect(warning).toBeVisible();
  await expect(retry).toBeEnabled();
  await retry.click();
  await expect.poll(() => posted).toBe(1);
  try {
    await expect(page.getByText("Evaluating your saved answers and evidence.", { exact: false })).toBeVisible();
  } finally {
    finishEvaluation();
  }
  await expect(retry).toBeEnabled();
  await expect(page.getByText("Check saved status before retrying.", { exact: false })).toBeVisible();
  timingUnavailable = false;
  await expect(warning).toHaveCount(0);
  await expect(retry).toBeEnabled();
  expect(posted).toBe(1);
});

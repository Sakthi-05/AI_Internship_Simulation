import { expect, test } from "@playwright/test";

const base = "/api/students/me/technical-profile-v2";
const config = base + "/configuration";
const heading = { name: "Domain & technology stack" };
const custom = { name: "Use a custom technology stack" };
const consent = { name: "I confirm this technology stack for my internship." };
const next = { name: "Continue", exact: true };
const domains = [
  { id: "web_development", name: "Web Development", active: true },
  { id: "data_analytics", name: "Data Analytics", active: true },
  { id: "mobile_app_development", name: "Mobile Application Development", active: true },
];
const roles = [
  { id: "frontend_developer", name: "Frontend Developer" },
  { id: "backend_developer", name: "Backend Developer" },
  { id: "data_analyst", name: "Data Analyst" },
];
const technology = (technology_id, technology_label) => ({ technology_id, technology_label });
const fixtures = {
  web_development: [
    { id: "react_frontend", name: "React frontend", role_id: "frontend_developer", technologies: [technology("react", "React")] },
    { id: "javascript_backend", name: "JavaScript backend", role_id: "backend_developer", technologies: [technology("node_js", "Node.js")] },
  ],
  data_analytics: [{ id: "python_analytics", name: "Python analytics", role_id: "data_analyst", technologies: [technology("python", "Python")] }],
};
const skills = [
  { id: "implementation", importance: "CRITICAL", name: "Implement REST endpoints" },
  { id: "schema", importance: "INTERMEDIATE", name: "Design persistence schemas" },
  { id: "testing", importance: "OPTIONAL", name: "Write static test cases" },
];

async function fixture(page) {
  const state = { draft: null, seq: 0, calls: [], result: "accepted", hold: null };
  await page.addInitScript(() => localStorage.setItem("aiwse:auth", JSON.stringify({
    token: "fixture", studentId: "fixture", role: "student", email: "stack-fixture@example.invalid",
  })));
  await page.route(url => url.pathname.startsWith("/api/"), async route => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const method = request.method();
    const body = request.postDataJSON();
    state.calls.push({ method, path, body });
    const complete = json => route.fulfill({ json });
    if (path === "/api/technical-catalogue") return complete({ domains, roles });
    if (path === "/api/students/me") return complete({ full_name: "Stack Fixture", career_goal: "Learn web development." });
    if (path.startsWith(base + "/domains/")) {
      const domain = path.split("/").at(-2);
      return complete({ domain_id: domain, stacks: fixtures[domain] ?? [] });
    }
    if (path === config) return complete({
      goal_approved: true, career_goal_review: { status: "approved", feedback: "Goal approved." },
      next_action: state.draft?.confirmed ? "rate_skills"
        : state.draft?.candidate_id ? "confirm_stack" : state.draft ? "select_stack" : "select_domain",
      draft: state.draft,
    });
    if (path === config + "/domain") {
      expect(body.expected_version).toBe(state.draft?.expected_version);
      state.draft = { domain_id: body.domain_id, expected_version: `v${++state.seq}` };
      return complete(state.draft);
    }
    if (path === config + "/stack") {
      expect(body.expected_version).toBe(state.draft.expected_version);
      if (state.hold) await state.hold;
      if (state.result === "stale") {
        state.draft.expected_version = `v${++state.seq}`;
        return route.fulfill({ status: 409, json: { detail: { code: "STALE_DRAFT" } } });
      }
      if (state.result === "unavailable") return route.fulfill({ status: 503, json: { detail: { code: "PROVIDER_UNAVAILABLE" } } });
      if (state.result !== "accepted") return complete({
        status: state.result === "rejected" ? "rejected" : "requires_revision",
        feedback: { rejected: "This stack does not fit Web Development.", revision: "Replace the unsupported operational tooling.",
          capacity: "Provide a complete stack with between one and twelve assessable skills." }[state.result],
        problematic_technologies: state.result === "revision" ? ["Docker"] : [],
        suggested_corrections: state.result === "revision" ? ["Use static implementation evidence."] : [],
        suggested_stack: state.result === "revision" ? ["MongoDB", "Express.js", "Node.js"] : [],
      });
      const template = fixtures[state.draft.domain_id].find(entry => entry.id === body.template_id);
      state.draft = { ...state.draft, expected_version: `v${++state.seq}`, candidate_id: `candidate-${state.seq}`,
        validation_id: `validation-${state.seq}`, confirmed: false, status: "accepted",
        role_id: template?.role_id ?? "backend_developer", feedback: "The stack is approved for static practical evidence.",
        technologies: template?.technologies ?? [technology("node_js", "Node.js"), technology("express_js", "Express.js")], skills };
      return complete(state.draft);
    }
    if (path === config + "/stack/confirm") {
      expect(body).toEqual(Object.fromEntries(["candidate_id", "validation_id", "expected_version"].map(key => [key, state.draft[key]])));
      state.draft.confirmed = true;
      return complete(state.draft);
    }
    throw Error(`Unexpected API request ${method} ${path}`);
  });
  return state;
}

test("reviews popular and custom selections, handles feedback, and confirms only on request", async ({ page }, testInfo) => {
  const state = await fixture(page);
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.goto("/");
  await expect(page.getByRole("heading", heading)).toBeVisible();
  const domain = page.getByLabel("Select a technical domain");
  const go = page.getByRole("button", next);
  await expect(go).toBeDisabled();
  await domain.selectOption("web_development");
  await page.getByRole("button", { name: "Backend Developer", exact: true }).click();
  await expect(page.getByRole("button", { name: /React frontend/ })).toHaveCount(0);
  expect(state.calls.filter(call => call.path === config + "/domain")).toHaveLength(1);
  await page.getByRole("button", { name: /JavaScript backend/ }).click();
  await expect(page.getByRole("button", { name: /JavaScript backend/ })).toHaveAttribute("aria-pressed", "true");
  await expect(go).toBeDisabled();
  expect(state.calls.filter(call => call.path === config + "/stack/confirm")).toHaveLength(0);
  await domain.selectOption("data_analytics");
  await expect(page.getByText(/Changing domain replaces/)).toBeVisible();
  await page.getByRole("button", { name: "Keep current domain" }).click();
  await expect(domain).toHaveValue("web_development");
  await page.getByRole("checkbox", custom).check();
  const input = page.getByRole("textbox", { name: "Technology stack", exact: true });
  const validate = page.getByRole("button", { name: "Validate stack", exact: true });
  for (const [result, value, feedback] of [
    ["rejected", "Unrelated stack", "This stack does not fit Web Development."],
    ["revision", "MongoDB, Express.js, Node.js, Docker", "Replace the unsupported operational tooling."],
    ["capacity", "An oversized stack", "Provide a complete stack with between one and twelve assessable skills."],
    ["unavailable", "MongoDB, Express.js, Node.js", "Technology stack validation is temporarily unavailable. Please try again."],
  ]) {
    state.result = result;
    await input.fill(value);
    await validate.click();
    await expect(page.getByText(feedback)).toBeVisible();
    await expect(input).toHaveValue(value);
    await expect(go).toBeDisabled();
    if (result !== "capacity") await page.screenshot({ path: testInfo.outputPath(`stack-${result}.png`), fullPage: true });
    if (result === "revision") {
      const count = state.calls.filter(call => call.path === config + "/stack").length;
      await page.getByRole("button", { name: "Use suggested stack" }).click();
      await expect(input).toHaveValue("MongoDB, Express.js, Node.js");
      expect(state.calls.filter(call => call.path === config + "/stack")).toHaveLength(count);
    }
  }
  state.result = "stale";
  await validate.click();
  await expect(page.getByText(/Your saved setup changed/)).toBeVisible();
  await page.getByRole("checkbox", custom).check();
  state.result = "accepted";
  let release;
  state.hold = new Promise(resolve => { release = resolve; });
  await validate.click();
  await expect(page.getByRole("button", { name: "Validating technology stack..." })).toBeDisabled();
  await expect(domain).toBeDisabled();
  release();
  await expect(page.getByRole("heading", { name: "Optional skills" })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("custom-stack-approved-fixture.png"), fullPage: true });
  await page.getByRole("checkbox", consent).check();
  await expect(go).toBeEnabled();
  await input.fill("An edited stack");
  await expect(go).toBeDisabled();
  await expect(page.getByRole("heading", { name: "Review your technology stack" })).toHaveCount(0);
  await page.reload();
  await expect(page.getByRole("heading", { name: "Review your technology stack" })).toBeVisible();
  await domain.selectOption("data_analytics");
  await page.getByRole("button", { name: "Change domain", exact: true }).click();
  await expect(page.getByRole("button", { name: /Python analytics/ })).toBeVisible();
  await expect(go).toBeDisabled();
  await page.getByRole("button", { name: /Python analytics/ }).click();
  await page.getByRole("checkbox", consent).check();
  await go.click();
  await expect(page.getByRole("heading", { name: "Rate your technical skills" })).toBeVisible();
  await page.getByRole("button", { name: "Back to stack" }).click();
  await expect(page.getByRole("checkbox", consent)).toBeChecked();
  expect(state.calls.some(call => call.path.includes("/drafts"))).toBeFalsy();
  expect(errors).toEqual([]);
});

test("loads all fourteen real templates and confirms a live reviewed custom stack", async ({ page }, testInfo) => {
  test.skip(process.env.PROFILE_LIVE !== "1", "Requires disposable PostgreSQL and configured Gemini");
  const requests = [];
  page.on("request", request => requests.push(new URL(request.url()).pathname));
  async function saveRatings() {
    const groups = page.getByRole("radiogroup");
    const count = await groups.count();
    expect(count).toBeGreaterThan(0);
    await expect(page.getByText("Not rated")).toHaveCount(count);
    for (const group of await groups.all()) {
      await group.getByRole("radio", { name: "3 — Intermediate" }).focus();
      await page.keyboard.press("Space");
    }
    const response = page.waitForResponse(value => value.url().endsWith("/configuration/ratings"));
    await page.getByRole("button", { name: "Save & continue" }).click();
    const saved = await response;
    expect(saved.status()).toBe(200);
    expect(Object.values((await saved.json()).ratings)).toEqual(Array(count).fill(3));
    await expect(page.getByRole("heading", { name: "Review your profile" })).toBeVisible();
    return count;
  }
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/register");
  await page.getByLabel("Full name").fill("Stack Browser Student");
  await page.getByLabel("Email address").fill(`stack-browser-${Date.now()}@example.invalid`);
  await page.getByLabel("Password", { exact: true }).fill("Disposable-test-password");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByLabel("Career goal").fill("I want to explore software development and build backend web applications.");
  await page.getByRole("button", { name: "Validate & continue" }).click();
  await expect(page.getByRole("heading", heading)).toBeVisible({ timeout: 85000 });
  const selector = page.getByLabel("Select a technical domain");
  await expect(selector.locator("option")).toHaveCount(4);
  for (const [domain, total] of [["data_analytics", 2], ["mobile_app_development", 3], ["web_development", 9]]) {
    const loaded = page.waitForResponse(response => response.url().endsWith(`/domains/${domain}/popular-stacks`));
    await selector.selectOption(domain);
    const payload = await (await loaded).json();
    expect(payload.stacks).toHaveLength(total);
    expect(payload.stacks.every(stack => stack.domain_id === domain)).toBeTruthy();
    await expect(page.locator(".stack-card")).toHaveCount(total);
    await page.evaluate(() => document.fonts.ready);
    await page.screenshot({ path: testInfo.outputPath(`catalogue-${domain}.png`), fullPage: true });
  }
  for (const width of [1440, 1280, 1024, 768, 390]) {
    await page.setViewportSize({ width, height: width === 390 ? 844 : 1000 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
    if (width === 390) await page.screenshot({ path: testInfo.outputPath("domain-stack-mobile.png"), fullPage: true });
  }
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.getByRole("button", { name: /JavaScript backend/ }).click();
  await expect(page.getByRole("button", { name: /JavaScript backend/ })).toHaveAttribute("aria-pressed", "true");
  await page.screenshot({ path: testInfo.outputPath("popular-stack-selected.png"), fullPage: true });
  await page.getByRole("checkbox", consent).check();
  await page.getByRole("button", next).click();
  await expect(page.getByRole("heading", { name: "Rate your technical skills" })).toBeVisible();
  const count = await saveRatings();
  await page.reload();
  await page.getByRole("button", { name: "Edit student profile" }).click();
  await page.getByLabel("College").fill("Integration College");
  await page.getByRole("button", { name: "Validate & continue" }).click();
  await expect(page.getByText("Integration College", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Edit skill ratings" }).click();
  await expect(page.getByRole("radio", { checked: true })).toHaveCount(count);
  await page.getByRole("button", { name: "Back to stack" }).click();
  await expect(page.getByRole("checkbox", consent)).toBeChecked();
  await page.getByRole("checkbox", custom).check();
  let reviewed;
  for (const description of [
    "Build a backend REST API with Python as the server language, FastAPI as the API framework, and PostgreSQL for server persistence. Submit Python source and SQL schemas.",
    "Build a backend REST API using JavaScript as the server language, Node.js as the server runtime, Express.js as the server API framework, and MongoDB for server persistence. Submit JavaScript source and a JSON schema.",
  ]) {
    await page.getByRole("textbox", { name: "Technology stack", exact: true }).fill(description);
    const response = page.waitForResponse(value => value.url().endsWith("/configuration/stack"), { timeout: 155000 });
    await page.getByRole("button", { name: "Validate stack", exact: true }).click();
    reviewed = await (await response).json();
    if (reviewed.status === "accepted") break;
    await expect(page.getByRole("button", { name: "Validate stack", exact: true })).toBeEnabled();
  }
  expect(reviewed.status, reviewed.feedback ?? JSON.stringify(reviewed)).toBe("accepted");
  await expect(page.getByRole("heading", { name: "Review your technology stack" })).toBeVisible();
  for (const skill of reviewed.skills) await expect(page.getByText(skill.name, { exact: true })).toBeVisible();
  expect(reviewed.skills.some(skill => /docker|git workflow|cloud deployment/i.test(skill.name))).toBeFalsy();
  await page.screenshot({ path: testInfo.outputPath("custom-stack-approved.png"), fullPage: true });
  await page.reload();
  await expect(page.getByRole("heading", { name: "Review your technology stack" })).toBeVisible();
  await expect(selector).toHaveValue("web_development");
  await page.getByRole("checkbox", consent).check();
  await page.getByRole("button", next).click();
  await expect(page.getByRole("heading", { name: "Rate your technical skills" })).toBeVisible();
  await expect(page.getByRole("radiogroup")).toHaveCount(reviewed.skills.length);
  for (const skill of reviewed.skills) await expect(page.getByRole("radiogroup", { name: skill.name, exact: true })).toBeVisible();
  await saveRatings();
  expect(requests.some(path => path.includes("/drafts"))).toBeFalsy();
  expect(requests.some(path => path.endsWith("/configuration/finalize") || path.includes("/baseline"))).toBeFalsy();
  const mutations = [];
  page.on("request", request => {
    if (request.method() !== "GET" && request.method() !== "OPTIONS") mutations.push(new URL(request.url()).pathname);
  });
  const confirmProfile = page.getByRole("button", { name: "Confirm & continue" });
  await expect(confirmProfile).toBeDisabled();
  await page.getByRole("checkbox", { name: /I have reviewed my information/ }).check();
  const finalized = page.waitForResponse(response => response.url().endsWith("/configuration/finalize"));
  const baseline = page.waitForResponse(response => response.url().endsWith("/api/baseline-v2/status"));
  await confirmProfile.click();
  const response = await finalized;
  expect(response.status()).toBe(200);
  const published = await response.json();
  expect(published.revision.status).toBe("finalized");
  expect(published.skills).toHaveLength(reviewed.skills.length);
  const baselineState = await (await baseline).json();
  expect(baselineState.attempt).toBeNull();
  expect(baselineState.eligible_to_prepare).toBe(true);
  await expect(page.getByRole("button", { name: "Start assessment" })).toBeVisible();
  expect(mutations).toEqual([config + "/finalize"]);
  await page.reload();
  await expect(page.getByRole("button", { name: "Start assessment" })).toBeVisible();
  expect(mutations).toEqual([config + "/finalize"]);
});

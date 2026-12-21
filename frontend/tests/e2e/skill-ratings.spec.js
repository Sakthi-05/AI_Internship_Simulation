import { expect, test } from "@playwright/test";

const config = "/api/students/me/technical-profile-v2/configuration";
const title = { name: "Rate your technical skills" };
const scale = ["Beginner", "Basic", "Intermediate", "Proficient", "Advanced"]
  .map((label, index) => ({ label, value: index + 1 }));
const classifications = ["CRITICAL", "INTERMEDIATE", "OPTIONAL"];
const skills = Array.from({ length: 12 }, (_, i) => ({
  id: `skill-${i}`, importance: classifications[Math.floor(i / 4)],
  name: i === 1 ? "Implement reusable components with accessible validation and responsive state management" : `Approved skill ${i + 1}`,
}));

const save = page => page.getByRole("button", { name: "Save & continue" });
const rows = page => page.getByRole("radiogroup");
const pick = (row, value) => row.locator("label").filter({ has: row.page().getByRole("radio", { name: new RegExp(`^${value} —`) }) }).click();

async function fixture(page, approvedSkills = skills) {
  const state = { gets: 0, puts: [], fail: 0, requests: [], staleOnSave: false, hold: null, initialFailure: false, failAfterSave: false,
    draft: { revision_id: "revision", candidate_id: "candidate", validation_id: "validation", expected_version: "v1",
      status: "accepted", confirmed: true, domain_id: "web_development", role_id: "frontend_developer",
      technologies: [{ technology_id: "react", technology_label: "React" }],
      feedback: "Stack approved.", ratings: {}, skills: approvedSkills } };
  const catalogue = {
    domains: [{ id: "web_development", name: "Web Development", active: true }],
    roles: [{ id: "frontend_developer", name: "Frontend Developer" }],
  };
  await page.addInitScript(() => localStorage.setItem("aiwse:auth", JSON.stringify({
    token: "fixture", studentId: "fixture", role: "student", email: "rating-fixture@example.invalid",
  })));
  await page.route(url => url.pathname.startsWith("/api/"), async route => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    state.requests.push(path);
    if (path === "/api/technical-catalogue") return route.fulfill({ json: catalogue });
    if (path === "/api/students/me") return route.fulfill({ json: { full_name: "Rating Fixture", career_goal: "Build web applications." } });
    if (path === "/api/auth/me") return route.fulfill({ json: { email: "rating-fixture@example.invalid" } });
    if (path.endsWith("/popular-stacks")) return route.fulfill({ json: { domain_id: state.draft.domain_id, stacks: [] } });
    if (path === config) {
      state.gets++;
      if (state.initialFailure && state.gets === 1) return route.fulfill({ status: 503, json: { detail: "Setup temporarily unavailable." } });
      if (state.failAfterSave && Object.keys(state.draft.ratings).length) {
        state.failAfterSave = false;
        return route.fulfill({ status: 503, json: { detail: "Setup temporarily unavailable." } });
      }
      return route.fulfill({ json: {
        goal_approved: true, career_goal_review: { status: "approved" }, draft: state.draft, rating_scale: scale,
        next_action: !state.draft.confirmed ? "confirm_stack" : Object.keys(state.draft.ratings).length ? "finalize_profile" : "rate_skills",
      } });
    }
    if (path === config + "/ratings") {
      state.puts.push(request.postDataJSON());
      if (state.hold) await state.hold;
      if (state.staleOnSave) {
        state.staleOnSave = false;
        state.draft.expected_version = "v-conflict";
        return route.fulfill({ status: 409, json: { detail: { code: "STALE_DRAFT" } } });
      }
      if (state.fail) return route.fulfill({ status: state.fail, json: { detail: "Try again." } });
      const payload = state.puts.at(-1);
      const { candidate_id, validation_id, expected_version } = state.draft;
      expect(payload).toEqual({ candidate_id, validation_id, expected_version,
        ratings: approvedSkills.map(skill => ({ skill_id: skill.id, rating: expect.any(Number) })) });
      state.draft.ratings = Object.fromEntries(payload.ratings.map(entry => [entry.skill_id, entry.rating]));
      state.draft.expected_version = "v-saved";
      return route.fulfill({ json: state.draft });
    }
    throw Error(`Unexpected API request: ${path}`);
  });
  return state;
}

test("renders all twelve approved skills, supports keyboard and responsive layouts, and restores persisted ratings", async ({ page }, info) => {
  const state = await fixture(page);
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/");
  await expect(page.getByRole("heading", title)).toBeVisible();
  await expect(page.getByText("Frontend Developer", { exact: true })).toBeVisible();
  await expect(rows(page)).toHaveCount(12);
  await expect(page.getByText("Not rated")).toHaveCount(12);
  await expect(page.getByRole("progressbar", { name: "Rating progress — 0 of 12 skills" })).toBeVisible();
  await expect(save(page)).toBeDisabled();
  await page.screenshot({ path: info.outputPath("skill-ratings-desktop-unrated.png"), fullPage: true });
  const first = rows(page).first();
  await first.getByRole("radio", { name: "1 — Beginner" }).focus();
  await page.keyboard.press("Space");
  await page.keyboard.press("ArrowRight");
  await expect(first.getByRole("radio", { name: "2 — Basic" })).toBeChecked();
  await expect(page.locator(".rating-skill").first().locator(".rating-label")).toHaveText("Basic");
  for (let i = 1; i < 5; i++) await pick(rows(page).nth(i), i + 1);
  await expect(page.getByText("Rating progress — 5 of 12 skills")).toBeVisible();
  for (const width of [1440, 1280, 1024, 768, 390]) {
    await page.setViewportSize({ width, height: 900 });
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
    if (width === 1440 || width === 390) {
      await page.screenshot({ path: info.outputPath(`skill-ratings-${width}-partial.png`), fullPage: true });
    }
  }
  await page.setViewportSize({ width: 1440, height: 1000 });
  for (let i = 5; i < 11; i++) await pick(rows(page).nth(i), 1);
  await expect(save(page)).toBeDisabled();
  await pick(rows(page).last(), 5);
  await expect(page.getByText("All skills have been rated.")).toBeVisible();
  await page.screenshot({ path: info.outputPath("skill-ratings-desktop-complete.png"), fullPage: true });
  let release;
  state.hold = new Promise(resolve => { release = resolve; });
  await save(page).click();
  await expect(page.getByRole("button", { name: "Saving ratings…" })).toBeDisabled();
  await expect.poll(() => state.puts.length).toBe(1);
  release();
  await expect(page.getByRole("heading", { name: "Review your profile" })).toBeVisible();
  await page.reload();
  await page.getByRole("button", { name: "Edit skill ratings" }).click();
  await expect(page.getByRole("radio", { checked: true })).toHaveCount(12);
  await page.getByRole("button", { name: "Back to stack" }).click();
  await page.getByRole("button", { name: "Continue", exact: true }).click();
  await expect(page.getByRole("radio", { checked: true })).toHaveCount(12);
  expect(state.puts).toHaveLength(1);
  expect(state.requests.every(path => [config, config + "/ratings", "/api/technical-catalogue", "/api/students/me", "/api/auth/me"].includes(path)
    || path.endsWith("/popular-stacks"))).toBeTruthy();
});

test("retries only the authoritative refresh after the ratings were saved", async ({ page }) => {
  const state = await fixture(page, [skills[0]]);
  state.failAfterSave = true;
  await page.goto("/");
  await pick(rows(page).first(), 4);
  await save(page).click();
  await expect(page.getByRole("alert")).toContainText("Your selections are still here");
  await expect(page.getByRole("radio", { checked: true })).toHaveCount(1);
  await page.getByRole("button", { name: "Refresh setup" }).click();
  await expect(page.getByRole("heading", { name: "Review your profile" })).toBeVisible();
  expect(state.puts).toHaveLength(1);
});

test("retries loading and saving, refreshes a concurrent version, and drops edits for a replaced stack", async ({ page }) => {
  const state = await fixture(page, [skills[0]]);
  state.initialFailure = true;
  await page.goto("/");
  await expect(page.getByRole("alert")).toContainText("Setup temporarily unavailable");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(page.getByRole("heading", title)).toBeVisible();
  await expect(page.getByRole("heading", { name: "Secondary skills" })).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "Optional skills" })).toHaveCount(0);
  await pick(rows(page).first(), 3);
  state.fail = 503;
  await save(page).click();
  await expect(page.getByRole("alert")).toContainText("Try again");
  await expect(page.getByRole("radio", { checked: true })).toHaveCount(1);
  state.fail = 0;
  state.staleOnSave = true;
  await save(page).click();
  await expect(page.getByRole("alert")).toContainText("Your saved setup changed");
  expect(state.puts).toHaveLength(2);
  await expect(page.getByRole("radio", { checked: true })).toHaveCount(1);
  state.draft = { ...state.draft, candidate_id: "replacement", validation_id: "replacement", expected_version: "v-new", skills: [skills[11]] };
  await save(page).click();
  await expect(rows(page).first()).toHaveAccessibleName(skills[11].name);
  await expect(page.getByRole("radio", { checked: true })).toHaveCount(0);
  await expect(save(page)).toBeDisabled();
  expect(state.puts).toHaveLength(2);
});

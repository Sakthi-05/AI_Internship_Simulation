import { test, expect } from "@playwright/test";


test("student completes onboarding, evaluates revisions and resolves workplace responsibilities", async ({ page }, testInfo) => {
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.goto("/");
  await page.getByRole("link", { name: "Register", exact: true }).first().click();
  await page.getByLabel("Full name").fill("Browser Fixture Student");
  await page.getByLabel("Email address", { exact: true }).fill(`phase1-browser-${Date.now()}@example.invalid`);
  await page.getByLabel("Password", { exact: true }).fill("fixture-password-1234");
  await page.getByRole("button", { name: "Create account", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Student profile", exact: true })).toBeVisible();
  await page.getByLabel("Career goal").fill("I want to build accessible websites as a frontend developer.");
  const reviewed = page.waitForResponse(response => response.url().endsWith("/career-goal/validate"));
  await page.getByRole("button", { name: "Validate & continue" }).click();
  const baseURL = new URL((await reviewed).url()).origin;
  await expect(page.getByRole("heading", { name: "Domain & technology stack" })).toBeVisible();

  // Seed later stages through their real API until their screens are implemented.
  await page.evaluate(async origin => {
    const token = JSON.parse(localStorage.getItem("aiwse:auth")).token;
    const config = origin + "/api/students/me/technical-profile-v2/configuration";
    async function write(method, path, body) {
      const response = await fetch(config + path, {
        method, body: JSON.stringify(body),
        headers: { Authorization: "Bearer " + token, "Content-Type": "application/json" },
      });
      if (!response.ok) throw Error(`Onboarding fixture failed at ${path}: ${response.status}`);
      return response.json();
    }
    const domain = await write("PUT", "/domain", { domain_id: "web_development" });
    const stack = await write("POST", "/stack", { template_id: "react_frontend", expected_version: domain.expected_version });
    const binding = { candidate_id: stack.candidate_id, validation_id: stack.validation_id, expected_version: stack.expected_version };
    const confirmed = await write("POST", "/stack/confirm", binding);
    const rated = await write("PUT", "/ratings", {
      ...binding, expected_version: confirmed.expected_version, ratings: stack.skills.map(skill => ({ skill_id: skill.id, rating: 1 })),
    });
    await write("POST", "/finalize", { ...binding, expected_version: rated.expected_version });
  }, baseURL);
  await page.reload();

  await page.getByRole("checkbox", { name: /I have read the instructions/ }).check();
  await page.getByRole("button", { name: "Start assessment" }).click();
  await expect(page.getByRole("button", { name: "Retry preparation" })).toBeVisible();
  await expect(page.getByRole("radio")).toHaveCount(0);
  await page.getByRole("button", { name: "Retry preparation" }).click();
  await page.getByRole("radio").first().click();
  await expect(page.getByText("1 answered · 23 unanswered", { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("radio").first()).toBeChecked();
  await expect(page.getByText(/remaining$/)).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("active-assessment-desktop.png"), fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: "Submit assessment", exact: true }).click();
  await page.getByRole("button", { name: "Confirm submission" }).click();
  await expect(page.getByRole("heading", { name: "Your assessment results" })).toBeVisible();
  await expect(page.locator(".result-level")).toHaveText("beginner");
  await page.getByText("Review your answers", { exact: true }).click();
  await expect(page.getByText("Correct answer: A. Fixture option A").first()).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("baseline-result-mobile.png"), fullPage: true });
  await page.getByRole("link", { name: "Continue to internships" }).click();
  await page.getByRole("button", { name: "Generate blueprint" }).click();
  await expect(page.getByRole("heading", { name: "Library reservations" })).toBeVisible();
  await page.getByRole("button", { name: "Review start" }).click();
  await page.getByRole("button", { name: "Confirm and start internship" }).click();
  await expect(page.getByRole("navigation", { name: "Internship sprints" }).locator("details")).toHaveCount(4);
  await page.getByRole("button", { name: "Start task" }).click();
  await expect(page.getByText("Task in progress.", { exact: false })).toBeVisible();
  await page.reload();
  await expect(page.getByText("Task in progress.", { exact: false })).toBeVisible();
  await page.getByLabel("Workplace colleague").selectOption("technical_lead");
  await page.getByLabel("Message to colleague").fill("How can I plan local setup validation?");
  await page.getByRole("button", { name: "Send workplace message" }).click();
  await expect(page.getByText(/Compare the inputs with the task requirements/)).toBeVisible();
  const submitArchive = async (base64) => {
    await page.getByLabel("ZIP archive").setInputFiles({
      name: "evidence.zip", mimeType: "application/zip", buffer: Buffer.from(base64, "base64"),
    });
    const evidence = page.locator("section").filter({ has: page.getByRole("heading", { name: "Practical submission" }) }).last();
    await evidence.getByRole("button", { name: "Review submission" }).click();
    await evidence.getByRole("button", { name: "Confirm practical submission" }).click();
  };
  await submitArchive("UEsDBBQAAAAAAAoLfV0KaoAjGwAAABsAAAAJAAAAUkVBRE1FLm1kU2V0dXAgaW5zdHJ1Y3Rpb25zIG1pc3NpbmcuUEsBAhQAFAAAAAAACgt9XQpqgCMbAAAAGwAAAAkAAAAAAAAAAAAAAIABAAAAAFJFQURNRS5tZFBLBQYAAAAAAQABADcAAABCAAAAAAA=");
  await expect(page.getByRole("heading", { name: "Version 1 · changes requested" })).toBeVisible();
  await expect(page.getByText("Correctness 94/100")).toBeVisible();
  const acceptedZip = "UEsDBBQAAAAAAAoLfV3BS9wUJgAAACYAAAAJAAAAUkVBRE1FLm1kU2V0dXAgcmVwcm9kdWNlZCB3aXRoIHRyb3VibGVzaG9vdGluZy5QSwECFAAUAAAAAAAKC31dwUvcFCYAAAAmAAAACQAAAAAAAAAAAAAAgAEAAAAAUkVBRE1FLm1kUEsFBgAAAAABAAEANwAAAE0AAAAAAA==";
  await submitArchive(acceptedZip);
  await expect(page.getByRole("heading", { name: "Version 2 · approved" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Accepted project artifacts" })).toBeVisible();
  await page.getByRole("button", { name: "Check for a workplace event" }).click();
  await expect(page.getByRole("heading", { name: "requirement clarification · delivered" })).toBeVisible();
  await page.getByRole("button", { name: "Acknowledge event" }).click();
  await expect(page.getByRole("heading", { name: "requirement clarification · resolved" })).toBeVisible();
  await page.getByRole("button", { name: "Prepare task" }).click();
  await expect(page.getByText("The accepted revision demonstrates reproducible setup.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Start task" })).toBeVisible();
  await page.getByRole("button", { name: "Start task" }).click();
  await page.getByRole("button", { name: "Return to current task" }).click();
  await submitArchive(acceptedZip);
  await expect(page.getByRole("heading", { name: "Version 1 · approved" })).toBeVisible();
  await page.getByRole("button", { name: "Check for a workplace event" }).click();
  await expect(page.getByRole("heading", { name: "requirement change · delivered" })).toBeVisible();
  await page.getByRole("button", { name: "Acknowledge event" }).click();
  await page.getByLabel("Updated artifact ZIP").setInputFiles({
    name: "updated.zip", mimeType: "application/zip",
    buffer: Buffer.from("UEsDBBQAAAAAAO4OfV2hda3TNQAAADUAAAAJAAAAUkVBRE1FLm1kVXBkYXRlZCB2YWxpZGF0aW9uIG5vdGVzIGZvciB0aGUgZW1wdHkgbG9jYWwgZml4dHVyZS5QSwECFAAUAAAAAADuDn1doXWt0zUAAAA1AAAACQAAAAAAAAAAAAAAgAEAAAAAUkVBRE1FLm1kUEsFBgAAAAABAAEANwAAAFwAAAAAAA==", "base64"),
  });
  await page.getByRole("button", { name: "Submit workplace response" }).click();
  await expect(page.getByRole("heading", { name: "requirement change · resolved" })).toBeVisible();
  await expect(page.getByText("README.md · project readme · version 2")).toBeVisible();
  for (let number = 3; number <= 5; number++) {
    await page.getByRole("button", { name: "Prepare task" }).click();
    await page.getByRole("button", { name: "Start task" }).click();
    await page.getByRole("button", { name: "Return to current task" }).click();
    await submitArchive(acceptedZip);
    await expect(page.getByRole("heading", { name: "Version 1 · approved" })).toBeVisible();
  }
  const defence = page.getByRole("heading", { name: "Sprint 1 technical defence" }).locator("..");
  await defence.getByRole("button", { name: "Prepare defence" }).click();
  await defence.getByRole("button", { name: "Start defence" }).click();
  await expect(defence.getByRole("navigation", { name: "Defence questions" }).getByRole("button")).toHaveCount(5);
  await defence.getByRole("textbox").fill("I verified the empty input case before submitting my work.");
  await expect(defence.getByText("Saved", { exact: true })).toBeVisible();
  await defence.getByRole("button", { name: "Finalize saved answers" }).click();
  await defence.getByRole("button", { name: "Evaluate defence" }).click();
  await expect(defence.getByRole("heading", { name: "Sprint Review Performance · 75/100" })).toBeVisible();
  await expect(page.getByText("Feature Development · active")).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("full-workflow-mobile.png"), fullPage: true });
  expect(errors).toEqual([]);
});

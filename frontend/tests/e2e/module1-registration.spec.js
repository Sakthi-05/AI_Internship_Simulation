import { test, expect } from "@playwright/test";

async function openSection(page, label) {
  const summary = page.locator("summary").filter({ hasText: new RegExp(`^${label}$`) });
  if (!(await summary.evaluate(element => element.parentElement.open))) await summary.click();
  return summary.locator("..");
}

async function rate(section, action) {
  for (const select of await section.getByRole("combobox").all()) await select.selectOption("1");
  await section.getByRole("button", { name: action }).click();
}

test("student completes onboarding, evaluates revisions and resolves workplace responsibilities", async ({ page }, testInfo) => {
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.goto("/");
  await page.getByRole("button", { name: "Create an account" }).click();
  await page.getByLabel("Full name").fill("Browser Fixture Student");
  await page.getByLabel("Email").fill(`phase1-browser-${Date.now()}@example.invalid`);
  await page.getByLabel("Password").fill("fixture-password-1234");
  await page.getByRole("button", { name: "Register", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Student onboarding" })).toBeVisible();
  const personal = await openSection(page, "Personal information");
  await personal.getByLabel("Career goal").fill("Practise technical skills");
  await personal.getByRole("button", { name: "Save personal information" }).click();
  const selection = await openSection(page, "Domain and role");
  await selection.getByLabel("Technical domain").selectOption("web_development");
  await selection.getByLabel("Internship role").selectOption("frontend_developer");
  await selection.getByRole("button", { name: "Save domain and role" }).click();
  await expect(page.getByText("Technology preferences", { exact: true })).toBeVisible();
  await rate(await openSection(page, "Technology preferences"), "Save technology preferences");
  await rate(await openSection(page, "Role-specific skills"), "Save role ratings");
  const stack = await openSection(page, "Technology stack");
  await stack.getByRole("button", { name: "Select React frontend" }).click();
  await stack.getByRole("button", { name: "Validate selected stack" }).click();
  await expect(stack.getByText("ACCEPTED", { exact: true })).toBeVisible();
  const scope = await openSection(page, "Applicable skills and confirmation");
  await expect(scope.getByText("JavaScript proficiency", { exact: true })).toBeVisible();
  await expect(scope.getByText("React proficiency", { exact: true })).toBeVisible();
  await rate(scope, "Save applicable ratings");
  await scope.getByRole("button", { name: "Confirm stack and finalize profile" }).click();

  await page.getByRole("button", { name: "Prepare assessment" }).click();
  await expect(page.getByRole("button", { name: "Retry generation" })).toBeVisible();
  await page.getByRole("button", { name: "Retry generation" }).click();
  await expect(page.getByRole("radio")).toHaveCount(0);
  await page.getByRole("button", { name: "Start 30-minute assessment" }).click();
  await page.getByRole("radio").first().click();
  await expect(page.getByText("1 answered · 23 unanswered", { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("radio").first()).toBeChecked();
  await expect(page.getByText(/remaining$/)).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("active-assessment-desktop.png"), fullPage: true });
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: "Review submission" }).click();
  await page.getByRole("button", { name: "Confirm submission" }).click();
  await expect(page.getByRole("heading", { name: "Theoretical baseline result" })).toBeVisible();
  await expect(page.getByText("BEGINNER", { exact: true })).toBeVisible();
  await page.getByText("Question review", { exact: true }).click();
  await expect(page.getByText("Correct answer: Fixture option A").first()).toBeVisible();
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

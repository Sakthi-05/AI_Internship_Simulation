import { readFile } from "node:fs/promises";
import { chromium, expect } from "@playwright/test";

const [adminPath, studentPath] = process.argv.slice(2);
const operator = JSON.parse(await readFile(adminPath, "utf8"));
const student = JSON.parse(await readFile(studentPath, "utf8"));
const origin = process.env.PHASE8_FRONTEND_ORIGIN;
if (!origin?.startsWith("http://127.0.0.1:")) throw new Error("Use the isolated loopback frontend");
const browser = await chromium.launch({ channel: "msedge", headless: true });
try {
  const page = await browser.newPage();
  await page.addInitScript(auth => localStorage.setItem("aiwse:auth", JSON.stringify(auth)), operator);
  await page.goto(origin + "/admin");
  await expect(page.getByRole("heading", { name: "Versioned internship administration" })).toBeVisible();
  await page.getByRole("textbox", { name: "Find internship student" }).fill(student.studentId);
  await expect(page.getByText("20 approved core tasks · Report available")).toBeVisible();
  await page.getByRole("button", { name: "Reconcile timing" }).click();
  await page.getByRole("textbox", { name: "Reason to reconcile timing" }).fill("Phase 8.2 isolated audit verification");
  await page.getByRole("button", { name: "Confirm action" }).click();
  await expect(page.getByText(/reconcile timing · recomputed · Phase 8.2 isolated audit verification/)).toBeVisible();
  await expect(page.getByText("20 approved core tasks · Report available")).toBeVisible();
  console.log("Administrator search, report availability, timing reconciliation and audit passed.");
} finally {
  await browser.close();
}

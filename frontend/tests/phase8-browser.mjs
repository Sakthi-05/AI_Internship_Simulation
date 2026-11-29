import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { chromium, expect } from "@playwright/test";

const [sessionPath, pdfPath] = process.argv.slice(2);
const seed = JSON.parse(await readFile(sessionPath, "utf8"));
const origin = process.env.PHASE8_FRONTEND_ORIGIN || "http://127.0.0.1:56447";
const browser = await chromium.launch({ channel: "msedge", headless: true });
try {
  const page = await browser.newPage({ acceptDownloads: true });
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.addInitScript(({ workspace, ...session }) => {
    localStorage.setItem("aiwse:auth", JSON.stringify(session));
  }, seed);
  await page.goto(origin + "/internships");
  const history = page.getByRole("heading", { name: "Internship history" }).locator("..");
  await expect(history.getByText(/completed/)).toBeVisible();
  await history.getByRole("link", { name: "Library reservations" }).click();
  await expect(page.getByText("20 approved tasks · 4 canonical reviews · 20 defence questions")).toBeVisible();
  await expect(page.getByText("Code Quality", { exact: false }).first()).toBeVisible();
  await expect(page.getByText(/Success check/)).toBeVisible();
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download PDF" }).click();
  const output = await (await download).path();
  assert.deepEqual(await readFile(output), await readFile(pdfPath));
  await expect(page.getByRole("button", { name: "Pause internship" })).toHaveCount(0);
  await page.goto(origin + "/admin");
  await expect(page).toHaveURL(origin + "/");
  assert.deepEqual(errors, []);
  console.log("Completed history, named competencies, recommendation, PDF bytes, read-only controls and admin denial passed.");
} finally {
  await browser.close();
}

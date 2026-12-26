import { defineConfig } from "@playwright/test";
import { tmpdir } from "node:os";
import { join } from "node:path";

export default defineConfig({
  testDir: "./tests/e2e",
  testMatch: ["notifications.spec.js", "authentication.spec.js", "student-profile.spec.js", "domain-stack.spec.js", "skill-ratings.spec.js", "review-profile.spec.js", "baseline-introduction.spec.js", "baseline-examination.spec.js", "baseline-results.spec.js", "module1-registration.spec.js", "phase2-internships.spec.js"],
  timeout: 360_000,
  expect: { timeout: 30_000 },
  reporter: "list",
  outputDir: process.env.M1_OUTPUT_DIR || join(tmpdir(), "aiwse-phase1-browser-output"),
  use: {
    baseURL: process.env.M1_BASE_URL || "http://localhost:5173",
    browserName: "chromium",
    launchOptions: { channel: "msedge" },
    headless: true,
    screenshot: "off",
    trace: "off",
    video: "off",
  },
});

import test from "node:test";
import assert from "node:assert/strict";
import { reviewVersion } from "../src/api/review.js";

const path = "/api/projects/p/reviews/versions/v";
const completed = { status: "completed", result: "approved" };

test("lost response checks the saved version and finishes manager review once", async () => {
  const calls = [];
  await reviewVersion({
    async post(url, body, options) {
      calls.push(url);
      if (url === path) assert.ok(options.timeout > 230_000);
      if (url === path) throw new Error("connection lost");
    },
    async get(url) {
      calls.push("GET " + url);
      return { data: completed };
    },
  }, "p", "v");
  assert.deepEqual(calls, [path, "GET " + path, path + "/manager-review"]);
});

test("pending review waits for a persisted decision", async () => {
  const calls = [];
  await reviewVersion({
    async post(url) {
      calls.push(url);
      return { data: { status: "in_progress" } };
    },
    async get() { return { data: completed }; },
  }, "p", "v");
  assert.deepEqual(calls, [path, path + "/manager-review"]);
});

test("provider rejection is surfaced without replaying the request", async () => {
  const error = Object.assign(new Error("provider unavailable"), { status: 503 });
  let calls = 0;
  await assert.rejects(reviewVersion({
    async post() { calls++; throw error; },
  }, "p", "v"), error);
  assert.equal(calls, 1);
});

test("missing evidence cannot trigger manager approval", async () => {
  const calls = [];
  await reviewVersion({
    async post(url) {
      calls.push(url);
      return { data: { ...completed, raw: { evaluation_source: "insufficient_evidence" } } };
    },
  }, "p", "v");
  assert.deepEqual(calls, [path]);
});

import assert from "node:assert/strict";
import test from "node:test";
import { overlaps } from "../server/windows.mjs";

test("adjacent loan windows do not conflict", () => {
  assert.equal(overlaps(10, 12, 12, 15), false);
});
test("overlapping and contained loan windows conflict", () => {
  assert.equal(overlaps(10, 13, 12, 15), true);
  assert.equal(overlaps(10, 16, 12, 15), true);
});

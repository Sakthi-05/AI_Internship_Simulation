import test from "node:test";
import assert from "node:assert/strict";
import { confirmationFor, parseTechnologyChoices, ratingValue, remainingSeconds, serverOffset } from "./phaseOne.js";

test("retains unrated, unwilling and willing-to-learn preferences separately", () => {
  assert.equal(ratingValue(""), null);
  assert.equal(ratingValue("0"), 0);
  assert.equal(ratingValue("1"), 1);
});

test("parses compatible cross-layer technology responsibilities without rating or approval flags", () => {
  assert.deepEqual(parseTechnologyChoices("JS:browser_language+server_language, React\nNode.js"), [
    { technology: "JS", purposes: ["browser_language", "server_language"] },
    { technology: "React", purposes: [] },
    { technology: "Node.js", purposes: [] },
  ]);
  assert.throws(() => parseTechnologyChoices("  "), /at least one technology/);
});

test("confirmation is bound to the exact server preview", () => {
  const preview = { candidate_id: "candidate", validation_id: "validation", fingerprint: "key", preview_version: "scope", ready: true };
  assert.deepEqual(confirmationFor(preview), {
    candidate_id: "candidate", validation_id: "validation", fingerprint: "key", preview_version: "scope",
  });
});

test("backend deadline survives refresh and client clock skew", () => {
  const offset = serverOffset("2026-11-28T10:00:00Z", Date.parse("2026-11-28T10:07:00Z"));
  assert.equal(remainingSeconds("2026-11-28T10:30:00Z", offset, Date.parse("2026-11-28T10:17:00Z")), 1200);
  assert.equal(remainingSeconds("2026-11-28T10:30:00Z", offset, Date.parse("2026-11-28T10:37:01Z")), 0);
});

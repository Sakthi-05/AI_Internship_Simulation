import assert from "node:assert/strict";
import test from "node:test";
import { presentBehaviouralNarrative, workplaceEvidenceLabel } from "./behaviouralEvidencePresentation.js";

test("historical behavioural facts display friendly references and preserve quoted evidence", () => {
  const quote = "Student passage: “No incident occurred.”.";
  const saved = "bf:1234567890abcdef12345678 (s2:workplace:3) — observed decision; recorded review: acknowledged. "
    + quote + " Test execution and actual security incident status are unverified.";
  assert.equal(presentBehaviouralNarrative(saved),
    "Sprint 2 · Workplace observation 3 · observed decision; recorded review: acknowledged. "
    + quote + " Test execution is unverified.");
  assert.equal(workplaceEvidenceLabel("workplace:2:4"), "Sprint 2 · Workplace observation 4");
  assert.equal(presentBehaviouralNarrative("Recorded workplace facts: workplace:4 (observed decision; accepted). "
    + "Original passages appear in the evidence appendix. Test execution and actual incidents are unverified."),
  "Recorded workplace facts: Workplace observation 4 (observed decision; accepted). "
    + "Original passages appear in the evidence appendix. Test execution is unverified.");
  assert.equal(presentBehaviouralNarrative("Static inspection cannot establish whether tests ran."),
    "Static inspection cannot establish whether tests ran.");
});

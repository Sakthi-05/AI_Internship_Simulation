import test from "node:test";
import assert from "node:assert/strict";
import { groupOperationOutcomes, outcomeGroup } from "./adminOutcomes.js";

test("groups each recorded outcome once and exposes missing detail as unclassified", () => {
  const operation = { operation: "task_generation", requests: 12 };
  const outcomes = [
    { operation: "task_generation", outcome: "validated", count: 4 },
    { operation: "task_generation", outcome: "provider_success", count: 2 },
    { operation: "task_generation", outcome: "verification_rejected", count: 1 },
    { operation: "task_generation", outcome: "provider_failure", count: 2 },
    { operation: "task_generation", outcome: "historical_unknown", count: 1 },
    { operation: "other", outcome: "validated", count: 8 },
  ];
  const grouped = groupOperationOutcomes(operation, outcomes);
  assert.deepEqual(grouped.counts, { validated: 4, intermediate: 2, rejected: 1, provider: 2, other: 3 });
  assert.equal(Object.values(grouped.counts).reduce((sum, count) => sum + count, 0), operation.requests);
  assert.equal(grouped.entries[4].outcome, "historical_unknown");
  assert.equal(outcomeGroup("invalid_provider_response"), "rejected");
  assert.equal(groupOperationOutcomes({ ...operation, requests: 8 }, outcomes).difference, -2);
});

import test from "node:test";
import assert from "node:assert/strict";
import { containsInternalDiagnostic, evaluationFailureMessage, historicalEvaluationMessage } from "./submissionErrors.js";

test("system errors receive safe recovery messages without suppressing normal feedback", () => {
  assert.equal(containsInternalDiagnostic({ justification: "The evaluation payload contains an invalid accepted artifact reference error.", feedback: [], limitations: "" }), true);
  assert.equal(containsInternalDiagnostic({ justification: "The archive does not address the requested task.", feedback: ["Review the task."], limitations: "Static only." }), false);
  assert.match(evaluationFailureMessage, /submission has been saved.*retry/i);
  assert.match(historicalEvaluationMessage, /administrator review.*submission has been preserved/i);
});

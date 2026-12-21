export const evaluationFailureMessage = "We could not complete the evaluation due to a system processing error. Your submission has been saved. Please retry the evaluation.";
export const historicalEvaluationMessage = "This saved evaluation needs administrator review because a system error was recorded. Your submission has been preserved.";

export const containsInternalDiagnostic = evaluation => Boolean(evaluation && /invalid accepted artifact reference|invalid artifact specification|evaluation payload|schema enumeration/i.test(
  [evaluation.justification, ...(evaluation.feedback || []), evaluation.limitations].join(" ")
));

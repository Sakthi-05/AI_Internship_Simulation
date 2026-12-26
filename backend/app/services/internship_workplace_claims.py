"""Scope factual wording to recorded workplace evidence; no general entailment claims."""

import re


NARRATIVE_RULES = (
    "Use the backend factual_context for each cited source. A written response may demonstrate communication or a decision "
    "while describing future actions; it does not establish completion of those actions. Distinguish a stated intention, "
    "a self-reported action, a demonstrated response or change, and a corroborated outcome. An accepted response is not "
    "proof that every action mentioned was performed. Unknown test execution means execution was not verified; never say "
    "tests failed, were only partly executed, or were not run without an authoritative execution record. Static artifact "
    "acceptance cannot establish runtime test results. Describe reports as reports, plans as plans, and potential risks as "
    "potential risks. Claim reciprocal collaboration only from recorded coordination, and never infer actual incidents or "
    "completed actions from proposed decisions. Recommendations may state future actions, not claim that they occurred."
)

FUTURE = re.compile(r"\b(?:will|would|intend to|plan to|going to)\s+([^.;,!?:]+)", re.I)
WORDS = re.compile(r"[a-z]+", re.I)
STOP_WORDS = frozenset("a an the i we it they to in on and or of for before after by with this that is be as my our current expected".split())
QUALIFIED = re.compile(r"\b(?:reported|said|stated|described|planned|proposed|intended|claimed|suggested|requested|asked|would|will|could|may|should|unverified|unknown)\b", re.I)
COMPLETION = re.compile(r"\b(?:implemented|completed|performed|executed|ran|tested|retained|included|provided|delivered|resolved|fixed|updated|created|added|sent|finished|documented|verified|confirmed|removed|disabled|deployed|coordinated|collaborated|fulfilled|produced|submitted|wrote|shared|met)\b", re.I)
EXECUTION = re.compile(r"\b(?:tests?|test cases?|test suite)\b.{0,45}\b(?:did not run|not run|unrun|not executed|not fully executed|not performed|not completed|partially executed|incomplete execution|execution incomplete|failed|passed|ran|executed|performed|completed|skipped)\b|\b(?:failed|passed|ran|executed|performed|completed|skipped|did not run|didn't run|did not execute)\b.{0,32}\b(?:tests?|test cases?|test suite)\b", re.I)
UNKNOWN_EXECUTION = re.compile(r"\b(?:not (?:independently )?(?:verified|established|confirmed|observed|recorded|known)|unverified|unknown|no (?:verified|recorded|observed) (?:execution|test results?)|no evidence (?:of|that))\b", re.I)
RECIPROCAL = re.compile(r"\b(?:collaborated|coordinated with|worked with|reciprocal (?:coordination|handoff)|agreed (?:a|the) handoff)\b", re.I)
INCIDENT = re.compile(r"\b(?:caused|resulted in|led to|triggered|suffered|experienced)\b.{0,45}\b(?:security incident|breach|data leak|data loss|account compromise)\b", re.I)


def factual_context(record):
    """Derive a compact factual inventory from the backend record (not from proposed marks)."""
    mode = record.get("event_mode") or "unknown"
    outcome = "accepted_static_change" if mode == "technical_change" and record.get("verdict") == "ACCEPTED" else (
        "accepted_response" if record.get("verdict") == "ACCEPTED" else
        "revision_required" if record.get("verdict") == "REVISION_REQUIRED" else "unknown"
    )
    return {
        "recorded_basis": record.get("basis", "unknown"),
        "event_mode": mode,
        "recorded_outcome": outcome,
        "response_verdict": record.get("verdict") or "unknown",
        "corroborated": bool(record.get("corroborated")),
        "stated_intentions": [match.group(1).strip() for match in FUTURE.finditer(record.get("excerpt", ""))],
        # Current workplace records contain static inspection and response verdicts,
        # never a trusted test runner result. Do not infer execution from a verdict.
        "test_execution": "unknown",
        "actual_security_incident": "unknown",
        "reciprocal_coordination": bool(record.get("dimension") == "collaboration" and record.get("basis") == "demonstrated"),
        "outcome_limit": "A recorded response or accepted review does not itself establish counterpart confirmation, implementation, test execution or other unrecorded outcomes.",
        "timing": record.get("timing") or {},
    }


def _topics(text):
    return {word.lower().removesuffix("s") for word in WORDS.findall(text) if word.lower() not in STOP_WORDS and len(word) > 2}


def execution_claim_issue(text, verified_statuses):
    """Check explicit execution assertions against authoritative status, if available."""
    if not EXECUTION.search(text) or UNKNOWN_EXECUTION.search(text) or QUALIFIED.search(text):
        return None
    if re.search(r"\b(?:not fully executed|partially executed|incomplete execution|execution incomplete)\b", text, re.I):
        claim = "partial"
    elif re.search(r"\b(?:did not run|didn't run|not run|unrun|not executed|not performed|not completed|skipped|did not execute)\b", text, re.I):
        claim = "not_run"
    elif re.search(r"\bfailed\b", text, re.I):
        claim = "failed"
    elif re.search(r"\bpassed\b", text, re.I):
        claim = "passed"
    else:
        claim = "executed"
    if claim in verified_statuses or claim == "executed" and {"passed", "failed", "partial"} & set(verified_statuses):
        return None
    return "unverified_test_execution_claim" if set(verified_statuses) <= {"unknown"} else "contradictory_test_execution_claim"


def narrative_issues(texts, records):
    """Reject narrow, recognizable unsupported factual assertions; prose remains semantic AI work."""
    if not records:
        return []
    facts = [factual_context(record) for record in records]
    intended = [_topics(phrase) for item in facts for phrase in item["stated_intentions"]]
    demonstrated = [_topics(record.get("excerpt", "")) for record in records
                    if record.get("basis") == "demonstrated" and record.get("corroborated")
                    and not FUTURE.search(record.get("excerpt", ""))]
    issues = set()
    for text in texts:
        # Evaluate separate clauses so a later qualified recommendation cannot
        # excuse an earlier unqualified claim of completed work.
        for clause in re.split(r"[.;,]|\band\b", text, flags=re.I):
            if issue := execution_claim_issue(clause, {item["test_execution"] for item in facts}):
                issues.add(issue)
            if QUALIFIED.search(clause):
                continue
            if INCIDENT.search(clause) and not re.search(r"\b(?:risk|potential|possibility)\s+of\b", clause, re.I):
                issues.add("unverified_actual_incident_claim")
            if RECIPROCAL.search(clause) and not any(item["reciprocal_coordination"] for item in facts):
                issues.add("unsupported_reciprocal_collaboration_claim")
            if COMPLETION.search(clause):
                topics = _topics(COMPLETION.sub("", clause))
                if any(topics & topic for topic in intended) and not any(topics & topic for topic in demonstrated):
                    issues.add("intention_presented_as_completed_action")
                if (all(item["recorded_basis"] in {"intent", "reported", "acknowledgement", "unknown"} for item in facts)
                        and not re.search(r"\b(?:response|message|explanation|statement|plan|rationale|clarification)\b", clause, re.I)):
                    issues.add("reported_or_intended_action_presented_as_demonstrated")
    return sorted(issues)

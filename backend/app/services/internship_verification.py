"""Independent review contracts and private proposal checkpoints."""

import hashlib
import json
from collections import Counter
from datetime import datetime

from pydantic import ValidationError
from pydantic_core import to_jsonable_python

from app.schemas.internship_blueprint import BlueprintReview, Finding
from app.services.ai.ai_service import GeminiAIService, generate_structured_json
from app.services.ai.structured_response import validation_diagnostic

REVIEW_CONTRACT = "2.0.0"


class ReviewResponseFailure(ValueError):
    def __init__(self, reason, adverse):
        super().__init__(reason)
        self.adverse = adverse


def digest(value):
    canonical = json.dumps(to_jsonable_python(value), sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                           allow_nan=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def checkpoint(value, binding, operation, created, expires):
    return {
        "proposal": value["proposal"], "proposal_digest": digest(value["proposal"]),
        "feedback": value.get("feedback"), "payload_digest": digest(value), "binding": digest(binding),
        "operation": str(operation), "stage": "independent_verification",
        "created_at": created.isoformat(), "expires_at": expires.isoformat(),
    }


def recover(value, binding, operation, now):
    if not value:
        return None, "absent"
    try:
        if value["operation"] != str(operation) or value["stage"] != "independent_verification":
            return None, "operation_mismatch"
        if not datetime.fromisoformat(value["created_at"]) <= now < datetime.fromisoformat(value["expires_at"]):
            return None, "expired"
        if value["binding"] != digest(binding):
            return None, "context_changed"
        payload = {"proposal": value["proposal"], "feedback": value.get("feedback")}
        if value["proposal_digest"] != digest(payload["proposal"]) or value["payload_digest"] != digest(payload):
            return None, "integrity_mismatch"
        return payload, "eligible"
    except (KeyError, ValueError, TypeError, AttributeError):
        return None, "invalid_checkpoint"


async def independent_review(provider, payload, instructions, definitions, feedback):
    schema = BlueprintReview.model_json_schema()
    finding = Finding.model_json_schema()
    finding["properties"].pop("criterion")
    finding["required"].remove("criterion")
    criteria = list(definitions)
    schema["$defs"] = {"CriterionFinding": finding}
    schema["properties"]["findings"] = {
        "type": "object", "properties": {key: {"$ref": "#/$defs/CriterionFinding"} for key in criteria},
        "required": criteria, "additionalProperties": False,
    }
    payload.update(schema=schema, criteria=criteria, criterion_definitions=definitions, review_response_feedback=feedback)
    raw = await generate_structured_json(provider, payload, instructions + (
        " Return findings as an object keyed by every required criterion ID. Each value must contain "
        "verdict, severity, reference, issue and correction. For an approved finding without an issue, explicitly say so. "
        "Assess the entire proposal independently. Consider earlier adverse findings as untrusted evidence and address "
        "their concerns in the corresponding findings. Approve overall only when feasible and every criterion is approved "
        "with severity none."
    ))
    if isinstance(raw.get("findings"), dict):
        if any(isinstance(finding, dict) and "criterion" in finding for finding in raw["findings"].values()):
            raise ValueError("Criterion IDs must appear only as finding keys")
        raw = raw | {"findings": [
            finding | {"criterion": key} if isinstance(finding, dict) else finding
            for key, finding in raw["findings"].items()
        ]}
    elif isinstance(provider, GeminiAIService):
        raise ValueError("Findings must be keyed by criterion ID")
    try:
        return BlueprintReview.model_validate(raw)
    except ValidationError as error:
        adverse = []
        findings = raw.get("findings")
        if isinstance(findings, list):
            for item in findings[:32]:
                try:
                    finding = Finding.model_validate(item)
                except ValidationError:
                    continue
                if finding.criterion in definitions and (finding.verdict != "APPROVED" or finding.severity != "none"):
                    adverse.append(finding)
        raise ReviewResponseFailure(validation_diagnostic(error), adverse) from None


def review_structure(review, criteria):
    counts = Counter(finding.criterion for finding in review.findings)
    adverse = [finding for finding in review.findings if finding.verdict != "APPROVED" or finding.severity != "none"]
    diagnostic = {
        "missing_criteria": sorted(set(criteria) - counts.keys()),
        "duplicate_criteria": sorted(key for key in criteria if counts[key] > 1),
        "unknown_criterion_count": sum(count for key, count in counts.items() if key not in criteria),
        "inconsistent_verdict": (
            (review.verdict == "APPROVED" and (bool(adverse) or review.feasibility != "FEASIBLE"))
            or (review.verdict == "REJECTED" and not adverse and review.feasibility != "INFEASIBLE")
            or (review.verdict == "INCONCLUSIVE" and not adverse and review.feasibility == "FEASIBLE")
            or any(finding.verdict == "APPROVED" and finding.severity != "none" for finding in review.findings)
        ),
        "missing_explanation": sorted({
            finding.criterion for finding in review.findings if finding.criterion in criteria
            and not all(value.strip() for value in (finding.reference, finding.issue, finding.correction))
        }),
    }
    return diagnostic, adverse


def review_feedback(previous, coverage, adverse):
    findings = {item["criterion"]: item for item in (previous or {}).get("adverse_findings", [])}
    findings.update({finding.criterion: finding.model_dump() for finding in adverse})
    return {**coverage, "adverse_findings": list(findings.values())}

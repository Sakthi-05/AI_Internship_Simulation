"""Conservative compatibility checks over canonical evidence, separate from entailment."""

import re
from pathlib import PurePosixPath


CODE = frozenset({".html", ".js", ".jsx", ".ts", ".tsx", ".vue", ".svelte", ".py", ".java", ".kt",
                  ".swift", ".cs", ".go", ".rb", ".rs", ".php", ".sql", ".css", ".r", ".dart"})
UI_CUE = re.compile(r"<[a-z][^>]*>|\b(?:innerText|textContent|createElement)\b", re.I)
EMPTY_MESSAGE = re.compile(r"\b(?:no\s+(?!\d)\w+|nothing|empty|unavailable|not found)\b", re.I)
CALCULATION = re.compile(r"\d\s*[+*/÷=−–-]\s*\d|\b(?:median|mean|sum|count|result)\s*(?:is|=|:)\s*-?\d", re.I)
INTENTION = re.compile(r"\b(?:will|intend to|plan to|would)\b", re.I)


def artifact_kind(path):
    return "implementation" if PurePosixPath(path).suffix.lower() in CODE else "documentation"


def criterion_evidence_requirement(criterion):
    text = f"{criterion.description} {criterion.expected_evidence}".lower()
    if re.search(r"\b(?:visible|render(?:s|ed)?|display(?:s|ed)?)\b.{0,65}\b(?:empty[- ]state|empty list)", text):
        return "visible_empty_state"
    if re.search(r"\b(?:worked (?:example|calculation)|completed calculation)\b", text):
        return "worked_calculation"
    if re.search(r"\b(?:test results?|observed verification results?|measured results?)\b", text):
        return "verification_result"
    if re.search(r"\b(?:source code|implementation code)\b", text) and re.search(r"\b(?:validation|reject|enforce)\b", text):
        return "implementation"
    return None


def compatible_criterion_evidence(requirement, references, deliverable_format):
    if requirement == "visible_empty_state" and deliverable_format == "zip":
        code = [ref.excerpt for ref in references if artifact_kind(ref.path) == "implementation"]
        return any(UI_CUE.search(excerpt) and EMPTY_MESSAGE.search(excerpt) for excerpt in code)
    if requirement == "worked_calculation":
        return any(CALCULATION.search(ref.excerpt) and not INTENTION.search(ref.excerpt) for ref in references)
    if requirement == "verification_result":
        return any(not INTENTION.search(ref.excerpt) and re.search(
            r"\b(?:passed|failed|observed|actual result|actual output|returned)\b", ref.excerpt, re.I)
            for ref in references)
    if requirement == "implementation" and deliverable_format == "zip":
        return any(artifact_kind(ref.path) == "implementation" for ref in references)
    return True


def canonical_claim_kinds(ref, source):
    if ref.startswith("defence:"):
        return {"understanding", "explanation"}
    if source["scope"] == "workplace":
        behaviour = source.get("behaviour")
        if behaviour:
            if behaviour.get("basis") == "acknowledgement":
                return {"acknowledgement"}
            if behaviour.get("basis") == "intent":
                return {"intent"}
            return {"workplace_response"}
        summary = str(source["summary"])
        if source.get("source_type") == "acknowledgement" or re.match(r"explicitly acknowledged\b", summary, re.I):
            return {"acknowledgement"}
        return {"workplace_response", "intent"}
    if source["scope"] == "learning":
        return {"documented_progress"}
    if source["scope"] == "technical":
        return {"implementation", "documentation"} if source.get("implementation_evidence") else {"documentation"}
    return {"satisfaction"}

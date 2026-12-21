"""The evidence boundary shared by onboarding and internship AI services."""

import re

from app.services.internship_submission_evidence import _EXTENSIONS

STACK_FIRST = "stack-first-1"
PERSONALIZED_ASSESSMENT = "baseline-v2.2"
PERSONALIZED_SCORING = "2.0.0"
WEIGHTED_ASSESSMENT = "baseline-v2.3"
WEIGHTED_SCORING = "3.0.0"
CAPABILITIES = (
    "Accept static implementation evidence in a ZIP archive of supported UTF-8 files or a single text document: source code, "
    "tests as source, schemas, queries, migrations, reports and designs. Review their contents and use "
    "Technical Defence to assess understanding. The platform does not execute submitted code, applications, "
    "APIs, tests, containers or pipelines, and cannot verify deployment, cloud or cluster operations, "
    "external repositories, Git history, collaboration, or system administration. Configuration files "
    "can be reviewed as static artifacts and never attest to operational success. "
    "Supported ZIP suffixes and special filenames: " + ", ".join(sorted(_EXTENSIONS)) + "."
)

_OPERATIONAL = re.compile(
    r"\b(?:github|gitlab|kubernetes|kubectl|terraform|ansible|jenkins|aws|azure|gcp|"
    r"git|docker|ci\s*/\s*cd|cloud deployment|system administration|live (?:api|deployment|execution))\b",
    re.IGNORECASE,
)
_STATIC_REQUIRED_EXECUTION = re.compile(
    r"\b(?:run|execute|record|prove|verify|demonstrate|validate|show)\s+(?:(?:the|a|your|actual|successful|live)\s+)*"
    r"(?:(?:(?:automated|unit|integration|end-to-end|acceptance)(?:\s+(?:and|or))?\s+)*tests|"
    r"test suite|containers?|docker|kubectl|application live|api live|"
    r"runtime (?:results?|behavior)|(?:test|pipeline) (?:execution|results)|"
    r"git (?:commits?|history)|deployment (?:success|status)|ci\s*/\s*cd|pipelines?)\b"
    r"|\b(?:deploy|publish|push|upload|provision|operate)\b[^.!?\n]{0,48}"
    r"\b(?:production|cloud|github|gitlab|kubernetes|cluster|external repository)\b", re.IGNORECASE,
)


def operational_competency(label: str) -> bool:
    return bool(_OPERATIONAL.search(label))


def requires_runtime(text: str) -> bool:
    return any(
        not re.search(r"\b(?:no need to|do not|does not|must not|without|never)\s+$",
                      text[max(0, match.start() - 20):match.start()], flags=re.IGNORECASE)
        for match in _STATIC_REQUIRED_EXECUTION.finditer(text)
    )


def supports_static_file(extension: str) -> bool:
    return extension.lower().removeprefix(".") in _EXTENSIONS

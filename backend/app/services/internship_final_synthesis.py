"""Validate and repair final synthesis one section at a time."""

import logging

from pydantic import RootModel, TypeAdapter, ValidationError

from app.services.ai.structured_response import validation_diagnostic
from app.services.internship_final_ai import (
    MAX_REFERENCES, PAIRED_SECTIONS, PROMPT, Synthesis, resolve_evidence_selections, synthesis_contract, validate_sections,
)
from app.services.internship_telemetry import provider_phase, validation_failed, validation_passed
from app.services.internship_workplace_ai import WorkplaceFailure, request_json


logger = logging.getLogger(__name__)


class Candidate(RootModel[dict[str, object]]):
    pass


def check_section(section, value, snapshot, context, eligible):
    if section == "workplace_competencies" and "workplace_fact_selections" in context:
        catalog = context["workplace_fact_selections"]
        ids = value.get("fact_ids") if isinstance(value, dict) and set(value) == {"fact_ids"} else None
        if (not isinstance(ids, list) or not 1 <= len(ids) <= MAX_REFERENCES
                or any(not isinstance(key, str) or key not in catalog for key in ids) or len(set(ids)) != len(ids)):
            raise ValueError("invalid_final_workplace_fact_selection")
        common = set.intersection(*(set(catalog[key]["allowed_basis"]) for key in ids))
        if not common:
            raise ValueError("incompatible_final_workplace_fact_bases")
        value = {"text": "Selected recorded workplace facts.", "basis": sorted(common)[0],
                 "evidence_refs": [catalog[key]["source_ref"] for key in ids]}
    if section in PAIRED_SECTIONS:
        value = resolve_evidence_selections(
            {section: value}, context["evidence_selections"], (section,),
        )[section]
    rows = value if isinstance(value, list) else [value]
    for item in rows:
        if isinstance(item, dict) and isinstance(item.get("evidence_refs"), list):
            refs = item["evidence_refs"]
            if len(refs) <= MAX_REFERENCES and all(isinstance(ref, str) for ref in refs):
                item["evidence_refs"] = list(dict.fromkeys(refs))
    adapter = TypeAdapter(Synthesis.model_fields[section].rebuild_annotation())
    canonical = adapter.dump_python(adapter.validate_python(value), mode="json")
    return validate_sections({section: canonical}, snapshot, eligible, require_basis=True)[section]


def requested_schema(schema, sections):
    properties = {key: schema["properties"][key] for key in sections}
    definitions = {}

    def visit(node):
        if isinstance(node, dict):
            if "$ref" in node:
                name = node["$ref"].removeprefix("#/$defs/")
                if name not in definitions:
                    definitions[name] = schema["$defs"][name]
                    visit(definitions[name])
            for value in node.values():
                visit(value)
        elif isinstance(node, list):
            for value in node:
                visit(value)

    visit(properties)
    return schema | {"properties": properties, "required": sections, "$defs": definitions}


async def synthesize(snapshot, workspace_id):
    schema, context, eligible = synthesis_contract(snapshot, paired_selections=True)
    retained, issues = {}, {}
    model = None
    for cycle in (1, 2):
        pending = [section for section in Synthesis.model_fields if section not in retained]
        active_refs = {ref for section in pending for ref in eligible[section]}
        wire = requested_schema(schema, pending)
        prompt_context = context | {
            "requested_sections": pending,
            "contract_diagnostic": next(iter(issues.values()), None),
            "repair": issues,
            "section_eligible_references": {key: eligible[key] for key in pending},
            "section_evidence_by_basis": {key: context["section_evidence_by_basis"][key] for key in pending},
            "evidence_selections": {key: value for key, value in context["evidence_selections"].items() if key in pending},
        }
        for key in ("evidence_index", "source_summaries", "defence_samples", "defence_findings",
                    "task_context", "learning_states"):
            prompt_context[key] = {ref: value for ref, value in context[key].items() if ref in active_refs}
        prompt_context["references"] = {
            scope: [ref for ref in refs if ref in active_refs] for scope, refs in context["references"].items()
        }
        if "concerns" not in pending:
            prompt_context.pop("concern_evidence_by_state")
        if "workplace_competencies" not in pending:
            prompt_context.pop("workplace_fact_selections", None)
        with provider_phase("final_synthesis", cycle, cycle > 1):
            try:
                result, model = await request_json(
                    Candidate, prompt_context,
                    PROMPT + " Return only the requested_sections. Omit all other sections. "
                    + ("For workplace_competencies return only fact_ids from workplace_fact_selections with a shared allowed_basis. The backend renders all factual wording."
                       if "workplace_fact_selections" in prompt_context else ""),
                    response_schema=wire,
                )
            except WorkplaceFailure as exc:
                logger.info("Final synthesis workspace=%s cycle=%s stage=%s issue=%s",
                            workspace_id, cycle, exc.stage or "provider", exc.diagnostic or exc.code)
                if exc.code.startswith("provider_") or cycle == 2:
                    return None, exc.model or model, exc.code
                issues = {key: exc.diagnostic or exc.code for key in pending}
                continue
            issues = {}
            for key in pending:
                if key not in result.root:
                    issues[key] = "missing_section"
                    continue
                try:
                    retained[key] = check_section(key, result.root[key], snapshot, context, eligible)
                except (ValidationError, ValueError) as exc:
                    issues[key] = validation_diagnostic(exc)
            if not issues:
                validation_passed()
                return Synthesis.model_validate(retained).model_dump(mode="json"), model, None
            validation_failed("invalid_synthesis_sections", detail={"sections": issues})
            logger.info("Final synthesis workspace=%s cycle=%s stage=section_validation issues=%s",
                        workspace_id, cycle, issues)
    if len(issues) == 1:
        reason = next(iter(issues.values()))
        if reason.isidentifier() and len(reason) <= 80:
            return None, model, reason
    return None, model, "invalid_synthesis_sections"

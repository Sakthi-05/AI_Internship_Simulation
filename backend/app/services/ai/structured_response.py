"""Context-specific schemas and sanitized diagnostics for structured AI responses."""

from pydantic import BaseModel, ValidationError

from app.services.ai.ai_service import MalformedAIJSONError


def revision_response_schema(model: type[BaseModel], revision: bool) -> dict:
    schema = model.model_json_schema()
    schema["properties"]["meaningful_revision"] = {
        "type": "boolean" if revision else "null",
        "description": "Required. Use null for the first submission, or a boolean for a revision.",
    }
    return schema


def bind_evidence_paths(schema: dict, fields: dict[str, tuple[str, ...]], evidence: dict) -> None:
    """Constrain path literals on the wire using the authoritative submitted file names."""
    paths = sorted(evidence)
    if not paths:
        return
    for definition, properties in fields.items():
        for key in properties:
            schema["$defs"][definition]["properties"][key] = {"type": "string", "enum": paths}


def validation_diagnostic(error: ValueError | MalformedAIJSONError) -> str:
    if isinstance(error, ValidationError):
        return ", ".join(
            f"{'.'.join(map(str, issue['loc']))}: {issue['type']}"
            if issue["type"] != "extra_forbidden" else "unexpected field"
            for issue in error.errors(include_input=False)[:6]
        )
    if isinstance(error, MalformedAIJSONError):
        if str(error) == "Structured response contains duplicate keys":
            return "duplicate_json_keys"
        return "output_limit" if str(error) == "Structured response reached its output limit" else "invalid_json_object"
    return str(error)

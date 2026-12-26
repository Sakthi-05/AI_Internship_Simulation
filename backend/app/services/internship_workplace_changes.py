"""Canonical, immutable change specification stored alongside its event."""

from app.services.internship_workplace_ai import WorkplaceFailure
from app.services.internship_verification import digest


SOURCE_CATEGORIES = {"source_code", "ui_component", "configuration", "database_schema", "data_preparation_script"}


class ChangeProposalFailure(WorkplaceFailure):
    """Persist only backend names and allowed identifiers, never rejected provider content."""

    def __init__(self, code, reason, field, constraint, permitted=None):
        super().__init__(code)
        self.details = {"reason": reason, "field": field, "constraint": constraint}
        if permitted is not None:
            self.details["permitted"] = permitted


def change_target_options(context):
    already_changed = set(context.get("prior_change_targets", ()))
    changed_tasks = set(context.get("prior_changed_tasks", ()))
    options = {}
    for key, target in context["change_targets"].items():
        if key in already_changed or target["task_id"] in changed_tasks:
            continue
        artifact = context["artifacts"][key]
        # Text submissions expose only the canonical document path. ZIP revisions
        # must address the accepted path and can preserve other archive entries.
        formats = ["document"] if target.get("path") == "document" else ["zip"]
        if formats == ["document"] and artifact["category"] in SOURCE_CATEGORIES:
            continue
        original = target["specification"]
        options[key] = {
            "version": artifact.get("version"),
            "evidence_ref": f"artifact:{key}",
            "formats": formats,
            "operations": ["add"] if target.get("consumers") else ["add", "modify", "remove"],
            "requirement_ids": [item["id"] for item in original["requirements"]],
            "criterion_ids": [item["id"] for item in original["criteria"]],
        }
    return options


CHANGE_INSTRUCTIONS = (
    " Select target_version_id verbatim from change_options keys. Each option pins the accepted artifact "
    "version and its matching evidence_ref. Cite that reference verbatim when citing artifact evidence. "
    "Use only that option's formats and operations. Add needs a fresh local requirement_id and a concrete "
    "description. Modify needs an existing requirement_id and a changed description. Remove needs an existing "
    "requirement_id and null description. Cover every delta with a criterion linked to its requirement_id. "
    "Do not supply criterion IDs; existing criterion_ids identify the accepted specification. "
    "Change only the selected artifact, retain unaffected requirements, and preserve the fixed objective and stack. "
    "If no change option is eligible, choose a permitted non-change event or return null."
)


def configure_event_schema(schema, context):
    definitions = schema["$defs"]
    definitions["EventProposal"]["properties"]["references"]["items"] = {
        "type": "string", "enum": context["eligible_references"],
    }
    criterion = definitions["ChangeCriterion"]
    criterion["properties"].pop("id")
    criterion["required"].remove("id")
    return schema


def resolve_event_selection(raw, context):
    """Bind backend-owned metadata from the selected version, without substituting a selection."""
    if not isinstance(raw, dict) or not isinstance(raw.get("change"), dict):
        return raw
    change = raw["change"]
    target = context.get("change_options", {}).get(str(change.get("target_version_id")))
    refs = raw.get("references")
    if target and isinstance(refs, list) and not any(isinstance(ref, str) and ref.startswith("artifact:") for ref in refs):
        if len(refs) < 6:
            raw = raw | {"references": [*refs, target["evidence_ref"]]}
    criteria = change.get("criteria")
    if isinstance(criteria, list):
        change = change | {"criteria": [
            ({"id": f"proposal_criterion_{index}"} | item) if isinstance(item, dict) else item
            for index, item in enumerate(criteria, 1)
        ]}
    return raw | {"change": change}


def unsupported_changed_paths(accepted_manifest, submitted_manifest, target_path):
    baseline = {item["path"]: item["sha256"] for item in accepted_manifest}
    return sorted(item["path"] for item in submitted_manifest
                  if item["path"] != target_path and baseline.get(item["path"]) != item["sha256"])


def build_change_specification(change, target):
    if not target or not change.requirements_delta or not change.revised_description or not change.revised_deliverable:
        raise WorkplaceFailure("change_specification_incomplete")
    original = target["specification"]
    requirements = {row["id"]: dict(row) for row in original["requirements"]}
    replaced = set()
    added = set()
    delta = []
    for index, item in enumerate(change.requirements_delta, 1):
        key = item.requirement_id
        if key in replaced or key in added:
            raise ChangeProposalFailure("duplicate_change_requirement", "repeated_delta_requirement",
                                        f"change.requirements_delta.{index - 1}.requirement_id",
                                        "Change each requirement at most once.")
        if item.operation == "add":
            if key in requirements or not item.description:
                raise ChangeProposalFailure("invalid_change_requirement", "invalid_add_requirement",
                                            f"change.requirements_delta.{index - 1}",
                                            "Use a fresh requirement ID and a concrete description for add.")
            canonical = f"change_req_{index}"
            if canonical in requirements or any(
                row["description"].strip().casefold() == item.description.strip().casefold()
                for row in requirements.values()
            ):
                raise WorkplaceFailure("duplicate_change_requirement")
            requirements[canonical] = {"id": canonical, "description": item.description}
            added.add(key)
            delta.append({"operation": "add", "id": canonical, "description": item.description, "proposal_id": key})
        else:
            if target.get("consumers"):
                raise ChangeProposalFailure("change_existing_consumer_conflict", "consumer_conflict",
                                            f"change.requirements_delta.{index - 1}.operation",
                                            "Preserve requirements pinned by existing consumer tasks.", ["add"])
            if key not in requirements:
                raise ChangeProposalFailure("invalid_change_requirement", "unknown_original_requirement",
                                            f"change.requirements_delta.{index - 1}.requirement_id",
                                            "Select an existing requirement on the target task.", sorted(requirements))
            previous = requirements[key]["description"]
            if item.operation == "modify":
                if not item.description or item.description.strip().casefold() == previous.strip().casefold():
                    raise WorkplaceFailure("change_has_no_delta")
                requirements[key]["description"] = item.description
            elif item.description is not None:
                raise WorkplaceFailure("invalid_change_requirement")
            else:
                del requirements[key]
            replaced.add(key)
            delta.append({"operation": item.operation, "id": key, "previous": previous, "description": item.description})
    changed = {row["proposal_id"]: row["id"] for row in delta if row["operation"] == "add"}
    changed.update({row["id"]: row["id"] for row in delta if row["operation"] in {"modify", "remove"}})
    if not changed or not requirements:
        raise WorkplaceFailure("change_requires_implementation")
    criteria = []
    covered = set()
    for index, item in enumerate(change.criteria, 1):
        if item.requirement_id not in changed:
            raise ChangeProposalFailure("change_criterion_requirement_invalid", "invalid_criterion_requirement",
                                        f"change.criteria.{index - 1}.requirement_id",
                                        "Link the criterion to one of the proposed requirement changes.")
        requirement = changed[item.requirement_id]
        covered.add(requirement)
        criterion_id = f"change_criterion_{index}"
        if any(row["id"] == criterion_id for row in original["criteria"]):
            raise WorkplaceFailure("duplicate_change_criterion")
        criteria.append({"id": criterion_id, "description": item.description,
                         "requirement_id": requirement, "classification": "mandatory",
                         "expected_evidence": item.description, "skill_id": None})
    if covered != set(changed.values()):
        raise ChangeProposalFailure("change_requirement_coverage_incomplete", "missing_delta_coverage",
                                    "change.criteria", "Include at least one criterion for each proposed delta.")
    retained = [row for row in original["criteria"] if row["requirement_id"] not in replaced]
    regression = [row for row in retained if row["classification"] == "mandatory"]
    canonical = {"version": 1, "contract_version": 2, "target_task_id": target["task_id"], "target_sprint": target["sprint"],
            "accepted_submission_id": target["submission_id"], "target_version_id": str(change.target_version_id),
            "target_path": target.get("path"),
            "original": original, "delta": delta,
            "effective": original | {"objective": change.revised_description, "deliverable": change.revised_deliverable,
                                     "requirements": list(requirements.values()),
                                     "criteria": retained + [row for row in criteria if row["requirement_id"] in requirements]},
            "evaluation_criteria": regression + criteria, "dependencies": target["dependencies"]}
    return canonical | {"digest": digest(canonical)}

# Step 2.3 · Role frameworks

## Objective

Define one immutable role framework for each canonical Phase 1 role.

## Existing source inspected

`technical_domain_catalog.py`, `technical_skill_catalogue.py`, `technology_catalogue.py`, the stack assembler and the five brief sections on fixed objectives.

## Implementation and design decisions

Framework definitions are frozen dataclasses with immutable fields. All eight common technical competencies have opportunities for each role. The endpoint serves one chosen role to an authenticated student.

## Files

`internship_framework.py`, `internship_framework_data.py` and `test_internship_framework.py`.

## Tests and observed results

Framework integrity checks verified all canonical role IDs and the role-specific skills, competencies and fixed sequence.

## Limitations and deferred behavior

Framework version 1.0.0. Changes to an existing version should preserve the original definition for historical rendering.

## Acceptance checklist

- [x] Define one immutable role framework for each canonical Phase 1 role.
- [x] Record the implementation boundary and observed evidence.
- See the consolidated report for remaining phase-level acceptance gates.

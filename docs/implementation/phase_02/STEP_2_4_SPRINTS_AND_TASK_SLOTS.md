# Step 2.4 · Sprints and abstract task slots

## Objective

Define four planned seven-day sprints and twenty slots for each role.

## Existing source inspected

Phase 1 normalized stack purposes, role skill IDs, snapshot entries and curated templates.

## Implementation and design decisions

Stable slot IDs and role objectives bind role skills and confirmed stack purposes to credible opportunities. Each slot defines permitted artifact formats and a dependency on the preceding accepted artifact. Additional skills require proposed placement within an existing objective and independent semantic approval.

## Files

`internship_framework.py`, `internship_framework_data.py` and `test_internship_framework.py`. The consolidated report includes the entire inventory.

## Tests and observed results

15 framework tests covered fixed ordering, dependency acyclicity, unique IDs, full competence opportunities, and all 14 curated stack templates.

## Limitations and deferred behavior

Confirmed stack mappings admit only technologies and purposes present in the snapshot. Additional skills have no automatically assigned opportunity.

## Acceptance checklist

- [x] Define four planned seven-day sprints and twenty slots for each role.
- [x] Record the implementation boundary and observed evidence.
- See the consolidated report for remaining phase-level acceptance gates.

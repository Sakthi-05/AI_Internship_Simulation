# Step 1.7 · Baseline question allocation

The goal was to allocate 24 weighted slots from a finalized applicable skill snapshot without AI or rating-driven allocation. Reviewed the Step 1.3 skill source and weight definitions, Step 1.4 template and technology bindings, and Steps 1.5–1.6 snapshot and finalization paths.

## Implementation

- `technology_catalogue.py` advances the independent technology version to `1.1.0`. Each selected primary language has its own Critical skill. Framework and database mappings remain independent. One canonical language ID maps to one skill even when JavaScript serves both sides of MERN.
- `technology_stack_service.py` preserves deterministic dependency compatibility and excludes unwanted required technologies. Complete preference sets come first, followed by counts of familiar languages and frameworks (rating at least 2), then template order. Rating 1 remains viable. Technology version changes make old drafts stale through the existing version check. Finalized snapshots remain unchanged and need a new revision before starting an assessment under the revised specification.
- `baseline_allocation.py` validates unique IDs and display order, role ownership, mandatory role coverage, versioned snapshot inputs, derived weights and tier capacity. It allocates slots by complexity row then tier, selecting the least-used skill within that tier and breaking ties by snapshot order. This gives every applicable skill a primary question before repeats within its tier. Slot UUIDs derive from the snapshot UUID, allocation version and position. The plan includes a SHA-256 fingerprint, coverage and distribution.
- With Optional skills, rows are 8/3/1, 5/2/1 and 3/1/0, with weighted maximum 62. Without them, rows are 9/3, 5/3 and 3/1, with weighted maximum 65. One Optional receives both prescribed slots. Two receive one each.

## Verification and acceptance

`test_baseline_allocation.py` checks all 14 templates at 0, 1 and 2 Optional skills, weighting, coverage, deterministic order, invalid mandatory scope and all tier overflow cases. Existing template count assertions were updated only for the approved language mappings. Focused allocation and stack suite: **115 passed**. Finalized older profiles keep the old catalogue version. No duration or scoring decisions depend on a self-rating.

The execution environment and final regression commands are recorded in the [Phase 1 completion report](PHASE_01_COMPLETION_REPORT.md).

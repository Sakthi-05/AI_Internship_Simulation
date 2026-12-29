"""Campus equipment fixture. All scores are synthetic, based on inspectable submissions."""

from pathlib import Path

from demo_track_projects import DemoProject

TITLE = "Campus Equipment Lending and Reservation Platform"
CHECKS = (
    "Mount the React interface and Express API from a documented local layout",
    "Define equipment, reservation and borrower records with stable identifiers",
    "Validate required inventory fields before accepting an item",
    "Expose a catalogue endpoint and distinguish unknown items from unavailable items",
    "Explain startup, local seed data and the validation checklist",
    "Validate reservation windows and preserve the selected inventory item",
    "Prevent overlapping reservations for the same equipment",
    "Persist reservations and enforce a single-writer update per item",
    "Display reservation conflicts without discarding form state",
    "Verify boundary and conflict cases against a deterministic local fixture",
    "Restrict checkout to the borrower and authorized desk staff",
    "Enforce valid transitions from reserved to checked out and returned",
    "Handle repeated requests without duplicate loans",
    "Keep return and condition evidence attached to the original reservation",
    "Expose administrative overdue and maintenance views",
    "Integrate availability, reservation, checkout and return across layers",
    "Exercise competing reservations and verify conflict responses",
    "Trace inventory and loan status from a single persisted snapshot",
    "Document maintenance holds, exception handling and regression checks",
    "Deliver a reproducible handoff with setup, tests and known limitations",
)
PROJECT = DemoProject(
    TITLE, "mern",
    "Build a campus equipment catalogue, reservations and loan tracking for students and desk staff.",
    "equipment reservation", CHECKS,
)
LEVELS = ("INTERMEDIATE",) * 3 + ("BEGINNER",) * 2 + ("INTERMEDIATE",) * 5 + ("ADVANCED",) * 10
FOCUS = (
    "entry-point wiring", "stable record identifiers", "inventory validation", "catalogue errors",
    "local setup", "reservation windows", "overlap detection", "atomic writes", "conflict feedback",
    "boundary cases", "borrower ownership", "loan transitions", "idempotency", "return condition",
    "desk oversight", "integration", "concurrency", "consistent availability", "maintenance", "handoff",
)
DEFECTS = {
    1: "The setup omitted the API validation and its configuration check.",
    2: "The first inventory schema accepted records without a stable identifier.",
    3: "The first inventory validator accepted empty item labels.",
}


def snapshot(sequence, revision):
    base = Path(__file__).with_name("campus_equipment_fixture")
    files = {
        path.relative_to(base).as_posix(): path.read_text(encoding="utf-8")
        for path in sorted(base.rglob("*")) if path.is_file()
    }
    # Deliver successive views of the same application. Future routes and their tests
    # are absent from earlier snapshots.
    milestones = {
        "server/reservations.mjs": 6,
        "tests/reservations.test.mjs": 10,
        "server/loans.mjs": 11,
    }
    files = {path: body for path, body in files.items() if milestones.get(path, 1) <= sequence}
    if sequence < 6:
        files["server/index.mjs"] = "\n".join(
            line for line in files["server/index.mjs"].splitlines()
            if "reservationRoutes" not in line and "loanRoutes" not in line
        ) + "\n"
    elif sequence < 11:
        files["server/index.mjs"] = "\n".join(
            line for line in files["server/index.mjs"].splitlines() if "loanRoutes" not in line
        ) + "\n"
    if sequence == 1 and not revision:
        files["server/index.mjs"] = files["server/index.mjs"].replace(
            'if (!process.env.MONGO_URL) throw new Error("Set MONGO_URL before startup");', ""
        )
    if sequence == 2 and not revision:
        files["server/inventory.mjs"] = files["server/inventory.mjs"].replace("required: true, unique: true", "unique: true")
    if sequence == 3 and not revision:
        files["server/inventory.mjs"] = files["server/inventory.mjs"].replace("&& label.trim().length > 0", "")
    return files

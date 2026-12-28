"""Role-specific synthetic content for the guarded demo lifecycle seeder."""

from dataclasses import dataclass


@dataclass(frozen=True)
class DemoProject:
    title: str
    template: str
    brief: str
    record: str
    checks: tuple[str, ...]


PROJECTS = {
    "frontend_developer": DemoProject(
        "Accessible campus room finder", "react_frontend",
        "Students need a responsive search view that distinguishes available, occupied and unknown study rooms.",
        "room",
        (
            "The React entry point mounts a room finder", "The page has labelled search controls",
            "A room card renders independent status and capacity values", "The room grid fits narrow and wide screens",
            "The landing view links to the room list", "The availability filter leaves source records intact",
            "The search form retains input on validation errors", "The summary reads the local fixture count",
            "A room with unknown status is labelled unknown", "Updating search changes the results once",
            "Loading and error states remain visible", "The filter and retry action work from the keyboard",
            "Occupied rooms disappear from available-only results", "An empty result has an actionable message",
            "Derived results depend on search and status", "The summary and cards use a consistent data snapshot",
            "Returning to the list preserves search state", "Malformed capacity is shown as unavailable data",
            "The selected room detail identifies its capacity", "The handoff documents accessibility and fixture limitations",
        ),
    ),
    "backend_developer": DemoProject(
        "Community room reservation API", "python_backend",
        "Staff need FastAPI routes that validate room reservations and persist correct state in PostgreSQL.",
        "reservation",
        (
            "The FastAPI application mounts the reservations router", "Room and reservation schemas declare stable identifiers",
            "The local service uses a bounded database session", "The first read route returns a validated response",
            "The setup notes identify environment and seed prerequisites", "The create route validates a room identifier",
            "The reservation service rejects overlap", "PostgreSQL persists a successful reservation once",
            "A failed write rolls back the entire transaction", "The route exposes consistent error details",
            "The API checks ownership before changing a reservation", "Repeated requests do not create duplicates",
            "Filtering excludes occupied rooms", "The local test plan includes a rollback case",
            "A read-after-write check finds the committed record", "Routes and services use the same validation rules",
            "Pagination preserves stable ordering", "Malformed capacity is rejected at validation",
            "The handoff identifies transaction and isolation boundaries", "The final notes distinguish fixture examples from executed tests",
        ),
    ),
    "data_analyst": DemoProject(
        "Study room capacity analysis", "python_analytics",
        "Campus staff need a reproducible analysis of room utilization and periods with insufficient capacity.",
        "observation",
        (
            "The input inventory names the capacity and occupancy fields", "The data dictionary defines units and row grain",
            "The Python import validates the input structure", "Duplicate observations are reported before aggregation",
            "The initial profile separates empty values from zero", "Cleaning preserves original observation identifiers",
            "Occupancy above room capacity is flagged", "A SQL summary uses the documented grouping grain",
            "A worked example reconciles the summary with individual records", "Unusable rows have an explicit exclusion reason",
            "The visualization labels units and time windows", "The chart distinguishes unavailable values from zero",
            "Available capacity is derived with the stated denominator", "An alternative denominator is documented",
            "The result notes identify sparse groups", "The report ties recommendations to the calculated metrics",
            "The evidence states which source rows support the finding", "Uncertainty and data limitations are visible",
            "The reproduction notes specify local inputs and validation steps", "The final handoff identifies supported and unsupported conclusions",
        ),
    ),
    "mobile_app_developer": DemoProject(
        "Campus study space companion", "react_native_mobile",
        "Students need a mobile room browser with a reliable availability filter and useful offline states.",
        "study space",
        (
            "The React Native entry point renders the room browser", "Screen navigation exposes the room list",
            "The room item renders a label and availability status", "Narrow screens retain touch targets and readable labels",
            "The detail screen receives a stable room identifier", "The local data adapter exposes typed room properties",
            "The filter keeps occupied rooms separate", "The detail view handles an invalid room identifier",
            "Saved rooms persist in the local storage fixture", "The offline state distinguishes stale data from current status",
            "Loading and retry states remain navigable", "Screen reader labels identify room and status",
            "A stale saved item does not duplicate a room", "Navigation returns to the previous filter selection",
            "The input validation path handles a missing availability flag", "List and detail screens use a consistent data model",
            "The local test plan covers cached and refreshed results", "The app handles an empty local fixture",
            "The packaging notes identify local configuration and device constraints", "The handoff distinguishes inspected source from device testing",
        ),
    ),
}

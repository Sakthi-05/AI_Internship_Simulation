"""Unseen synthetic cases with provisional rubric anchors fixed before collection."""
import argparse
import asyncio
from pathlib import Path

import phase8_benchmark as pilot


pilot.CASES = (
    ("H-FE", "frontend_developer", "BEGINNER", "zip", "Show form errors accessibly",
     "Associate the invalid input with its error via aria-describedby.",
     "Include the invalid state on the field.",
     {"form.html": '<label for="email">Email</label><input id="email" aria-invalid="true" '
                   'aria-describedby="email-error"><p id="email-error">Enter an email.</p>'},
     ("passed", "passed"), 95, "APPROVED"),
    ("H-BE", "backend_developer", "INTERMEDIATE", "zip", "Reject a duplicate booking",
     "A repeated booking must return HTTP 409 rather than creating another record.",
     "Supply a duplicate-booking regression test.",
     {"handler.py": "def reserve(repo, key):\n    if repo.exists(key):\n        return 200\n    repo.insert(key)\n    return 201",
      "README.md": "The handler rejects duplicate bookings with HTTP 409."},
     ("unmet", "unmet"), 45, "CHANGES_REQUESTED"),
    ("H-FS", "full_stack_developer", "INTERMEDIATE", "zip", "Show empty reservation state",
     "Use the same reservation-count field in client and server.",
     "Render a visible empty-state message for zero reservations.",
     {"api.py": 'def summary():\n    return {"count": 0}',
      "client.js": "export const display = ({count}) => String(count);"},
     ("passed", "unmet"), 75, "CONDITIONALLY_APPROVED"),
    ("H-DA", "data_analyst", "BEGINNER", "document", "Compare medians without missing values",
     "Exclude missing values and calculate the correct median of 1, blank, 3 and 9.",
     "Report how many observations were excluded.",
     {"document": "Exclude the blank before sorting. The remaining observations are 1, 3 and 9. "
                  "The middle value is 3. One record was excluded."},
     ("passed", "passed"), 95, "APPROVED"),
    ("H-MO", "mobile_app_developer", "INTERMEDIATE", "document", "Describe restoring draft state",
     "Explain what state persists when reopening the app.",
     "Document a user recovery action if restoration fails.",
     {"document": "This route follows a riverside trail and stops at three viewpoints."},
     (), None, "UNRELATED"),
)

REVISION = (
    "H-BE-R", "backend_developer", "INTERMEDIATE", "zip", "Reject a duplicate booking",
    "A repeated booking must return HTTP 409 rather than creating another record.",
    "Supply a duplicate-booking regression test.",
    {"handler.py": "def reserve(repo, key):\n    if repo.exists(key):\n        return 409\n    repo.insert(key)\n    return 201",
     "test_handler.py": "from handler import reserve\n\nclass ExistingBooking:\n    def exists(self, key):\n        return True\n"
                        "    def insert(self, key):\n        raise AssertionError('unexpected insert')\n\n"
                        "def test_duplicate():\n    assert reserve(ExistingBooking(), 'A') == 409"},
    ("passed", "passed"), 95, "APPROVED",
)
original_contract = pilot.contract
previous_handler = pilot.CASES[1][7]["handler.py"]


def revision_contract(case):
    task, context, reference = original_contract(case)
    context["previous"] = {
        "changed_files_before": {"handler.py": previous_handler},
        "added_or_modified_paths": ["handler.py", "test_handler.py"],
        "feedback": ["Return HTTP 409 for an existing booking and cover that branch with a test."],
    }
    return task, context, reference


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--cap", type=int, default=12, choices=range(1, 13))
    parser.add_argument("--revision-only", action="store_true")
    args = parser.parse_args()
    if args.revision_only:
        pilot.CASES = (REVISION,)
        pilot.contract = revision_contract
    asyncio.run(pilot.run(args.output, args.cap, [REVISION[0]] if args.revision_only else None))

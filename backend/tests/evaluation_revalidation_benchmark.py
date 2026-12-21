"""Freeze a blinded 40-case review package; never invent human reference labels."""
import json
from pathlib import Path

from phase82_benchmark import blank_grade, grading_package

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/implementation/evaluation_revalidation/benchmark_blinded_40.json"

# New task stems are kept out of the production prompt and calibration calls.
EXTRA = {
    "frontend_developer": [
        ("Expose a loading state", "Show a loading message while a request is pending.", "Describe the error state.",
         {"view.js": "export const status = pending => pending ? '<p>Loading</p>' : '<p>Ready</p>';", "README.md": "On error, display Retry."}),
        ("Label a search input", "Associate the search input with a visible label.", "Provide a clear button.",
         {"search.html": '<label for="q">Search</label><input id="q"><button type="reset">Clear</button>'}),
        ("Prevent empty navigation", "Disable navigation when the result list is empty.", "Describe the corresponding nonempty state.",
         {"nav.js": "export const disabled = rows => rows.length === 0;", "README.md": "When rows exist the navigation remains enabled."}),
    ],
    "backend_developer": [
        ("Validate page size", "Reject a page size below one before reading records.", "Test the lower boundary.",
         {"handler.py": "def list_items(n):\n    if n < 1: return 400\n    return 200", "test_handler.py": "def test_zero():\n    assert list_items(0) == 400"}),
        ("Reject blank names", "Reject a blank name without calling save.", "Cover the valid-name branch.",
         {"service.py": "def create(repo, name):\n    if not name.strip(): return 400\n    repo.save(name)\n    return 201"}),
        ("Handle missing record", "Return 404 when a record is absent.", "Test the absent-record branch.",
         {"service.py": "def get(repo, key):\n    item = repo.find(key)\n    return 200 if item else 404", "test_service.py": "def test_missing():\n    assert get(MissingRepo(), 'x') == 404"}),
    ],
    "full_stack_developer": [
        ("Align deletion path", "Use the same deletion path in client and server.", "Document a missing-record response.",
         {"client.js": "export const deletePath = '/items/delete';", "api.py": "DELETE_PATH = '/items/delete'", "README.md": "A missing item returns 404."}),
        ("Display API status", "Display the status field returned by the API.", "Provide an unavailable-state message.",
         {"api.py": "def status(): return {'state': 'ready'}", "client.js": "export const render = value => value.status;"}),
        ("Submit matching identifier", "Send the item identifier expected by the server.", "Describe how missing identifiers are handled.",
         {"client.js": "export const payload = item => ({item_id: item.id});", "api.py": "def save(body): return body['item_id']", "README.md": "Missing item_id is rejected."}),
    ],
    "data_analyst": [
        ("Compute a mean", "Calculate the mean of 2, 4 and 6.", "Show the arithmetic.",
         {"document": "The mean is 4 because (2 + 4 + 6) / 3 = 4."}),
        ("Report missing values", "Count missing values in 1, blank and blank.", "State the denominator.",
         {"document": "Two values are missing. There are three observations."}),
        ("Compare medians", "Calculate the median of 1, 2 and 9.", "State the sorted values.",
         {"document": "The median is 9. The sorted values are 1, 2 and 9."}),
    ],
    "mobile_app_developer": [
        ("Explain draft storage", "Explain where a draft is stored while offline.", "Explain how the user retries synchronization.",
         {"document": "Save the draft locally while offline. Provide a Retry sync control when the device reconnects."}),
        ("Describe permission denial", "Describe the user-visible result when camera permission is denied.", "Explain a recovery action.",
         {"document": "The camera action shows a permission-denied message. The user can open app settings to grant permission."}),
        ("Describe restoring navigation", "Explain how a saved route is restored after relaunch.", "Explain the missing-route fallback.",
         {"document": "Store the current route locally and restore it after relaunch. If unavailable, show the home screen."}),
    ],
}


def build():
    source = grading_package()
    cases = [{**row, "partition": "calibration"} for row in source["cases"]]
    for role, examples in EXTRA.items():
        code = {"frontend_developer": "FE", "backend_developer": "BE", "full_stack_developer": "FS",
                "data_analyst": "DA", "mobile_app_developer": "MO"}[role]
        for index, (title, mandatory, improvement, evidence) in enumerate(examples, 1):
            format_ = "document" if role in {"data_analyst", "mobile_app_developer"} else "zip"
            cases.append({"case_id": f"NEW-{code}-{index:02}", "role": role, "difficulty": "BEGINNER",
                          "format": format_, "partition": "held_out_unreviewed",
                          "specification": {"title": title, "context": "Synthetic static evidence.",
                                            "deliverable": f"Submit {format_} evidence.",
                                            "constraints": ["Do not claim execution from static evidence."],
                                            "criteria": [{"id": "required", "classification": "mandatory", "description": mandatory},
                                                         {"id": "extension", "classification": "improvement", "description": improvement}]},
                          "evidence": evidence, "previous_evidence": None, "human_judgment": blank_grade()})
    assert len(cases) == 40 and len({c["case_id"] for c in cases}) == 40
    return {"version": "revalidation-blinded-1", "status": "ungraded; freeze before independent review or evaluation",
            "review_protocol": source["review_protocol"], "cases": cases}


if __name__ == "__main__":
    if OUT.exists():
        raise SystemExit("Refusing to overwrite the frozen package")
    OUT.write_text(json.dumps(build(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Frozen {len(build()['cases'])} ungraded cases at {OUT}")

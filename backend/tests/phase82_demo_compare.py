"""Export a sanitized controlled final and verify its rendered report."""
import json
import sys
from pathlib import Path

import pymupdf
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.core.config import settings

target = make_url(settings.DATABASE_URL)
assert (target.host, target.username, target.database) == ("127.0.0.1", "phase16", "aiwse_phase16_test")
assert target.port and target.port != 5432
engine = create_engine(target)
path = Path(sys.argv[1])
expected_pdf = path.read_bytes()
with engine.connect() as connection:
    row = connection.execute(text("SELECT report_data, pdf FROM internship_finals WHERE status='completed' AND pdf=:pdf"), {"pdf": expected_pdf}).one()
data, pdf = row
assert expected_pdf == bytes(pdf), "PDF differs from canonical stored bytes"
doc = pymupdf.open(stream=bytes(pdf), filetype="pdf")
pages = [page.get_text() for page in doc]
rendered = " ".join(pages)
tasks, reviews, timing = data["tasks"], data["reviews"], data["timing"]
checks = {
    "pdf_matches_canonical_bytes": True,
    "twenty_distinct_tasks": len(tasks) == 20 and len({item["title"] for item in tasks}) == 20,
    "four_reviews": len(reviews) == 4,
    "twenty_defences": sum(len(item["defence"]) for item in reviews) == 20,
    "six_events": sum(len(item["events"]) for item in reviews) == 6,
    "pause_and_extension": timing["pause_count"] == 1 and len(timing["sprints"][0]["extensions"]) == 1,
    "nonzero_sprint_timing": all(item["elapsed_seconds"] > 3600 for item in timing["sprints"]),
    "task_titles_present": all(item["title"] in rendered for item in tasks),
    "no_generic_justification": "The recorded evidence supports this assessment." not in rendered,
}
def sanitize(value):
    if isinstance(value, dict):
        return {key: sanitize(item) for key, item in value.items()
                if key not in {"id", "student_id", "workspace_id", "request_id", "email", "name"}}
    if isinstance(value, list):
        return [sanitize(item) for item in value]
    return value

export = sanitize({"mode": "controlled", "tasks": tasks, "reviews": reviews, "timing": timing,
          "final_competencies": data["final_competencies"], "synthesis": data.get("synthesis")}
)
Path(sys.argv[2]).write_text(json.dumps(export, indent=2, default=str), encoding="utf8")
Path(sys.argv[3]).write_text(json.dumps({"checks": checks, "pages": len(pages)}, indent=2), encoding="utf8")
assert all(checks.values()), checks
print(json.dumps(checks))

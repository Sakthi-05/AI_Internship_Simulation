"""Preparation materials for the active campus workplace checkpoint."""

import io
from pathlib import Path
from zipfile import ZipFile

from campus_equipment_fixture import snapshot

EVENT_TITLE = "Team dependency update"
EVENT_DESCRIPTION = "QA needs a handoff for reservation retries after an uncertain response."
EVENT_ACTION = (
    "Give QA the same-reference retry and changed-payload checks. State who owns "
    "the API fix, who compares booking counts, and what discrepancy would block the handoff."
)
RESPONSE = (
    "I own the reservation retry fix. QA can send the same reservation reference and payload twice "
    "after simulating a lost reply, then compare the booking count before and after the retry. "
    "Expect the same reference and one booking. Repeat with that reference and a changed return time; "
    "expect a 409 and an unchanged booking. Please send me both status codes and the counts. "
    "I will hold the handoff if the replay creates a second booking or the changed payload updates the original. "
    "These are proposed checks; the integration test has not been run against MongoDB."
)
REPLAY_CODE = """export function replayDecision(bookings, reservation) {
  const stored = bookings.find(row => row.key === reservation.key);
  if (!stored) return 'new';
  return stored.borrower === reservation.borrower
    && +stored.starts === +reservation.starts && +stored.ends === +reservation.ends
    ? 'replay' : 'conflict';
}
"""
REPLAY_TEST = """import assert from 'node:assert/strict';
import test from 'node:test';
import { replayDecision } from '../server/replay.mjs';

const booking = {
  key: 'camera-17', borrower: 'student-a',
  starts: new Date('2027-01-07T10:00:00Z'), ends: new Date('2027-01-07T12:00:00Z'),
};

test('identical repeat reuses the existing booking', () => {
  const bookings = [booking];
  assert.equal(replayDecision(bookings, { ...booking }), 'replay');
  assert.equal(bookings.length, 1);
});

test('same reference with a changed borrower or return date is a conflict', () => {
  assert.equal(replayDecision([booking], { ...booking, borrower: 'student-b' }), 'conflict');
  assert.equal(replayDecision([booking], { ...booking, ends: new Date('2027-01-07T13:00:00Z') }), 'conflict');
});

test('unused reference is treated as a new reservation', () => {
  assert.equal(replayDecision([booking], { ...booking, key: 'camera-18' }), 'new');
});
"""


def write_materials(directory, task, event, dependencies):
    from app.services.internship_submission_evidence import archive_evidence

    spec = task["task"]
    assert task["sequence"] == 13 and spec["submission_format"] == "zip"
    assert event["specification"]["action"] == EVENT_ACTION
    before = snapshot(12, True)
    source = before["server/reservations.mjs"]
    old = """    const duplicate = current.bookings.find(row => row.key === key);
    if (duplicate && duplicate.borrower === borrower && +duplicate.starts === +starts && +duplicate.ends === +ends) {
      return res.json({ key, equipmentId });
    }"""
    assert old in source
    before["server/reservations.mjs"] = (
        'import { replayDecision } from "./replay.mjs";\n' + source.replace(old, """    const replay = replayDecision(current.bookings, { key, borrower, starts, ends });
    if (replay === "replay") return res.json({ key, equipmentId });
    if (replay === "conflict") return res.status(409).json({ error: "Reservation reference is already in use" });""")
    )
    before["server/replay.mjs"] = REPLAY_CODE
    before["tests/replay.test.mjs"] = REPLAY_TEST
    before["README.md"] = f"""# {spec['title']}

After a lost response, retry with the original reservation reference and payload.
The React form preserves those values on errors. Express returns an identical
booking on exact replay. A changed borrower or date for the same reference is
rejected with 409. MongoDB's guarded update excludes an existing reference.

## Diagnosis and troubleshooting

A collision previously fell through to broad availability or overlap feedback.
The distinct response tells the client to check whether the reference belongs
to the original payload. Trigger a lost reply, retry, and compare booking
counts. A duplicate row or a changed row is a failure. Inspect
server/reservations.mjs, server/replay.mjs and tests/replay.test.mjs.

## Verification

Run npm test or node --test tests/replay.test.mjs for pure decision checks.
For a local integration check use a disposable MongoDB, start the API and submit
two identical requests, then a changed payload using the same reference.
Expected statuses are 201, 200 and 409 with one original booking.
No executed MongoDB or browser integration result is claimed.
"""
    archive = io.BytesIO()
    with ZipFile(archive, "w") as bundle:
        for name, contents in sorted(before.items()):
            bundle.writestr(name, contents)
    zip_bytes = archive.getvalue()
    validated = archive_evidence(zip_bytes)
    assert "tests/replay.test.mjs" in validated.files
    directory.mkdir()
    (directory / "task13_submission.zip").write_bytes(zip_bytes)
    lines = [f"# {spec['title']}", "", f"**Objective** · {spec['objective']}",
             f"**Deliverable** · {spec['deliverable']}", "", "## Requirements", ""]
    lines += [f"- {item['description']}" for item in spec["requirements"]]
    lines += ["", "## Acceptance criteria", ""]
    lines += [f"- **{item['classification'].title()}** · {item['description']} Evidence: {item['expected_evidence']}"
              for item in spec["criteria"]]
    lines += ["", "## Accepted dependencies", ""]
    lines += [f"- Task {i['sequence']} · `{i['logical_path']}` · {i['category']} · version {i['version']}"
              for i in dependencies] or ["- No accepted dependency is required by this slot."]
    lines += ["", "## Work completed and next step", "",
              "Tasks 1–12 cover the equipment catalogue, reservations, conflict handling and desk loan workflow.",
              "For Task 13, isolate exact replay from reference collisions across the form, API and stored booking.",
              "Keep the original booking on exact replay and return an actionable 409 for a changed payload.",
              "Use the accompanying source and test file. The ZIP has not been submitted or evaluated."]
    (directory / "TASK_13_CONTEXT.md").write_text("\n".join(lines) + "\n", encoding="utf8")
    (directory / "WORKPLACE_RESPONSE_GUIDE.md").write_text(
        f"# {EVENT_TITLE}\n\n**Sprint 3 · Technical Lead**\n\n{EVENT_DESCRIPTION}\n\n"
        f"**Required action** · {EVENT_ACTION}\n\n"
        "This is the QA handoff for the same-reference retry cases addressed in Task 13.\n\n"
        f"## Suggested response\n\n{RESPONSE}\n\n"
        "## Live procedure\n\nOpen the pending notification and choose **Acknowledge**. "
        "The event remains pending until the written response is submitted and accepted. "
        "Review the wording against what you actually checked before submitting.\n\n"
        "## Question for the Technical Lead\n\n"
        "After a lost reply, how should QA distinguish a valid retry from a conflict without creating another booking?\n",
        encoding="utf8",
    )

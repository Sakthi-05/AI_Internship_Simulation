"""Deterministic A4 performance report from the saved assessment and synthesis."""

from datetime import timezone
from io import BytesIO
from statistics import mean
import re
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Circle, Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.services.internship_framework import COMMON_COMPETENCIES, DIFFICULTIES


NAVY = colors.HexColor("#142650")
INK = colors.HexColor("#24324B")
MUTED = colors.HexColor("#465573")
BLUE = colors.HexColor("#2454A6")
TEAL = colors.HexColor("#087767")
PURPLE = colors.HexColor("#69459B")
SILVER = colors.HexColor("#E5E9F0")
PALE = colors.HexColor("#F4F6F9")
MARGIN = 40
WIDTH = A4[0] - 2 * MARGIN - 12  # Platypus frame padding
TRACKS = {
    "frontend_developer": "Frontend Developer",
    "backend_developer": "Backend Developer",
    "full_stack_developer": "Full Stack Developer",
    "data_analyst": "Data Analyst",
    "mobile_app_developer": "Mobile Application Developer",
}
STYLES = {
    "title": ParagraphStyle("Page title", fontName="Helvetica-Bold", fontSize=26, leading=30, textColor=NAVY, spaceAfter=12),
    "project": ParagraphStyle("Project", fontName="Helvetica-Bold", fontSize=20, leading=24, textColor=NAVY, spaceAfter=9),
    "section": ParagraphStyle("Section", fontName="Helvetica-Bold", fontSize=13, leading=17, textColor=NAVY,
                              spaceBefore=10, spaceAfter=5, keepWithNext=True),
    "body": ParagraphStyle("Body", fontSize=10, leading=14, textColor=INK, spaceAfter=5),
    "small": ParagraphStyle("Small", fontSize=9, leading=12, textColor=MUTED),
    "cell": ParagraphStyle("Cell", fontSize=9, leading=11, textColor=INK),
    "head": ParagraphStyle("Heading cell", fontName="Helvetica-Bold", fontSize=9, leading=11, textColor=colors.white),
}


def paragraph(value, style="body"):
    clean = "".join(char for char in str(value) if char.isprintable() or char == "\n")
    return Paragraph(escape(clean).replace("\n", "<br/>"), STYLES[style])


def score(value):
    return "Unassessed" if value is None else f"{float(value):.2f}".rstrip("0").rstrip(".")


def label(value):
    return str(value).replace("_", " ").title() if value else "Unrecorded"


def table(headings, rows, widths, padding=4):
    grid = Table(
        [[paragraph(value, "head") for value in headings],
         *[[value if isinstance(value, Drawing) else paragraph(value, "cell") for value in row] for row in rows]],
        colWidths=widths, repeatRows=1, hAlign="LEFT",
    )
    grid.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), (colors.white, PALE)),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), padding),
        ("BOTTOMPADDING", (0, 0), (-1, -1), padding),
        ("LINEBELOW", (0, -1), (-1, -1), .6, SILVER),
    ]))
    return grid


def bars(rows, colour, coverage=False):
    """Each row wraps independently; even wrapped labels retain the same score axis."""
    label_width = 190 if coverage else 237
    scale = 175 if coverage else 202
    tail = WIDTH - label_width - scale
    header = Drawing(scale, 16)
    for mark in range(0, 101, 25):
        header.add(String(scale * mark / 100, 4, str(mark), fontName="Helvetica", fontSize=8, fillColor=MUTED,
                          textAnchor="start" if mark == 0 else "end" if mark == 100 else "middle"))
    cells = [["", header, paragraph("Score / coverage" if coverage else "Score", "small")]]
    for name, value, note in rows:
        graphic = Drawing(scale, 12)
        graphic.add(Rect(0, 3, scale, 6, fillColor=SILVER, strokeColor=None))
        if value is not None:
            if value == 0:
                graphic.add(Circle(2, 6, 2, fillColor=colour, strokeColor=None))
            else:
                graphic.add(Rect(0, 3, scale * float(value) / 100, 6, fillColor=colour, strokeColor=None))
        text = score(value) + (f"\n{note}" if note else "")
        cells.append([paragraph(name, "cell"), graphic, paragraph(text, "cell")])
    result = Table(cells, colWidths=(label_width, scale, tail), hAlign="LEFT", repeatRows=1)
    result.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (1, 0), (1, -1), 0), ("RIGHTPADDING", (1, 0), (1, -1), 0),
        ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ("LINEBELOW", (0, 0), (-1, 0), .5, SILVER),
    ]))
    return result


def trajectory(tasks):
    plot = Drawing(WIDTH, 94)
    left, span = 84, WIDTH - 101
    for index, level in enumerate(DIFFICULTIES):
        y = 23 + index * 19
        plot.add(String(0, y - 3, label(level), fontName="Helvetica", fontSize=9, fillColor=INK))
        plot.add(Line(left, y, left + span, y, strokeColor=SILVER, strokeWidth=.6))
    prior = None
    for index, task in enumerate(tasks):
        x = left + index * span / max(1, len(tasks) - 1)
        plot.add(String(x, 5, str(index + 1), fontName="Helvetica", fontSize=8, fillColor=MUTED, textAnchor="middle"))
        if task.get("difficulty") not in DIFFICULTIES:
            prior = None
            continue
        y = 23 + DIFFICULTIES.index(task["difficulty"]) * 19
        if prior is not None:
            plot.add(Line(*prior, x, y, strokeColor=PURPLE, strokeWidth=1.5))
        plot.add(Circle(x, y, 2.6, fillColor=PURPLE, strokeColor=None))
        prior = (x, y)
    return plot


def sprint_progress(count):
    drawing = Drawing(91, 16)
    for index in range(5):
        drawing.add(Rect(index * 13, 4, 10, 8, fillColor=TEAL if index < count else SILVER, strokeColor=None))
    drawing.add(String(70, 4, f"{count}/5", fontName="Helvetica", fontSize=9, fillColor=INK))
    return drawing


def score_pair(initial, final):
    drawing = Drawing(74, 12)
    for value, y, colour in ((initial, 7, BLUE), (final, 1, TEAL)):
        drawing.add(Rect(0, y, 74, 4, fillColor=SILVER, strokeColor=None))
        if value is not None:
            drawing.add(Rect(0, y, max(.6, 74 * float(value) / 100), 4, fillColor=colour, strokeColor=None))
    return drawing


def concise(value, limit=210):
    """Use a complete leading sentence when possible, with evidence kept in the record."""
    words = " ".join(str(value or "").split())
    words = re.sub(r"\bbf:[a-f0-9]{24}(?: \([^)]+\))?\s*[-—·]?\s*", "", words)
    words = re.sub(r"\b(?:s\d+:)?(?:workplace|technical|defence):\d+(?::\d+)?\b", "recorded evidence", words)
    words = re.sub(r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", "the recorded item", words, flags=re.I)
    words = words.replace("—", "-").replace("–", "-")
    ends = [match.end() for match in re.finditer(r"[.!?](?=\s|$)", words) if match.end() <= limit]
    if len(words) <= limit:
        return words
    if ends and ends[0] >= 25:
        return words[:ends[0]]
    return words[:limit].rsplit(" ", 1)[0] + "..."


def synthesis_entries(items, *, require_evidence=False):
    """Select distinct published statements without adding or repeating findings."""
    selected = []
    seen = set()
    for item in items or []:
        if require_evidence and not any(item.get("evidence_refs") or []):
            continue
        text = concise(item.get("text"))
        signature = re.sub(r"[^\w]+", " ", text.casefold()).strip()
        if signature and signature not in seen:
            seen.add(signature)
            selected.append((text, concise(item.get("success_check"), 118)))
        if len(selected) == 3:
            break
    return selected


def render_pdf(report_id, version, generated_at, data, synthesis):
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=58, bottomMargin=47,
        title="Internship performance report", author="VTU internship simulation", invariant=1,
    )
    tasks = data.get("tasks", [])
    reviews = sorted(data.get("reviews", []), key=lambda row: row["sprint"])
    reviews_by_sprint = {row["sprint"]: row for row in reviews}
    competencies = {row["id"]: row for row in data.get("final_competencies", [])}
    names = dict(COMMON_COMPETENCIES) | data.get("competency_labels", {})
    project = re.sub(r"^\[Synthetic demo\]\s*", "", data.get("title") or "Project")
    role = data.get("role")
    track = TRACKS.get(role, label(role))
    student = (data.get("student") or {}).get("name") or "Name unavailable"
    if student.startswith("[Synthetic demo]"):
        student = student.removeprefix("[Synthetic demo]").strip()
        student = re.sub(r"\s+·\s+" + re.escape(track) + r"$", "", student, flags=re.I)
    baseline = data.get("baseline", {}).get("weighted_percentage")
    stack = ", ".join(item.get("technology_label") or label(item.get("technology_id"))
                      for item in data.get("stack", []))
    story = [paragraph("Internship overview", "title"), paragraph(project, "project"),
             paragraph(f"Student: {student}"), paragraph(f"Career track: {track}"),
             paragraph(f"Technology stack: {stack or 'Unrecorded'}"),
             Spacer(1, 10)]
    story.append(table(
        ["Weighted baseline", "Starting difficulty", "Approved tasks", "Completed sprints", "Sprint Defences completed"],
        [[f"{float(baseline):.2f}%" if baseline is not None else "Unassessed", label(data.get("initial_difficulty")),
          f"{len(tasks)} / 20", f"{len(reviews)} / 4", f"{sum(bool(row.get('defence')) for row in reviews)} / 4"]],
        (104, 107, 91, 99, WIDTH - 401), padding=8,
    ))
    story.append(paragraph("Internship progression", "section"))
    milestones = {item["sprint_number"]: item["description"] for item in data.get("milestones", [])}
    progression = []
    for sprint in range(1, 5):
        count = sum(task.get("sprint") == sprint for task in tasks)
        progression.append([f"Sprint {sprint}", milestones.get(sprint, "Core project work"),
                            sprint_progress(count),
                            "Published" if sprint in reviews_by_sprint else "Unavailable"])
    story.append(table(["Sprint", "Project milestone", "Approved core tasks", "Canonical review"], progression,
                       (61, WIDTH - 286, 116, 109), padding=13))
    story.extend([Spacer(1, 10), paragraph("Each filled square represents one approved core task.", "small")])
    story.append(paragraph("Report scope", "section"))
    story.append(paragraph(f"{data.get('planned_days', 28)} planned days. The following pages summarize the published work, competency evidence and final assessment. Detailed findings remain in the internship records."))
    if data.get("title", "").startswith("[Synthetic demo]"):
        story.append(paragraph("Synthetic demonstration account", "small"))

    story.extend([PageBreak(), paragraph("Practical performance", "title")])
    pairs = [(float(task["initial_correctness"]), float(task["accepted_correctness"])) for task in tasks
             if task.get("initial_correctness") is not None and task.get("accepted_correctness") is not None]
    changes = [final - initial for initial, final in pairs]
    revisions = sum(task.get("revisions") or 0 for task in tasks)
    improved = sum(change > 0 for change in changes)
    story.append(paragraph(f"Meaningful revisions: {revisions}. {improved} of {len(changes)} comparable tasks improved."
                           + (f" Mean change {mean(changes):+.1f} points." if changes else "")))
    if pairs:
        initial, final = (mean(values) for values in zip(*pairs))
        story.append(paragraph(f"Average correctness: {initial:.2f}% initial, {final:.2f}% final accepted.",
                               "small"))
    else:
        story.append(paragraph("Average correctness unavailable.", "small"))
    story.append(paragraph("Paired bars on a 0-100 scale: blue is initial, green is final accepted.", "small"))
    story.append(table(["Task", "Core task", "Initial", "Final", "Change", "Score bars"], [
        [f"{index:02}", task.get("title") or "Core task", score(task.get("initial_correctness")),
         score(task.get("accepted_correctness")),
         (f"{float(task['accepted_correctness']) - float(task['initial_correctness']):+g}"
          if task.get("initial_correctness") is not None and task.get("accepted_correctness") is not None else "-"),
         score_pair(task.get("initial_correctness"), task.get("accepted_correctness"))]
        for index, task in enumerate(tasks, 1)
    ], (38, WIDTH - 260, 45, 45, 49, 83), padding=3))
    story.extend([paragraph("Assigned difficulty by task", "section"), trajectory(tasks)])

    story.extend([PageBreak(), paragraph("Technical competencies", "title"),
                  paragraph("Final cumulative scores on a 0-100 scale. Unassessed indicates insufficient evidence, separate from a recorded score of zero.")])
    for title, ids, colour in (
        ("Common technical competencies", COMMON_COMPETENCIES, BLUE),
        ("Role-specific competencies", data.get("skills", {}), TEAL),
    ):
        story.append(paragraph(title, "section"))
        story.append(bars([(names.get(key) or label(key) if not re.search(r"[0-9a-f]{16,}", key)
                            else names.get(key, "Role-specific competency"),
                            competencies.get(key, {}).get("score"), None) for key in ids], colour))

    story.extend([PageBreak(), paragraph("Workplace and Defence", "title"),
                  paragraph("Workplace competencies and coverage", "section")])
    coverage = (reviews[-1].get("coverage") or {}) if reviews else {}
    workplace_rows = []
    for key in data.get("workplace_dimensions", []):
        record = coverage.get(key) or {}
        count = record.get("independent_observations")
        note = ("Coverage unrecorded" if count is None else
                f"{count} independent · " + ("sufficient" if record.get("evidence_sufficient") else "incomplete"))
        workplace_rows.append((names.get(key, label(key)), competencies.get(key, {}).get("score"), note))
    story.append(bars(workplace_rows, TEAL, coverage=True))
    story.append(paragraph("Workplace events and Manager Satisfaction", "section"))
    story.append(table(["Sprint", "Delivered events closed", "System unavailable", "Manager Satisfaction"], [
        [str(sprint), f"{sum(item['status'] == 'resolved' for item in row.get('events', []))} / {len(row['events'])}"
         if "events" in row else "Unrecorded",
         str(len(row["system_unavailable_events"])) if "system_unavailable_events" in row else "Unrecorded",
         ((row.get("satisfaction") or {}).get("category") or "Unassessed")
         + (" (default)" if row.get("satisfaction_default") else "")]
        for sprint in range(1, 5) for row in [reviews_by_sprint.get(sprint, {})]
    ], (53, 145, 125, WIDTH - 323)))
    story.extend([paragraph("Technical Defence scores", "section"),
                  bars([(f"Sprint {sprint}", reviews_by_sprint.get(sprint, {}).get("review_performance"), None)
                        for sprint in range(1, 5)], PURPLE)])

    story.extend([PageBreak(), paragraph("Final assessment", "title")])
    for key, title, empty in (
        ("strengths", "Key strengths", "No separate strengths were recorded."),
        ("concerns", "Areas for improvement", "No substantiated concern was recorded."),
        ("recommendations", "Actionable recommendations", "No separate recommendations were recorded."),
    ):
        story.append(paragraph(title, "section"))
        entries = synthesis_entries(synthesis.get(key), require_evidence=key in {"strengths", "recommendations"})
        if not entries:
            story.append(paragraph(empty))
        for text, check in entries:
            story.append(paragraph(f"• {text}" + (f" Check: {check}" if check else "")))
    story.append(paragraph("Assessment methodology and limitations", "section"))
    for text in (
        "The weighted baseline measures theory. Practical scores compare the first evaluation and final approved work. Technical Defence scores and Manager Satisfaction are separate measures.",
        "Final competency scores come from the canonical cumulative review. Workplace coverage counts independent observations, and system-unavailable opportunities do not count as missed student actions.",
        "Static evidence inspection does not establish runtime execution, authorship, actual work hours or employment readiness. Detailed evidence and evaluation history remain available in the assessment records.",
    ):
        story.append(paragraph(text))

    def frame(canvas, document):
        page_width, page_height = A4
        canvas.setFillColor(NAVY)
        canvas.rect(0, page_height - 34, page_width, 34, fill=1, stroke=0)
        canvas.setFillColor(colors.white)
        canvas.setFont("Helvetica-Bold", 10)
        canvas.drawString(MARGIN + 6, page_height - 21, "VTU INTERNSHIP SIMULATION")
        canvas.setFont("Helvetica", 9)
        canvas.drawRightString(page_width - MARGIN - 6, page_height - 21, "FINAL PERFORMANCE REPORT")
        canvas.setStrokeColor(SILVER)
        canvas.line(MARGIN + 6, 37, page_width - MARGIN - 6, 37)
        canvas.setFillColor(MUTED)
        canvas.drawString(MARGIN + 6, 23, f"Assessment v{version}  |  {generated_at.astimezone(timezone.utc):%d %b %Y} UTC")
        canvas.drawRightString(page_width - MARGIN - 6, 23, f"Page {document.page}")

    doc.build(story, onFirstPage=frame, onLaterPages=frame)
    return buffer.getvalue()

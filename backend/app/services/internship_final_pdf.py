"""Deterministic A4 rendering, using only committed-report inputs."""

from datetime import timezone
from io import BytesIO
import re
from xml.sax.saxutils import escape

from reportlab.graphics.shapes import Circle, Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, TableStyle

from app.services.internship_framework import COMMON_COMPETENCIES, DIFFICULTIES
from app.services.internship_defence_ai import score_level


INK = colors.HexColor("#16253A")
ACCENT = colors.HexColor("#116C69")
BLUE = colors.HexColor("#476AAB")

def workplace_evidence_caption(ref):
    match = re.fullmatch(r"(?:s(\d+):)?workplace:(?:(\d+):)?(\d+)", ref)
    if not match:
        return "Recorded workplace evidence"
    review_sprint, source_sprint, index = match.groups()
    sprint = review_sprint or source_sprint
    return (f"Sprint {sprint} · " if sprint else "") + f"Workplace observation {index}"


def present_behavioural_narrative(text):
    match = re.match(r"bf:[a-f0-9]{24} \(([^)]+)\) — ", text)
    if match:
        return re.sub(r" Test execution and actual security incident status are unverified\.$",
                      " Test execution is unverified.",
                      workplace_evidence_caption(match[1]) + " · " + text[match.end():])
    if text.startswith("Recorded workplace facts: "):
        text = re.sub(r"(?:s\d+:)?workplace:\d+(?::\d+)?(?= \()",
                      lambda match: workplace_evidence_caption(match[0]), text)
        return re.sub(r" Test execution and actual incidents are unverified\.$", " Test execution is unverified.", text)
    return text

def render_pdf(report_id, version, generated_at, data, synthesis):
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=47, rightMargin=47,
                            topMargin=48, bottomMargin=48, title="Simulated internship assessment",
                            author="Internship simulation", invariant=1)
    styles = getSampleStyleSheet()
    body = ParagraphStyle("ReportBody", parent=styles["BodyText"], fontSize=9.5, leading=14, textColor=INK)
    heading = ParagraphStyle("ReportHeading", parent=styles["Heading2"], textColor=ACCENT,
                             spaceBefore=13, keepWithNext=True)
    detail_heading = ParagraphStyle("DetailHeading", parent=styles["Heading3"], keepWithNext=True)
    story = []

    def paragraph(value, style=body):
        text = "".join(char for char in str(value) if char.isprintable() or char == "\n")
        story.append(Paragraph(escape(text).replace("\n", "<br/>"), style))

    def section(value):
        paragraph(value, heading)

    def score(value):
        return "Unavailable" if value is None else f"{value:g}"

    task_labels = {task["ref"]: task["title"] for task in data["tasks"]}

    def evidence_label(ref):
        if ref in task_labels:
            return task_labels[ref]
        scope, _, suffix = ref.partition(":")
        sprint, _, number = suffix.partition(":")
        caption = {"defence": "Defence question", "workplace": "Workplace observation",
                   "satisfaction": "Manager Satisfaction", "learning": "Learning observation"}.get(scope)
        if not caption or not sprint:
            return "Supporting evidence"
        return f"Sprint {sprint} · {caption}" + (f" {number}" if number else "")

    def chart(rows, width=492):
        for start in range(0, len(rows), 5):
            block = rows[start:start + 5]
            chart = Drawing(width, 27 * len(block) + 8)
            for index, (label, values) in enumerate(block):
                y = chart.height - 23 - 27 * index
                chart.add(String(0, y + 16, label, fontSize=8, fillColor=INK))
                for number, (value, colour) in enumerate(zip(values, (ACCENT, BLUE))):
                    bar_y = y + 7 - 9 * number
                    if value is not None and value > 0:
                        chart.add(Rect(0, bar_y, 390 * value / 100, 6, fillColor=colour, strokeColor=None))
                    chart.add(String(402 + 42 * number, y + 4, score(value), fontSize=7, fillColor=colour))
            story.append(chart)

    paragraph("Simulated internship assessment", styles["Title"])
    paragraph(data["title"], styles["Heading1"])
    if data.get("student"):
        paragraph("Student · " + (data["student"].get("name") or data["student"]["id"]))
    paragraph(f"{data['role'].replace('_', ' ').title()} · {data['domain'].replace('_', ' ').title()}")
    paragraph(f"Report {report_id} · Version {version} · {generated_at.astimezone(timezone.utc).isoformat(timespec='seconds')}")
    paragraph("Confirmed stack · " + ", ".join(item["technology_id"] for item in data["stack"]))
    paragraph(f"{len(data['tasks'])} approved core tasks · {len(data['reviews'])} canonical sprint reviews · "
              f"{sum(len(row['defence']) for row in data['reviews'])} defence questions")
    duration = data["active_duration"]
    paragraph(f"{data['planned_days']} planned days · " + (
        f"{duration / 3600:.2f} measured actionable hours" if duration is not None else "Measured active duration unavailable"))
    paragraph("Actual work hours are unobservable.")
    section("Executive summary")
    paragraph(f"Completed {len(data['tasks'])} approved core tasks across {len(data['reviews'])} canonical sprint reviews. "
              "The assessment reports technical performance, demonstrated workplace behaviour and separate Manager Satisfaction.")
    if synthesis.get("implementation"):
        paragraph(synthesis["implementation"]["text"])
    section("Project portfolio")
    for milestone in data.get("milestones", []):
        paragraph(f"Sprint {milestone['sprint_number']} · {milestone['description']}")
    if data.get("timing"):
        paragraph(f"Voluntary pauses · {data['timing']['pause_count']}")
        for item in data["timing"]["sprints"]:
            elapsed = item["elapsed_seconds"]
            paragraph(f"Sprint {item['number']} · 7 planned days · "
                      + (f"{elapsed / 3600:.2f} actionable hours" if elapsed is not None else "Timing unavailable")
                      + f" · {len(item['extensions'])} extensions")
    section("Baseline and starting difficulty")
    paragraph(f"Theoretical baseline {score(data['baseline']['weighted_percentage'])} · "
              f"Initial practical difficulty {data['initial_difficulty'].title()}")
    section("Practical task performance")
    paragraph("Initial evaluated correctness in green. Final accepted correctness in blue. Scale 0–100.")
    chart([(row["ref"].replace("technical:", "Sprint ").replace(":", " task "),
            [row["initial_correctness"], row["accepted_correctness"]]) for row in data["tasks"]])
    section("Practical difficulty trajectory")
    trajectory = Drawing(492, 110)
    for index, difficulty in enumerate(DIFFICULTIES):
        y = 23 + index * 23
        trajectory.add(String(0, y - 3, difficulty.title(), fontSize=8, fillColor=INK))
        trajectory.add(Line(80, y, 479, y, strokeColor=colors.HexColor("#D8E0E9"), strokeWidth=.5))
    prior = None
    for index, row in enumerate(data["tasks"], 1):
        x, y = 80 + (index - 1) * 21, 23 + DIFFICULTIES.index(row["difficulty"]) * 23
        if prior:
            trajectory.add(Line(*prior, x, y, strokeColor=ACCENT))
        trajectory.add(Circle(x, y, 2.8, fillColor=ACCENT, strokeColor=None))
        trajectory.add(String(x - 3, 6, str(index), fontSize=7, fillColor=INK))
        prior = (x, y)
    story.append(trajectory)
    section("Technical defence performance")
    chart([(f"Sprint {row['sprint']}", [row["review_performance"]]) for row in data["reviews"]])
    for title, ids in (("Common technical competencies", COMMON_COMPETENCIES),
                       ("Domain skills", data["skills"]), ("Workplace competencies", data["workplace_dimensions"])):
        section(title)
        rows = [row for row in data["final_competencies"] if row["id"] in ids]
        chart([(data.get("competency_labels", {}).get(row["id"], row["id"]), [row["score"]]) for row in rows])
        for row in rows:
            name = data.get("competency_labels", {}).get(row["id"], row["id"])
            descriptor = data.get("final_levels", {}).get(row["id"]) or row["strength"]
            if title == "Workplace competencies" and row["score"] is not None:
                descriptor = data.get("final_levels", {}).get(row["id"]) or score_level(row["score"])
            paragraph(f"{name} · {score(row['score'])}/100 · {descriptor} · {row['justification']}"
                      if row['score'] is not None else f"{name} · Unassessed (insufficient evidence) · {row['justification']}")
            if title == "Workplace competencies" and data.get("workplace_methodology"):
                coverage = data["reviews"][-1]["coverage"][row["id"]]
                paragraph(f"{coverage['independent_observations']} independent meaningful observations · "
                          + ("Sufficient cumulative evidence" if coverage["evidence_sufficient"] else "Incomplete cumulative coverage"))
                if row["evidence_refs"]:
                    paragraph("Evidence · " + ", ".join(row["evidence_refs"]))
                if row.get("behavioural_judgment"):
                    from app.services.internship_behavioural_facts import render_fact
                    for fact in row["behavioural_judgment"]["facts"]:
                        paragraph(present_behavioural_narrative(render_fact(fact)))
                    for recommendation in row["recommendations"]:
                        paragraph("Recommendation · " + recommendation)
    section("Competency progression")
    paragraph("Each sprint lists sprint score / cumulative score. Unavailable values reflect insufficient evidence.")
    progression = [["Competency", "Sprint 1", "Sprint 2", "Sprint 3", "Sprint 4"]]
    for final in data["final_competencies"]:
        cells = []
        for row in data["reviews"]:
            by_scope = [{item["id"]: item for item in row[key]} for key in
                        ("sprint_competencies", "cumulative_competencies")]
            cells.append(" / ".join(score(scope.get(final["id"], {}).get("score")) for scope in by_scope))
        name = data.get("competency_labels", {}).get(final["id"], final["id"])
        progression.append([name, *cells])
    table = LongTable([[Paragraph(escape(cell), body) for cell in row] for row in progression],
                      colWidths=(143, 88, 88, 88, 88), repeatRows=1)
    table.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("TOPPADDING", (0, 0), (-1, -1), 2),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                               ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E6F1F2")),
                               ("ROWBACKGROUNDS", (0, 1), (-1, -1), (colors.white, colors.HexColor("#F2F5F8")))]))
    story.append(table)
    section("Learning, adaptation and manager satisfaction")
    for review in data["reviews"]:
        satisfaction = review["satisfaction"]
        paragraph(f"Sprint {review['sprint']} · {satisfaction['category']}"
                  + (" (default, no eligible evidence)" if review["satisfaction_default"] else " (evidence supported)")
                  + f" · {sum(item['status'] == 'resolved' for item in review['events'])} of "
                    f"{len(review['events'])} valid delivered events resolved")
        paragraph("Workplace timing " + ("available for some events" if satisfaction["timing_available"] else "unavailable"))
        for reason in satisfaction["reasons"]:
            paragraph(present_behavioural_narrative(reason))
        if review["adaptation"]:
            paragraph(review["adaptation"]["rationale"])
        for item in review["learning"]:
            paragraph(f"{item['dimension'].replace('_', ' ')} · {item['state']} · {item['observation']}")
        for event in review["events"]:
            paragraph(f"{event['category'].title()} event · {event['status']}"
                      + (f" · {event['active_seconds']} measured active seconds"
                         if event["active_seconds"] is not None else " · Timing unavailable"))
        for event in review.get("system_unavailable_events", []):
            paragraph(f"System-unavailable opportunity · {event['reason'] or event['status']} · No student failure recorded")
    section("Final evidence synthesis")
    for key in sorted(synthesis):
        value = synthesis[key]
        paragraph(key.replace("_", " ").title(), detail_heading)
        if value is None:
            paragraph("Unavailable")
        elif key == "concerns" and not value:
            paragraph("No grounded concern was recorded in the synthesis.")
        for item in value if isinstance(value, list) else [value] if value else []:
            prefix = item.get("state") or item.get("priority")
            paragraph((prefix.title() + " · " if prefix else "") + present_behavioural_narrative(item["text"]))
            if item.get("success_check"):
                paragraph("Success check · " + item["success_check"])
            paragraph("Evidence · " + ", ".join(evidence_label(ref) for ref in item["evidence_refs"]))
    section("Methodology and limitations")
    paragraph("Sprint 4 cumulative assessments supply final scores. The separate theoretical baseline, defence, "
              "workplace and practical measures have no combined score. Static inspection does not establish "
              "runtime behaviour, authorship, assistance, actual hours or employment readiness.")
    if data.get("workplace_methodology"):
        paragraph("Workplace collaboration concerns interactions within the simulated workplace. The report uses the recorded "
                  "canonical workplace assessments and does not infer human teamwork or executed technical tests.")
    section("Appendix · Accepted tasks and written defence")
    for task in data["tasks"]:
        section(task["title"])
        if task.get("objective"):
            paragraph(task["objective"])
        for artifact in task.get("artifacts", []):
            paragraph(f"Accepted deliverable · {artifact['path']}")
        paragraph(f"Initial {score(task['initial_correctness'])} · First accepted {score(task['first_accepted'])} · "
                  f"Final accepted {score(task['accepted_correctness'])} · {task['submission_attempts']} evaluated submissions · "
                  f"{task['attempts']} scored attempts · {task['revisions']} meaningful revisions")
        if task.get("timing"):
            item = task["timing"]
            paragraph(f"Time to mandatory acceptance · {item['actionable_seconds'] / 3600:.2f} actionable hours · "
                      + item["observation"].replace("_", " "))
        for item in task["finding"].get("feedback", []):
            paragraph(item)
        for item in task["finding"].get("findings", []):
            paragraph(f"{item.get('status', '')} · {item.get('explanation', '')}")
    for review in data["reviews"]:
        section(f"Sprint {review['sprint']} defence")
        for index, item in enumerate(review["defence"], 1):
            paragraph(f"Question {index} · {item['question']}", detail_heading)
            paragraph(item["answer"] or "Unanswered")
            paragraph(f"{item['evaluation']['status']} · {item['evaluation']['feedback']}")
    appendix = []
    for ref in sorted(data["reference_index"]):
        entry = data["reference_index"][ref]
        if entry.get("canonical_fact"):
            from app.services.internship_behavioural_facts import render_fact
            appendix.append(Paragraph(escape(present_behavioural_narrative(render_fact(entry["canonical_fact"], limit=1000))), body))
            continue
        summary = entry["summary"]
        text = f"{evidence_label(ref)} · " + (" ".join(summary) if isinstance(summary, list) else summary)
        if entry.get("behaviour"):
            behaviour = entry["behaviour"]
            if entry.get("canonical_review_ref"):
                text += " · Linked to the canonical sprint review"
            text += f" · {behaviour.get('basis', '')} · {behaviour.get('polarity', '')}"
            if behaviour.get("excerpt"):
                text += " · Student evidence: " + behaviour["excerpt"]
        appendix.append(Paragraph(escape(text), body))
    if appendix:
        section("Virtual workplace agent and learning evidence")
        if len(appendix) % 2:
            appendix.append("")
        grid = LongTable(list(zip(appendix[::2], appendix[1::2])), colWidths=(247, 247))
        grid.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"),
                                  ("ROWBACKGROUNDS", (0, 0), (-1, -1), [colors.white, colors.HexColor("#F3F6F9")])]))
        story.append(grid)

    def footer(canvas, document):
        canvas.setFillColor(INK)
        canvas.setFont("Helvetica", 8)
        canvas.drawString(47, 26, "Simulated internship assessment")
        canvas.drawRightString(A4[0] - 47, 26, f"Page {document.page}")

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()

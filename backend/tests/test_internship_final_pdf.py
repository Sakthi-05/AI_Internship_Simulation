"""Focused regression checks for the compact performance PDF."""

from datetime import datetime, timezone
import re
from uuid import UUID

import pytest

from app.services.internship_final_pdf import TRACKS, render_pdf, synthesis_entries


def test_synthesis_selects_up_to_three_distinct_grounded_statements():
    statements = [
        {"text": "No citation"},
        {"text": "Verify the boundary.", "evidence_refs": ["technical:1:1"]},
        {"text": "VERIFY THE BOUNDARY!", "evidence_refs": ["technical:1:2"]},
        {"text": "Compare the fixture.", "evidence_refs": ["technical:1:3"], "success_check": "Record both results."},
        {"text": "Check the setup.", "evidence_refs": ["technical:1:4"]},
        {"text": "Check the handoff.", "evidence_refs": ["technical:1:5"]},
    ]
    assert synthesis_entries(statements, require_evidence=True) == [
        ("Verify the boundary.", ""),
        ("Compare the fixture.", "Record both results."),
        ("Check the setup.", ""),
    ]


@pytest.mark.parametrize("role", TRACKS)
def test_performance_pdf_five_pages_with_long_labels_and_missing_scores(role):
    skills = [f"skill-{index}" for index in range(12)]
    workplace = ["communication", "collaboration", "adaptability", "professional_judgment", "time_management"]
    data = {
        "student": {"name": "Synthetic student"},
        "title": "Campus service project",
        "role": role,
        "baseline": {"weighted_percentage": 77.7778},
        "initial_difficulty": "BEGINNER",
        "stack": [{"technology_id": "javascript", "technology_label": "JavaScript"}],
        "skills": skills,
        "workplace_dimensions": workplace,
        "competency_labels": {
            key: f"{index + 1}. Reproducible asynchronous implementation, accessibility and validation under constrained conditions"
            for index, key in enumerate(skills)
        },
        "tasks": [
            {"title": f"Verify boundary and integration behaviour for task {index + 1}",
             "sprint": index // 5 + 1, "initial_correctness": None if index == 0 else 0 if index == 1 else 65,
             "accepted_correctness": 90, "difficulty": "ADVANCED" if index > 4 else "INTERMEDIATE", "revisions": 1}
            for index in range(20)
        ],
        "reviews": [
            {"sprint": number, "review_performance": None if number == 1 else 0 if number == 2 else 75,
             "defence": [{"answer": "Saved"}], "satisfaction": {"category": "Neutral"}, "coverage": {}}
            for number in range(1, 5)
        ],
        "final_competencies": [{"id": key, "score": (None, 0, 91)[index % 3]}
                              for index, key in enumerate(skills + workplace)],
    }
    synthesis = {"strengths": [{"text": "Strong validation evidence.", "evidence_refs": ["technical:1:1"]}],
                 "concerns": [], "recommendations": [{"text": "Add one boundary case.",
                 "success_check": "Record the expected outcome.", "evidence_refs": ["technical:1:1"]}]}
    args = UUID(int=1), 1, datetime(2026, 1, 1, tzinfo=timezone.utc), data, synthesis
    pdf = render_pdf(*args)
    assert pdf.startswith(b"%PDF-")
    assert len(re.findall(rb"/Type /Page\b", pdf)) == 5
    assert pdf == render_pdf(*args)

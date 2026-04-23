"""L5 citation_guard · 学术幻觉必须变模板错误（ENGINEERING.md P3）"""

from __future__ import annotations

from pathlib import Path

import pytest

from pet_health_radar.l5_report.citation_guard import (
    GuardedRenderer,
    UnresolvedCitation,
)

TEMPLATES_DIR = Path(__file__).parent.parent / "src" / "pet_health_radar" / "l5_report" / "templates"


def _renderer(dois=None, repos=None):
    return GuardedRenderer(
        TEMPLATES_DIR,
        known_dois=dois or {},
        known_repos=repos or {},
    )


def _minimal_direction():
    return {
        "name": "test",
        "species": ["cat"],
        "form_factor": "litterbox",
        "core_signals": ["x"],
        "disease_display": "CKD",
        "disease_code": "—",
        "senior_prevalence": 0.3,
        "early_detection_months": 6,
        "sensing_maturity_label": "量产",
        "sensing_maturity_score": 8.0,
        "consumer_analogs": ["Petkit"],
        "form_factor_rationale": "ok",
        "tech_barrier": "—",
        "user_barrier": "—",
        "business_barrier": "—",
        "approaches": [],
        "timeline_now": True,
        "timeline_1_2y": False,
        "timeline_3_5y": False,
        "composite": 7.0,
        "evidence_score": 7.0,
        "code_score": 7.0,
        "product_score": 7.0,
        "top_evidence_factor": "journal_tier",
        "top_code_factor": "star_growth_90d",
        "top_product_factor": "sensing_maturity",
    }


def test_render_ok_when_no_citations():
    r = _renderer()
    out = r.render("direction_brief.j2", direction=_minimal_direction())
    assert "test" in out
    assert "UNRESOLVED" not in out


def test_render_raises_on_unknown_doi():
    r = _renderer()  # 没注册任何 DOI
    direction = _minimal_direction()
    direction["approaches"] = [
        {"title": "P", "top_paper_doi": "10.9999/fake", "description": "d", "top_repo": None}
    ]
    with pytest.raises(UnresolvedCitation):
        r.render("direction_brief.j2", direction=direction)


def test_render_ok_with_known_doi():
    r = _renderer(dois={"10.1111/jvim.1234": "Smith 2024"})
    direction = _minimal_direction()
    direction["approaches"] = [
        {
            "title": "Paper",
            "top_paper_doi": "10.1111/jvim.1234",
            "description": "d",
            "top_repo": None,
        }
    ]
    out = r.render("direction_brief.j2", direction=direction)
    assert "Smith 2024" in out
    assert "UNRESOLVED" not in out


def test_unknown_repo_also_raises():
    r = _renderer(dois={"10.1/a": "Doe 2024"})
    direction = _minimal_direction()
    direction["approaches"] = [
        {
            "title": "P",
            "top_paper_doi": "10.1/a",
            "description": "d",
            "top_repo": "nonexistent/repo",
        }
    ]
    with pytest.raises(UnresolvedCitation):
        r.render("direction_brief.j2", direction=direction)

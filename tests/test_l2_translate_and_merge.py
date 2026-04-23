"""L2 · translate 和 merger 的纯函数单测"""

from __future__ import annotations

from datetime import datetime, timezone

from pet_health_radar.l0_ingest.store import Paper
from pet_health_radar.l1_intent.schema import ConditionSpec, QuerySchema
from pet_health_radar.l2_evidence.merger import dedupe_papers
from pet_health_radar.l2_evidence.translate import (
    query_to_arxiv,
    query_to_pubmed,
    query_to_semantic_query,
)


def _q():
    return QuerySchema(
        species=["cat"],
        condition=ConditionSpec(
            primary="chronic_kidney_disease",
            mesh_terms=["Cats", "Kidney Diseases", "Monitoring, Physiologic"],
        ),
        monitoring_mode=["non_invasive", "home_setting"],
        time_window=(2020, 2026),
        raw_query="test",
    )


def test_query_to_pubmed_includes_mesh_and_date():
    s = query_to_pubmed(_q())
    assert '"Cats"[Mesh]' in s
    assert '"Kidney Diseases"[Mesh]' in s
    assert '"2020"[PDAT] : "2026"[PDAT]' in s
    assert "noninvasive" in s


def test_query_to_semantic_and_arxiv_nonempty():
    q = _q()
    assert "feline" in query_to_semantic_query(q)
    assert "cat" in query_to_arxiv(q) or "feline" in query_to_arxiv(q)


def _mk(title, doi=None, year=2024, arxiv_id=None, source="test"):
    return Paper(
        doi=doi,
        arxiv_id=arxiv_id,
        title=title,
        title_norm="".join(c.lower() for c in title if c.isalnum()),
        first_author_surname="Doe",
        year=year,
        journal="X",
        source_names=[source],
        ingested_at=datetime.now(timezone.utc),
    )


def test_dedupe_by_doi_keeps_one():
    a = _mk("Hello World", doi="10.1/aaa", source="pubmed")
    b = _mk("HELLO WORLD!", doi="10.1/aaa", source="arxiv")  # 大小写、标点不同
    out = dedupe_papers([a, b])
    assert len(out) == 1
    assert set(out[0].source_names) >= {"pubmed", "arxiv"}


def test_dedupe_by_title_tuple_when_no_doi():
    a = _mk("Feline CKD Study", year=2024)
    b = _mk("Feline CKD Study", year=2024, arxiv_id="2401.99999")
    out = dedupe_papers([a, b])
    assert len(out) == 1
    assert out[0].arxiv_id == "2401.99999"


def test_dedupe_keeps_distinct():
    a = _mk("Paper A", doi="10.1/a")
    b = _mk("Paper B", doi="10.1/b")
    out = dedupe_papers([a, b])
    assert len(out) == 2

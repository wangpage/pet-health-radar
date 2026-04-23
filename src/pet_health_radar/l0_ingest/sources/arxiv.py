"""arXiv 采集 · L2 最新 AI 方法源

SOURCES.md §一 · 3。官方 Atom API，3 秒 1 次。
用 arxiv.py 包装而非手写 XML，确保 throttling 合规。
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

import arxiv
from sqlmodel import Session, select

from ..store import IngestState, Paper, engine

log = logging.getLogger(__name__)

# 抓取 scope：动物行为/影像/生理的 AI 方法
DEFAULT_QUERIES = [
    '(cat OR feline OR canine OR animal) AND (abs:monitoring OR abs:classification)',
    'cat:cs.CV AND (abs:feline OR abs:cat OR abs:animal-behavior)',
    'cat:q-bio.QM AND (abs:cat OR abs:veterinary)',
]


def _norm_title(title: str) -> str:
    return "".join(c.lower() for c in title if c.isalnum())


def _to_paper(result: arxiv.Result) -> Paper:
    first_author = result.authors[0].name.split()[-1] if result.authors else ""
    return Paper(
        doi=(result.doi or "").lower() or None,
        arxiv_id=result.get_short_id(),
        title=result.title.strip(),
        title_norm=_norm_title(result.title),
        abstract=result.summary.strip(),
        first_author_surname=first_author,
        year=result.published.year if result.published else 0,
        journal="arXiv preprint",
        mesh_terms=[],
        species_tags=_infer_species(result.title + " " + result.summary),
        source_names=["arxiv"],
        ingested_at=datetime.now(timezone.utc),
        raw_source_url=result.entry_id,
    )


def _infer_species(text: str) -> list[str]:
    low = text.lower()
    tags = []
    if "feline" in low or "cats" in low or " cat " in low:
        tags.append("cat")
    if "canine" in low or "dogs" in low:
        tags.append("dog")
    return tags


def ingest(limit_per_query: int = 100) -> int:
    count = 0
    search_client = arxiv.Client(page_size=50, delay_seconds=3.0, num_retries=3)

    with Session(engine()) as sess:
        for q in DEFAULT_QUERIES:
            search = arxiv.Search(
                query=q,
                max_results=limit_per_query,
                sort_by=arxiv.SortCriterion.SubmittedDate,
                sort_order=arxiv.SortOrder.Descending,
            )
            for result in search_client.results(search):
                paper = _to_paper(result)
                sess.merge(paper)
                count += 1

        state = sess.exec(
            select(IngestState).where(IngestState.source_name == "arxiv")
        ).first() or IngestState(source_name="arxiv")
        state.last_run_at = datetime.now(timezone.utc)
        state.items_last_run = count
        sess.merge(state)
        sess.commit()

    log.info("arXiv ingest done: %d papers", count)
    return count

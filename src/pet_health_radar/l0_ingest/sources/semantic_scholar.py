"""Semantic Scholar 语义补盲 + citation graph

SOURCES.md §一 · 2。免费 100 req/5min；有 key 1 req/s。
MVP 定位：不作为主力，只在 L2 查询命中不足时按需调用，结果反哺本地库。
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from sqlmodel import Session

from ...config import settings
from ...http_client import client, get_json
from ..store import Paper, engine

log = logging.getLogger(__name__)

BASE = "https://api.semanticscholar.org/graph/v1"
FIELDS = "paperId,externalIds,title,abstract,year,venue,citationCount,tldr,openAccessPdf"


def _headers() -> dict[str, str]:
    h = {"User-Agent": "pet-health-radar/0.1"}
    if settings.semantic_scholar_key:
        h["x-api-key"] = settings.semantic_scholar_key
    return h


def _norm_title(title: str) -> str:
    return "".join(c.lower() for c in title if c.isalnum())


def _to_paper(item: dict[str, Any]) -> Paper:
    ext = item.get("externalIds") or {}
    doi = (ext.get("DOI") or "").lower() or None
    arxiv_id = ext.get("ArXiv")
    pmid = ext.get("PubMed")
    tldr = (item.get("tldr") or {}).get("text")
    return Paper(
        doi=doi,
        arxiv_id=arxiv_id,
        pubmed_id=pmid,
        title=(item.get("title") or "").strip(),
        title_norm=_norm_title(item.get("title") or ""),
        abstract=(item.get("abstract") or "").strip(),
        year=item.get("year") or 0,
        journal=(item.get("venue") or "").strip(),
        citations=item.get("citationCount") or 0,
        semantic_tldr=tldr,
        source_names=["semantic_scholar"],
        ingested_at=datetime.now(timezone.utc),
        raw_source_url=f"https://www.semanticscholar.org/paper/{item.get('paperId')}"
        if item.get("paperId")
        else None,
    )


def search(query: str, limit: int = 100) -> int:
    """按自然语言搜 → 归一化入库。L2 补盲用。"""
    count = 0
    with client("semantic_scholar", headers=_headers()) as c:
        data = get_json(
            c,
            f"{BASE}/paper/search",
            params={"query": query, "limit": limit, "fields": FIELDS},
        )
        with Session(engine()) as sess:
            for item in data.get("data", []):
                sess.merge(_to_paper(item))
                count += 1
            sess.commit()

    log.info("Semantic Scholar search '%s' → %d papers", query[:30], count)
    return count


def ingest(queries: list[str] | None = None) -> int:
    queries = queries or [
        "cat chronic kidney disease home monitoring",
        "feline obesity smart feeder",
        "cat behavior camera computer vision",
    ]
    total = 0
    for q in queries:
        total += search(q)
    return total

"""L2 本地库检索 · SQLite FTS5 + 结构化过滤

ARCHITECTURE.md §1.5 invariant：只读本地库。
"""

from __future__ import annotations

import logging
import re
from typing import Optional

from sqlalchemy import or_
from sqlmodel import Session, select

from ..l0_ingest.store import Paper, engine
from ..l1_intent.schema import QuerySchema
from .merger import dedupe_papers

log = logging.getLogger(__name__)

_STOP = {"the", "and", "of", "in", "a", "an", "for", "to", "on", "by"}


def _keywords(term: str) -> list[str]:
    """把 MeSH term 拆成可用于 ilike 的小写关键词。"""
    words = [w.lower() for w in re.split(r"[^\w]+", term) if w]
    # 去停用词 + 英文复数简化（Diseases → disease）
    out = []
    for w in words:
        if w in _STOP or len(w) <= 2:
            continue
        if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.append(w)
    return out


def query_papers(
    q: QuerySchema,
    limit: int = 20,
    min_year: Optional[int] = None,
    max_year: Optional[int] = None,
) -> list[Paper]:
    """按 QuerySchema 从本地库检索论文，返回去重后 Top-N。

    MVP 先用 LIKE + mesh_terms 匹配；后续可升级到 SQLite FTS5 虚表。
    """
    lo, hi = q.time_window
    min_year = min_year or lo
    max_year = max_year or hi

    with Session(engine()) as sess:
        stmt = select(Paper).where(Paper.year >= min_year, Paper.year <= max_year)

        species_terms = []
        if "cat" in q.species:
            species_terms.append("cat")
        if "dog" in q.species:
            species_terms.append("dog")

        if q.condition.mesh_terms:
            # 把 MeSH term 拆成小写单词，处理复数/标点差异（"Kidney Diseases" → "kidney", "disease"）
            keywords: list[str] = []
            for m in q.condition.mesh_terms:
                keywords.extend(_keywords(m))
            keywords = list(dict.fromkeys(keywords))  # 去重保序
            if keywords:
                clauses = [
                    Paper.title.ilike(f"%{kw}%") | Paper.abstract.ilike(f"%{kw}%")
                    for kw in keywords
                ]
                stmt = stmt.where(or_(*clauses))

        if species_terms:
            sp_clauses = [
                Paper.title.ilike(f"%{sp}%")
                | Paper.abstract.ilike(f"%{sp}%")
                | Paper.title.ilike(f"%{'feline' if sp == 'cat' else 'canine'}%")
                for sp in species_terms
            ]
            stmt = stmt.where(or_(*sp_clauses))

        rows = sess.exec(stmt).all()

    # 应用去重
    deduped = dedupe_papers(list(rows))

    # 简单排序：期刊 tier 加持 + citation 对数 + 新近度
    def _rank(p: Paper) -> float:
        from ..l4_rank.explain import simple_evidence_heuristic

        return simple_evidence_heuristic(p)

    deduped.sort(key=_rank, reverse=True)
    return deduped[:limit]

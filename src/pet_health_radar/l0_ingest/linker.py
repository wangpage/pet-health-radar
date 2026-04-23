"""Paper ↔ Repo 桥接 · 三路融合

ENGINEERING.md P5 Record Linkage。
MVP 纯规则；v2 引入 dedupe active learning。
"""

from __future__ import annotations

import logging

from sqlmodel import Session, select

from .sources import paperswithcode
from .store import Paper, Repo, engine

log = logging.getLogger(__name__)


def dedupe_papers() -> int:
    """对 papers 表做一次规则去重：DOI 为 key，无 DOI 用 (title_norm, author, year)。"""
    merged = 0
    with Session(engine()) as sess:
        # 无 DOI 的组：按 (title_norm, first_author_surname, year) 分桶
        all_no_doi = sess.exec(select(Paper).where(Paper.doi.is_(None))).all()  # type: ignore[union-attr]
        buckets: dict[tuple[str, str, int], list[Paper]] = {}
        for p in all_no_doi:
            k = (p.title_norm, p.first_author_surname, p.year)
            buckets.setdefault(k, []).append(p)

        for key, group in buckets.items():
            if len(group) <= 1:
                continue
            # 保留 arxiv_id/pubmed_id 信息最齐、source_names 最多的那一条
            keeper = max(
                group,
                key=lambda p: (
                    1 if p.arxiv_id else 0,
                    1 if p.pubmed_id else 0,
                    len(p.source_names),
                ),
            )
            for p in group:
                if p is keeper:
                    continue
                # 合并 source_names、abstract（取更长）
                keeper.source_names = list(set(keeper.source_names + p.source_names))
                if len(p.abstract) > len(keeper.abstract):
                    keeper.abstract = p.abstract
                sess.delete(p)
                merged += 1
            sess.merge(keeper)
        sess.commit()

    log.info("Paper dedup merged %d duplicate rows", merged)
    return merged


def link_repo_to_paper_by_doi() -> int:
    """扫 repos.description 里的 arxiv id 或 doi，回连到 papers。MVP 简化版。"""
    import re

    linked = 0
    doi_re = re.compile(r"\b10\.\d{4,}/[^\s]+\b", re.IGNORECASE)
    with Session(engine()) as sess:
        repos = sess.exec(
            select(Repo).where(Repo.linked_paper_doi.is_(None))  # type: ignore[union-attr]
        ).all()
        for r in repos:
            m = doi_re.search(r.description or "")
            if not m:
                continue
            doi = m.group(0).lower()
            hit = sess.exec(select(Paper).where(Paper.doi == doi)).first()
            if hit:
                r.linked_paper_doi = doi
                hit.has_code = True
                hit.code_url = f"https://github.com/{r.full_name}"
                sess.merge(r)
                sess.merge(hit)
                linked += 1
        sess.commit()
    return linked


def rebuild() -> dict[str, int]:
    """定期调用的聚合入口。Scheduler 每周一次。"""
    stats = {
        "pwc_links": paperswithcode.link_papers_to_repos(),
        "repo_desc_links": link_repo_to_paper_by_doi(),
        "deduped": dedupe_papers(),
    }
    log.info("Linker rebuild: %s", stats)
    return stats

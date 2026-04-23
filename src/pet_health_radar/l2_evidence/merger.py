"""论文去重 · DOI + (title_norm, author, year) 三元组

ARCHITECTURE.md §2 L2 · 去重规则。
linker.py 的 dedupe_papers 是写入侧的物理合并；本模块是读取侧的在线去重。
"""

from __future__ import annotations

from ..l0_ingest.store import Paper


def dedupe_papers(papers: list[Paper]) -> list[Paper]:
    """返回去重后列表，保留信息最齐的那条。"""
    seen_doi: dict[str, Paper] = {}
    seen_tup: dict[tuple[str, str, int], Paper] = {}
    out: list[Paper] = []
    for p in papers:
        if p.doi:
            if p.doi in seen_doi:
                _merge_into(seen_doi[p.doi], p)
                continue
            seen_doi[p.doi] = p
            out.append(p)
            continue
        key = (p.title_norm, p.first_author_surname, p.year)
        if key in seen_tup:
            _merge_into(seen_tup[key], p)
            continue
        seen_tup[key] = p
        out.append(p)
    return out


def _merge_into(keeper: Paper, other: Paper) -> None:
    """把 other 的非空字段补进 keeper；用于"多路检索命中同篇"。"""
    if not keeper.arxiv_id and other.arxiv_id:
        keeper.arxiv_id = other.arxiv_id
    if not keeper.pubmed_id and other.pubmed_id:
        keeper.pubmed_id = other.pubmed_id
    if not keeper.semantic_tldr and other.semantic_tldr:
        keeper.semantic_tldr = other.semantic_tldr
    if len(other.abstract) > len(keeper.abstract):
        keeper.abstract = other.abstract
    if not keeper.code_url and other.code_url:
        keeper.code_url = other.code_url
        keeper.has_code = True
    keeper.source_names = list({*keeper.source_names, *other.source_names})

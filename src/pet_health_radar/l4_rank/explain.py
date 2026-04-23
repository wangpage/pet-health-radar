"""轻量启发式：在 ground-truth / scoring/*.yaml 还没齐全时做兜底排序。

evaluator.py 是正式打分器；本模块只给 l2_evidence.query 做初排。
"""

from __future__ import annotations

from datetime import datetime

from ..l0_ingest.store import Paper


def simple_evidence_heuristic(p: Paper) -> float:
    """一个 0-10 的粗略分数，权重故意写死："""
    now_year = datetime.now().year
    recency = max(0.0, 10.0 - 2.0 * max(0, now_year - p.year))
    citations = min(10.0, (p.citations or 0) ** 0.5)
    has_abstract = 1.0 if p.abstract else 0.0
    return 0.4 * recency + 0.4 * citations + 0.2 * has_abstract * 10


def journal_tier_for(issn: str | None, name: str) -> int:
    """查 references/top_vet_journals.yaml 给 journal_tier。未命中返回 5."""
    import yaml

    from ..config import settings

    path = settings.references_dir / "top_vet_journals.yaml"
    try:
        entries = yaml.safe_load(path.read_text())
    except FileNotFoundError:
        return 5
    for e in entries or []:
        if issn and e.get("issn") == issn:
            return e.get("journal_tier", 5)
        if e.get("name", "").lower() in (name or "").lower():
            return e.get("journal_tier", 5)
    return 5

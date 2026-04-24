"""Paper 打分上下文 · 为 scoring/evidence_score.yaml 提供计算字段

evaluator._get_dotted 通过 subject["paper"].attr 访问这些字段。
传给 evaluate() 的 subject 形如 {"paper": PaperScoringContext(...)}.
"""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from ..l0_ingest.store import Paper
from .explain import journal_tier_for

_EVIDENCE_LEVEL_SCORES: dict[str, float] = {
    "meta_analysis": 10.0,
    "rct": 9.0,
    "cohort": 7.0,
    "case_series": 5.0,
    "review": 4.0,
    "opinion": 2.0,
}

# 关键词规则：按优先级从高到低，首个命中即用
_EVIDENCE_KEYWORDS: list[tuple[str, list[str]]] = [
    ("meta_analysis", [
        "meta-analysis", "meta analysis", "meta‐analysis",
        "systematic review", "pooled analysis", "cochrane review",
    ]),
    ("rct", [
        "randomized controlled trial", "randomised controlled trial",
        "randomized clinical trial", "randomised clinical trial",
        "placebo-controlled", "double-blind", "double blind",
        " rct ", "clinical trial registration",
    ]),
    ("cohort", [
        "cohort study", "longitudinal study", "prospective study",
        "retrospective study", "case-control study",
        "population-based study", "observational study",
        "epidemiologic study", "multicenter study",
    ]),
    ("case_series", [
        "case series", "case report", "case presentation",
        "case study", "clinical case",
    ]),
    ("review", [
        "review article", "literature review", "narrative review",
        "current review", "we review", "this review",
        "review of the literature",
    ]),
]


def _infer_evidence_level(title: str, abstract: str) -> str:
    """从 title + abstract 关键词推断 evidence_level。

    ingest 源均未填 evidence_level，用此函数在打分时动态推断。
    """
    text = (title + " " + abstract).lower()
    for level, keywords in _EVIDENCE_KEYWORDS:
        if any(kw in text for kw in keywords):
            return level
    return "opinion"  # 无匹配时的保守默认


class PaperScoringContext:
    """Paper 包装器，提供 evidence_score.yaml 所有 extractor 字段。"""

    def __init__(self, paper: Paper, query_mesh_terms: list[str] | None = None):
        self._paper = paper
        self._query_mesh = {t.lower() for t in (query_mesh_terms or [])}

    @property
    def doi(self) -> Optional[str]:
        return self._paper.doi

    @property
    def title(self) -> str:
        return self._paper.title

    @property
    def is_retracted(self) -> bool:
        return False  # MVP: 无撤稿追踪数据源

    # ── 计算字段（evidence_score.yaml extractor 对应） ──────────────────────

    @property
    def journal_tier(self) -> float:
        return float(journal_tier_for(self._paper.journal_issn, self._paper.journal))

    @property
    def evidence_level_score(self) -> float:
        level = self._paper.evidence_level or _infer_evidence_level(
            self._paper.title, self._paper.abstract
        )
        return _EVIDENCE_LEVEL_SCORES.get(level, 3.0)

    @property
    def citations_per_year(self) -> float:
        now = datetime.now().year
        years = max(1, now - (self._paper.year or now) + 1)
        return (self._paper.citations or 0) / years

    @property
    def years_since_pub(self) -> float:
        return float(datetime.now().year - (self._paper.year or datetime.now().year))

    @property
    def mesh_jaccard_with_query(self) -> float:
        if not self._query_mesh:
            return 0.5  # query 无 MeSH → 中性分
        paper_mesh = {t.lower() for t in (self._paper.mesh_terms or [])}
        if not paper_mesh:
            return 0.0
        return len(paper_mesh & self._query_mesh) / len(paper_mesh | self._query_mesh)


def score_paper(
    paper: Paper, query_mesh_terms: list[str], spec_path
) -> tuple[float, list]:
    """对单篇论文求 evidence_score，返回 (score, breakdown)。"""
    from .evaluator import evaluate

    ctx = PaperScoringContext(paper, query_mesh_terms)
    return evaluate(spec_path, {"paper": ctx})

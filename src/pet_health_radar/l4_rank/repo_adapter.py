"""Repo 打分上下文 · 为 scoring/code_score.yaml 提供计算字段

evaluator._get_dotted 通过 subject["repo"].attr 访问这些字段。
传给 evaluate() 的 subject 形如 {"repo": RepoScoringContext(...)}.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from ..l0_ingest.store import Repo
from ..l3_code.github_health import license_score as _license_score


class RepoScoringContext:
    """Repo 包装器，提供 code_score.yaml 所有 extractor 字段。"""

    def __init__(self, repo: Repo):
        self._repo = repo

    # ── 直传字段 ─────────────────────────────────────────────────────────────

    @property
    def stars_last_90d(self) -> int:
        return self._repo.stars_last_90d

    @property
    def commit_count_90d(self) -> int:
        return self._repo.commit_count_90d

    @property
    def has_pretrained(self) -> bool:
        return self._repo.has_pretrained

    @property
    def has_demo(self) -> bool:
        return self._repo.has_demo

    # ── 计算字段（code_score.yaml extractor + hard_penalty 对应） ────────────

    @property
    def issue_close_rate_90d(self) -> float:
        """closed_90d / (open_issues + 1)，结果 0-1。"""
        return self._repo.closed_issues_90d / max(1, self._repo.open_issues + 1)

    @property
    def license_score(self) -> int:
        return _license_score(self._repo.license)

    @property
    def non_author_contributors(self) -> int:
        """贡献者总数减去论文第一作者（保守假设 -1），bus factor 代理。"""
        return max(0, (self._repo.contributor_count or 0) - 1)

    @property
    def last_commit_days_ago(self) -> int:
        """hard_penalty: > 730 → star_growth × 0.3"""
        if not self._repo.last_commit_at:
            return 9999
        lc = self._repo.last_commit_at
        if lc.tzinfo is None:
            lc = lc.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - lc).days


def score_repo(repo: Repo, spec_path) -> tuple[float, list]:
    """对单个 repo 求 code_score，返回 (score, breakdown)。"""
    from .evaluator import evaluate

    ctx = RepoScoringContext(repo)
    return evaluate(spec_path, {"repo": ctx})

"""GitHub repo 健康度深度抽取

借鉴 augur / OSSInsight 的 metric-as-SQL 模式 (ENGINEERING.md P4)。
MVP 直接调 GitHub API 算出来，v2 改走本地 events 表做时间序列。
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from ..config import settings
from ..http_client import client, get_json
from ..l0_ingest.store import Repo

log = logging.getLogger(__name__)


def _headers() -> dict[str, str]:
    h = {"Accept": "application/vnd.github+json", "User-Agent": "pet-health-radar"}
    if settings.github_token:
        h["Authorization"] = f"Bearer {settings.github_token}"
    return h


def _iso(days_ago: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


def extract_health_metrics(repo: Repo) -> Repo:
    """对一个 Repo 对象补齐 90 天健康度字段。原地修改并返回。"""
    owner, name = repo.full_name.split("/", 1)
    cutoff = _iso(90)

    with client("github", headers=_headers()) as c:
        # 90 天 commit 数
        commits = get_json(
            c,
            f"https://api.github.com/repos/{owner}/{name}/commits",
            params={"since": cutoff, "per_page": 100},
        )
        repo.commit_count_90d = len(commits) if isinstance(commits, list) else 0

        # 90 天 issue 关闭数
        issues_closed = get_json(
            c,
            f"https://api.github.com/repos/{owner}/{name}/issues",
            params={"state": "closed", "since": cutoff, "per_page": 100},
        )
        repo.closed_issues_90d = (
            sum(1 for i in issues_closed if "pull_request" not in i)
            if isinstance(issues_closed, list)
            else 0
        )

        # stars_last_90d：通过 Events API 统计 WatchEvent（= starring）
        # GitHub Events 最多返回 300 条（3 页），对小众 repo 足够
        star_count = 0
        for page in range(1, 4):
            events = get_json(
                c,
                f"https://api.github.com/repos/{owner}/{name}/events",
                params={"per_page": 100, "page": page},
            )
            if not isinstance(events, list) or not events:
                break
            for ev in events:
                if ev.get("type") == "WatchEvent":
                    ev_time = ev.get("created_at", "")
                    if ev_time >= cutoff:
                        star_count += 1
            # 最后一条早于截止日，后续页无需再看
            if events and events[-1].get("created_at", "") < cutoff:
                break
        repo.stars_last_90d = star_count

        # Releases / pretrained heuristic
        releases = get_json(
            c,
            f"https://api.github.com/repos/{owner}/{name}/releases",
            params={"per_page": 5},
        )
        if isinstance(releases, list) and releases:
            repo.has_pretrained = any(
                any(
                    "model" in (a.get("name") or "").lower()
                    or "weight" in (a.get("name") or "").lower()
                    for a in (r.get("assets") or [])
                )
                for r in releases
            )

        # contributor count
        contributors = get_json(
            c,
            f"https://api.github.com/repos/{owner}/{name}/contributors",
            params={"per_page": 100, "anon": "false"},
        )
        if isinstance(contributors, list):
            repo.contributor_count = len(contributors)

    return repo


def license_score(license_key: str | None) -> int:
    """SOURCES.md code_score 里 license_openness 因子。"""
    if not license_key:
        return 0
    mapping = {
        "MIT": 10,
        "Apache-2.0": 10,
        "BSD-2-Clause": 9,
        "BSD-3-Clause": 9,
        "MPL-2.0": 8,
        "LGPL-3.0": 7,
        "GPL-3.0": 6,
        "AGPL-3.0": 4,
    }
    return mapping.get(license_key, 3)

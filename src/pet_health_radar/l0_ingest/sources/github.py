"""GitHub REST + GraphQL 采集 · L3 仓库主引擎

SOURCES.md §三 · 1。auth 后 5000 req/h。
抽取 ARCHITECTURE.md §2 L3 要求的所有字段。健康度深度抽取归给 l3_code/github_health.py。
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlmodel import Session

from ...config import settings
from ...http_client import client, get_json
from ..store import Repo, engine

log = logging.getLogger(__name__)

API = "https://api.github.com"


def _headers() -> dict[str, str]:
    h = {"Accept": "application/vnd.github+json", "User-Agent": "pet-health-radar"}
    if settings.github_token:
        h["Authorization"] = f"Bearer {settings.github_token}"
    return h


def _to_repo(item: dict[str, Any]) -> Repo:
    return Repo(
        full_name=item["full_name"],
        description=item.get("description") or "",
        language=item.get("language"),
        license=(item.get("license") or {}).get("spdx_id"),
        stars=item.get("stargazers_count", 0),
        forks=item.get("forks_count", 0),
        open_issues=item.get("open_issues_count", 0),
        last_commit_at=_parse_dt(item.get("pushed_at")),
        created_at=_parse_dt(item.get("created_at")),
        source_names=["github"],
        ingested_at=datetime.now(timezone.utc),
    )


def _parse_dt(s: str | None) -> datetime | None:
    if not s:
        return None
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def search(query: str, limit: int = 100) -> list[dict[str, Any]]:
    """GitHub search code/repo API。每分钟 30 req，注意频率。"""
    results: list[dict[str, Any]] = []
    page = 1
    while len(results) < limit:
        with client("github", headers=_headers()) as c:
            data = get_json(
                c,
                f"{API}/search/repositories",
                params={
                    "q": query,
                    "sort": "stars",
                    "order": "desc",
                    "per_page": min(100, limit - len(results)),
                    "page": page,
                },
            )
        items = data.get("items", [])
        if not items:
            break
        results.extend(items)
        page += 1
    return results[:limit]


def ingest() -> int:
    """按主题关键词搜索宠物/兽医相关仓库（全物种）。"""
    pushed_since = (datetime.now(timezone.utc) - timedelta(days=730)).strftime("%Y-%m-%d")
    queries = [
        # 通用宠物健康
        f"pet-health OR pet-monitoring OR companion-animal language:python stars:>20 pushed:>{pushed_since}",
        f"veterinary OR animal-health language:python stars:>30 pushed:>{pushed_since}",
        # 猫/犬
        f"feline OR cat-health OR canine OR dog-health stars:>20 pushed:>{pushed_since}",
        # 小型/异域宠物
        f"rabbit-health OR avian OR bird-health OR exotic-pet stars:>10 pushed:>{pushed_since}",
        # AI/ML 方向
        f"animal-behavior OR pet-ai OR wildlife-monitoring stars:>30 pushed:>{pushed_since}",
        f"pytorch OR tensorflow veterinary OR pet language:python stars:>10 pushed:>{pushed_since}",
    ]
    count = 0
    with Session(engine()) as sess:
        for q in queries:
            for item in search(q, limit=50):
                sess.merge(_to_repo(item))
                count += 1
        sess.commit()

    log.info("GitHub ingest done: %d repos", count)
    return count

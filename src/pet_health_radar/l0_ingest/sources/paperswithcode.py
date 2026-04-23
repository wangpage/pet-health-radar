"""Papers with Code · L2→L3 桥接核心

SOURCES.md §一 · 4 + §三 · 2。无配额上限（宽松），开放 API。
每个 paper 可能对应 0..N 个 repo，我们取最 star 高者；linker 阶段再做 dedupe。
"""

from __future__ import annotations

import logging
from typing import Any

from sqlmodel import Session

from ...http_client import client, get_json
from ..store import Paper, Repo, engine

log = logging.getLogger(__name__)

BASE = "https://paperswithcode.com/api/v1"


def _norm_title(title: str) -> str:
    return "".join(c.lower() for c in title if c.isalnum())


def _pick_top_repo(results: list[dict[str, Any]]) -> dict[str, Any] | None:
    if not results:
        return None
    return max(results, key=lambda r: r.get("repository", {}).get("stars", 0))


def search_by_title(title: str, limit: int = 10) -> list[dict[str, Any]]:
    with client("paperswithcode") as c:
        data = get_json(c, f"{BASE}/papers/", params={"q": title, "items_per_page": limit})
    return data.get("results", [])


def fetch_repos_for(paper_id: str) -> list[dict[str, Any]]:
    with client("paperswithcode") as c:
        data = get_json(c, f"{BASE}/papers/{paper_id}/repositories/")
    return data.get("results", [])


def link_papers_to_repos(titles_limit: int = 200) -> int:
    """对本地库里 has_code=False 且有 title 的 Paper，尝试在 PWC 找对应 repo。"""
    from sqlmodel import select

    linked = 0
    with Session(engine()) as sess:
        candidates = sess.exec(
            select(Paper).where(Paper.has_code == False).limit(titles_limit)  # noqa: E712
        ).all()
        for paper in candidates:
            hits = search_by_title(paper.title, limit=3)
            for hit in hits:
                if _norm_title(hit.get("title", "")) != paper.title_norm:
                    continue
                repos = fetch_repos_for(hit["id"])
                top = _pick_top_repo(repos)
                if top:
                    full_name = top["repository"]["url"].rstrip("/").split("github.com/")[-1]
                    paper.has_code = True
                    paper.code_url = top["repository"]["url"]
                    sess.merge(
                        Repo(
                            full_name=full_name,
                            linked_paper_doi=paper.doi,
                            stars=top["repository"].get("stars", 0),
                            description=top["repository"].get("description") or "",
                            source_names=["paperswithcode"],
                        )
                    )
                    sess.merge(paper)
                    linked += 1
                    break
        sess.commit()

    log.info("PWC paper↔repo linker: %d new links", linked)
    return linked


def ingest() -> int:
    return link_papers_to_repos()

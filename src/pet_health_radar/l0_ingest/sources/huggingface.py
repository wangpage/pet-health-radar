"""HuggingFace Hub · L3 模型与 Space 发现

SOURCES.md §三 · 3。免费 API，无配额上限。
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from sqlmodel import Session

from ...config import settings
from ...http_client import client, get_json
from ..store import Repo, engine

log = logging.getLogger(__name__)

API = "https://huggingface.co/api"


def _headers() -> dict[str, str]:
    h = {"User-Agent": "pet-health-radar"}
    if settings.hf_token:
        h["Authorization"] = f"Bearer {settings.hf_token}"
    return h


def _to_repo(item: dict[str, Any], kind: str) -> Repo:
    full_name = f"huggingface.co/{kind}/{item.get('id')}"
    return Repo(
        full_name=full_name,
        description=item.get("description") or item.get("pipeline_tag") or "",
        language=None,
        stars=item.get("likes", 0),
        source_names=["huggingface"],
        has_pretrained=True if kind == "models" else False,
        has_demo=True if kind == "spaces" else False,
        ingested_at=datetime.now(timezone.utc),
    )


def search_models(query: str = "veterinary OR animal-health OR pet-health", limit: int = 100) -> list[dict[str, Any]]:
    with client("huggingface", headers=_headers()) as c:
        return get_json(
            c,
            f"{API}/models",
            params={
                "search": query,
                "sort": "downloads",
                "direction": "-1",
                "limit": limit,
            },
        )


def search_spaces(query: str = "pet OR veterinary OR animal-health OR wildlife", limit: int = 50) -> list[dict[str, Any]]:
    with client("huggingface", headers=_headers()) as c:
        return get_json(
            c,
            f"{API}/spaces",
            params={"search": query, "sort": "likes", "direction": "-1", "limit": limit},
        )


def ingest() -> int:
    count = 0
    with Session(engine()) as sess:
        for m in search_models():
            sess.merge(_to_repo(m, "models"))
            count += 1
        for s in search_spaces():
            sess.merge(_to_repo(s, "spaces"))
            count += 1
        sess.commit()
    log.info("HuggingFace ingest done: %d entries", count)
    return count

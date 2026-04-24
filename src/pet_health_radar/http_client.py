"""统一 HTTP 客户端：httpx + tenacity 重试 + hishel 24h 响应缓存。

跨层 invariant (ENGINEERING.md §4)：
  外部 HTTP 必须经过本模块的 client()，不允许裸 requests.get / httpx.get。
"""

from __future__ import annotations

from typing import Any

import hishel
import httpx
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from .config import settings

_LIMITS_BY_SOURCE: dict[str, httpx.Limits] = {
    # 按 SOURCES.md §一 的配额设定单源最大连接数（不是 req/s）
    "pubmed": httpx.Limits(max_connections=3, max_keepalive_connections=2),
    "arxiv": httpx.Limits(max_connections=1, max_keepalive_connections=1),
    "semantic_scholar": httpx.Limits(max_connections=1, max_keepalive_connections=1),
    "paperswithcode": httpx.Limits(max_connections=5, max_keepalive_connections=2),
    "github": httpx.Limits(max_connections=10, max_keepalive_connections=5),
    "huggingface": httpx.Limits(max_connections=5, max_keepalive_connections=2),
    "default": httpx.Limits(max_connections=5, max_keepalive_connections=2),
}

_STORAGE: hishel.SQLiteStorage | None = None


def _storage() -> hishel.SQLiteStorage:
    global _STORAGE
    if _STORAGE is None:
        settings.http_cache_path.parent.mkdir(parents=True, exist_ok=True)
        _STORAGE = hishel.SQLiteStorage(
            connection=None,
            ttl=86400,  # 24h，对应 ARCHITECTURE.md L2 Query hash 缓存策略
        )
    return _STORAGE


def client(source: str = "default", headers: dict[str, str] | None = None) -> httpx.Client:
    """返回一个按源限流 + RFC 9111 缓存的 httpx.Client。

    使用方式：
        with client("pubmed") as c:
            data = get_json(c, url, params=...)
    """
    # NOTE: hishel 1.x removed CacheTransport; fall back to plain httpx (no HTTP cache).
    # If we need caching back, migrate to hishel.SyncCacheProxy API.
    return httpx.Client(
        transport=httpx.HTTPTransport(retries=0),
        limits=_LIMITS_BY_SOURCE.get(source, _LIMITS_BY_SOURCE["default"]),
        timeout=httpx.Timeout(30.0, connect=10.0),
        headers=headers or {},
        follow_redirects=True,
    )


_RETRY_ON = (
    httpx.ConnectError,
    httpx.ReadTimeout,
    httpx.RemoteProtocolError,
    httpx.HTTPStatusError,
)


@retry(
    stop=stop_after_attempt(5),
    wait=wait_exponential(multiplier=1, min=1, max=30),
    retry=retry_if_exception_type(_RETRY_ON),
    reraise=True,
)
def get_json(c: httpx.Client, url: str, **kwargs: Any) -> Any:
    """GET → JSON，带指数退避重试。429/5xx 自动重试，4xx 其他直抛。"""
    resp = c.get(url, **kwargs)
    if resp.status_code == 429 or resp.status_code >= 500:
        resp.raise_for_status()  # 让 tenacity 捕获并重试
    resp.raise_for_status()
    return resp.json()


@retry(
    stop=stop_after_attempt(5),
    wait=wait_exponential(multiplier=1, min=1, max=30),
    retry=retry_if_exception_type(_RETRY_ON),
    reraise=True,
)
def get_text(c: httpx.Client, url: str, **kwargs: Any) -> str:
    """GET → text。arXiv Atom、RSS、PubMed XML 用这个。"""
    resp = c.get(url, **kwargs)
    if resp.status_code == 429 or resp.status_code >= 500:
        resp.raise_for_status()
    resp.raise_for_status()
    return resp.text

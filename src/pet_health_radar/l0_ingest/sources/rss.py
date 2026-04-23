"""RSS / Atom 增量监听 · 论文与代码的 push 模型

SOURCES.md §六。feedparser 一个包搞定 RSS/Atom。
核心设计 (ENGINEERING.md P6)：每个 feed 存 last_seen_guid，下次只处理新条目。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone

import feedparser
from sqlmodel import Session, select

from ..store import IngestState, Paper, engine

log = logging.getLogger(__name__)


@dataclass
class FeedSpec:
    key: str
    url: str
    kind: str  # paper | repo | release


# MVP 种子 feed 列表，扩容时只加条目
DEFAULT_FEEDS: list[FeedSpec] = [
    FeedSpec("arxiv_cv", "http://arxiv.org/rss/cs.CV", "paper"),
    FeedSpec("arxiv_qbio", "http://arxiv.org/rss/q-bio.QM", "paper"),
    # PubMed search feed 需要用户先在 pubmed.ncbi 手工创建，填进这里
    # FeedSpec("pubmed_cat_ckd", "https://pubmed.ncbi.nlm.nih.gov/rss/search/XXXX/", "paper"),
    FeedSpec(
        "github_trending_daily",
        "https://github.com/trending.atom?since=daily",
        "repo",
    ),
]


def _norm_title(title: str) -> str:
    return "".join(c.lower() for c in title if c.isalnum())


def poll(spec: FeedSpec) -> int:
    """拉取一个 feed，仅处理 last_seen 之后的新条目。"""
    with Session(engine()) as sess:
        state = sess.exec(
            select(IngestState).where(IngestState.source_name == f"rss:{spec.key}")
        ).first()

        last_seen = state.last_seen_key if state else None

        parsed = feedparser.parse(spec.url)
        if getattr(parsed, "bozo_exception", None) and not parsed.entries:
            log.warning("RSS parse failed for %s: %s", spec.key, parsed.bozo_exception)
            return 0

        new_count = 0
        newest_guid = last_seen
        for entry in parsed.entries:
            guid = entry.get("id") or entry.get("link")
            if last_seen and guid == last_seen:
                break
            if spec.kind == "paper":
                paper = Paper(
                    title=entry.get("title", "").strip(),
                    title_norm=_norm_title(entry.get("title", "")),
                    abstract=entry.get("summary", "")[:1500],
                    year=_year_of(entry),
                    journal="arXiv preprint" if "arxiv" in spec.key else "",
                    source_names=[f"rss:{spec.key}"],
                    raw_source_url=entry.get("link"),
                    ingested_at=datetime.now(timezone.utc),
                )
                sess.merge(paper)
            # repo kind 的 RSS 延后 v2：需要更复杂的 parser 提取 owner/name
            new_count += 1
            if newest_guid is None or newest_guid == last_seen:
                newest_guid = guid

        if state is None:
            state = IngestState(source_name=f"rss:{spec.key}")
        state.last_run_at = datetime.now(timezone.utc)
        state.last_seen_key = newest_guid or state.last_seen_key
        state.items_last_run = new_count
        sess.merge(state)
        sess.commit()

    log.info("RSS poll %s: %d new entries", spec.key, new_count)
    return new_count


def _year_of(entry) -> int:
    pp = entry.get("published_parsed") or entry.get("updated_parsed")
    return pp.tm_year if pp else 0


def ingest(feeds: list[FeedSpec] | None = None) -> int:
    feeds = feeds or DEFAULT_FEEDS
    return sum(poll(f) for f in feeds)

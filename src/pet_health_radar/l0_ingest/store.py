"""SQLModel schema for papers / repos / events / ingest_state.

对应 ARCHITECTURE.md §1.5 的 L0 本地库契约。
DOI 为 papers 主键（可空，老论文无 DOI 时走 title_norm+author+year 去重）。
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import JSON, Column, create_engine
from sqlmodel import Field, Session, SQLModel

from ..config import settings


class Paper(SQLModel, table=True):
    __tablename__ = "papers"

    doi: Optional[str] = Field(default=None, primary_key=True)
    arxiv_id: Optional[str] = Field(default=None, index=True)
    pubmed_id: Optional[str] = Field(default=None, index=True)

    title: str
    title_norm: str = Field(index=True, description="小写 + 去空白 + 去标点，去重用")
    abstract: str = ""
    first_author_surname: str = Field(default="", index=True)

    year: int = 0
    journal: str = ""
    journal_issn: Optional[str] = None
    evidence_level: Optional[str] = Field(
        default=None,
        description="meta_analysis / rct / cohort / case_series / review / opinion",
    )
    citations: int = 0

    mesh_terms: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    species_tags: list[str] = Field(default_factory=list, sa_column=Column(JSON))

    semantic_tldr: Optional[str] = None
    has_code: bool = False
    code_url: Optional[str] = Field(default=None, index=True)

    # v2 预留：sqlite-vec 向量
    embedding: Optional[bytes] = None

    source_names: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    ingested_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    raw_source_url: Optional[str] = None


class Repo(SQLModel, table=True):
    __tablename__ = "repos"

    full_name: str = Field(primary_key=True, description="owner/name")
    description: str = ""
    language: Optional[str] = None
    license: Optional[str] = None

    stars: int = 0
    stars_last_90d: int = 0
    forks: int = 0
    open_issues: int = 0
    closed_issues_90d: int = 0
    last_commit_at: Optional[datetime] = None
    created_at: Optional[datetime] = None
    commit_count_90d: int = 0
    contributor_count: int = 0

    has_pretrained: bool = False
    has_demo: bool = False

    linked_paper_doi: Optional[str] = Field(default=None, foreign_key="papers.doi", index=True)
    species_coverage: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    sensing_modality: list[str] = Field(default_factory=list, sa_column=Column(JSON))

    source_names: list[str] = Field(default_factory=list, sa_column=Column(JSON))
    ingested_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class IngestState(SQLModel, table=True):
    """每个源的增量水位线。huey scheduler 读这里决定 since 参数。"""

    __tablename__ = "ingest_state"
    source_name: str = Field(primary_key=True)
    last_run_at: Optional[datetime] = None
    last_seen_key: Optional[str] = Field(
        default=None,
        description="RSS 用 last_guid；API 用 last publish date；爬虫用 last URL hash",
    )
    items_last_run: int = 0
    error_message: Optional[str] = None


class Event(SQLModel, table=True):
    """时间序列：repo star 增长、commit 频率等。v2 扩 Reddit demand signals 也进这张。"""

    __tablename__ = "events"
    id: Optional[int] = Field(default=None, primary_key=True)
    subject_type: str = Field(index=True, description="repo | paper | reddit_post ...")
    subject_id: str = Field(index=True)
    event_type: str = Field(index=True, description="star_delta | commit_count | ...")
    value: float
    recorded_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


def engine():
    """惰性创建 engine。测试可通过设置 sqlite_path=":memory:" 走内存库。"""
    settings.sqlite_path.parent.mkdir(parents=True, exist_ok=True)
    url = f"sqlite:///{settings.sqlite_path}" if str(settings.sqlite_path) != ":memory:" else "sqlite:///:memory:"
    return create_engine(url, echo=False)


def init_db() -> None:
    SQLModel.metadata.create_all(engine())


def session() -> Session:
    return Session(engine())

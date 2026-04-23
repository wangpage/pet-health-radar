"""L3 · HuggingFace 侧模型检索封装

主要给 direction 打分用：某方向（例如 cat-behavior CV）是否已有 HF 模型。
采集工作在 l0_ingest.sources.huggingface；此处只做本地库 query。
"""

from __future__ import annotations

from sqlalchemy import or_
from sqlmodel import Session, select

from ..l0_ingest.store import Repo, engine


def count_models_for(keywords: list[str]) -> int:
    """HF 侧 Repo（source_names 含 huggingface）命中关键词的数量。"""
    with Session(engine()) as sess:
        clauses = [Repo.description.ilike(f"%{k}%") for k in keywords]
        clauses.extend([Repo.full_name.ilike(f"%{k}%") for k in keywords])
        rows = sess.exec(select(Repo).where(or_(*clauses))).all()
        return sum(1 for r in rows if "huggingface" in r.source_names)

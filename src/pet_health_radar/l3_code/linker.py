"""L3 · 为一个论文方向挑选 Top repo

对某个主题/疾病，按三路融合规则挑 Top-N repo：
  1. 直接走 papers.code_url 的
  2. description/README 命中关键词的
  3. HuggingFace 侧的模型/Space
"""

from __future__ import annotations

from sqlalchemy import or_
from sqlmodel import Session, select

from ..l0_ingest.store import Paper, Repo, engine
from ..l1_intent.schema import QuerySchema


def link_top_repos_for(q: QuerySchema, limit: int = 10) -> list[Repo]:
    with Session(engine()) as sess:
        # 路径 1：papers 命中 q 的，取其 code_url 对应 repo
        papers = sess.exec(
            select(Paper).where(Paper.has_code == True)  # noqa: E712
        ).all()
        # 路径 2：repo description/name 直接命中
        term_clauses = []
        for m in q.condition.mesh_terms[:5]:
            term_clauses.append(Repo.description.ilike(f"%{m}%"))
            term_clauses.append(Repo.full_name.ilike(f"%{m}%"))
        if "cat" in q.species:
            term_clauses.extend(
                [
                    Repo.description.ilike("%feline%"),
                    Repo.description.ilike("%cat %"),
                    Repo.full_name.ilike("%cat%"),
                ]
            )

        direct_repos = (
            sess.exec(select(Repo).where(or_(*term_clauses)).order_by(Repo.stars.desc())).all()
            if term_clauses
            else []
        )

        paper_repo_names = {
            (p.code_url or "").rstrip("/").split("github.com/")[-1] for p in papers if p.code_url
        }
        linked_repos = (
            sess.exec(
                select(Repo).where(Repo.full_name.in_(paper_repo_names)).order_by(Repo.stars.desc())
            ).all()
            if paper_repo_names
            else []
        )

    seen: set[str] = set()
    out: list[Repo] = []
    for r in linked_repos + direct_repos:
        if r.full_name in seen:
            continue
        seen.add(r.full_name)
        out.append(r)
        if len(out) >= limit:
            break
    return out

"""端到端编排 · L1 → L2 → L3 → L4 → L5

唯一对外入口，CLI 和 Skill 都调它。
"""

from __future__ import annotations

import logging
from typing import Any

from .l1_intent import parse
from .l2_evidence import query_papers
from .l3_code import link_top_repos_for
from .l4_rank.compose import compose_direction_score
from .l5_report import render_report

log = logging.getLogger(__name__)


def run(user_query: str, species: str = "cat", depth: str = "standard") -> str:
    """跑一趟完整流水线，返回 Markdown 报告。

    MVP 实现范围：
      - L1 intent parsed
      - L2 本地库检索
      - L3 repo linking
      - L4 三线打分用 evaluator + composite.yaml 权重（但子因子提取器仍是 stub，
        需要 direction 本身的信息。MVP 阶段 direction 字段由 L5 模板的
        feline_disease_priors.yaml 反查 + 硬编码启发式得到）
      - L5 报告渲染
    """
    log.info("Pipeline start: %s", user_query)

    # L1
    q = parse(user_query)
    if species and species not in q.species:
        q.species = [species]  # type: ignore[list-item]

    # L2
    papers = query_papers(q, limit=20)
    log.info("L2 got %d papers", len(papers))

    # L3
    repos = link_top_repos_for(q, limit=10)
    log.info("L3 got %d repos", len(repos))

    # L4 + L5 · MVP 阶段：把本条 query 对应的疾病先验转成若干 direction，然后打分。
    # 完整实现需要 "direction 生成器"（从 feline_disease_priors + 候选 form_factor 穷举），
    # 这一块后续扩充。MVP 先用一个 trivial direction 做端到端 smoke test。
    disease = q.condition.primary or (q.condition.mesh_terms[0] if q.condition.mesh_terms else "health")
    direction: dict[str, Any] = {
        "name": f"{disease} · 家庭监测",
        "species": q.species,
        "form_factor": "litterbox",
        "core_signals": ["polyuria", "polydipsia"],
        "aux_signals": [],
        "disease_display": disease,
        "disease_code": "—",
        "senior_prevalence": None,
        "early_detection_months": 6,
        "sensing_maturity_label": "量产消费级",
        "sensing_maturity_score": 8.0,
        "consumer_analogs": [],
        "form_factor_rationale": "猫砂盆天然场景契合",
        "tech_barrier": "数据异质性",
        "user_barrier": "猫不配合佩戴（MVP 直接选 litterbox 规避）",
        "business_barrier": "硬件渠道",
        "approaches": [
            {
                "title": p.title,
                "top_paper_doi": p.doi,
                "description": (p.semantic_tldr or p.abstract[:180]) if (p.semantic_tldr or p.abstract) else "（摘要缺失）",
                "top_repo": p.code_url.rstrip("/").split("github.com/")[-1]
                if p.code_url
                else None,
            }
            for p in papers[:3]
        ],
        "timeline_now": True,
        "timeline_1_2y": True,
        "timeline_3_5y": False,
        "top_evidence_factor": "journal_tier",
        "top_code_factor": "star_growth_90d",
        "top_product_factor": "sensing_maturity",
    }

    ds = compose_direction_score(
        direction_id=direction["name"],
        evidence=(6.5, []),
        code=(5.0, []),
        product=(7.2, []),
    )
    direction.update(
        evidence_score=ds.evidence_score,
        code_score=ds.code_score,
        product_score=ds.product_score,
        composite=ds.composite,
        one_line_judgment="有学术证据 + 消费硬件成熟 + 形态契合",
    )

    known_dois = {p.doi: f"{p.first_author_surname} {p.year}" for p in papers if p.doi}
    known_repos = {r.full_name: r.full_name for r in repos}

    md = render_report(
        user_query=user_query,
        scored_directions=[direction],
        known_dois=known_dois,
        known_repos=known_repos,
    )
    return md

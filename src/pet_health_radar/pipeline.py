"""端到端编排 · L1 → L2 → L3 → L4 → L5

唯一对外入口，CLI 和 Skill 都调它。
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from .config import settings
from .l1_intent import parse
from .l2_evidence import query_papers
from .l3_code import link_top_repos_for
from .l3_code.github_health import extract_health_metrics
from .l4_rank.compose import compose_direction_score
from .l4_rank.evaluator import evaluate
from .l4_rank.paper_adapter import PaperScoringContext
from .l4_rank.repo_adapter import RepoScoringContext
from .l5_report import render_report
from .l5_report.direction_generator import generate_directions
from .l5_report.funnel import ReportFormat

log = logging.getLogger(__name__)


# ── L4 打分辅助函数 ───────────────────────────────────────────────────────────


def _score_evidence(
    papers: list, q, spec_path: Path
) -> tuple[float, list]:
    """取前 5 篇论文 evidence_score 均值；breakdown 取最高分论文的。"""
    if not papers:
        return 5.0, []
    results = []
    for p in papers[:5]:
        ctx = PaperScoringContext(p, q.condition.mesh_terms)
        score, breakdown = evaluate(spec_path, {"paper": ctx})
        results.append((score, breakdown))
    avg = sum(s for s, _ in results) / len(results)
    best_breakdown = max(results, key=lambda x: x[0])[1]
    return avg, best_breakdown


def _score_code(repos: list, spec_path: Path) -> tuple[float, list]:
    """取前 5 个 repo 中 code_score 最高者。"""
    if not repos:
        return 3.0, []
    best_score, best_breakdown = 0.0, []
    for r in repos[:5]:
        ctx = RepoScoringContext(r)
        score, breakdown = evaluate(spec_path, {"repo": ctx})
        if score > best_score:
            best_score = score
            best_breakdown = breakdown
    return best_score, best_breakdown


def _score_product(direction: dict, spec_path: Path) -> tuple[float, list]:
    """从 direction dict 求 product_score。"""
    return evaluate(spec_path, {"direction": direction})


def _top_factor(breakdown: list) -> str:
    if not breakdown:
        return "—"
    return max(breakdown, key=lambda b: b.contribution).factor


def _judgment(composite: float) -> str:
    if composite >= 7.0:
        return "强推荐：学术证据充分 + 技术成熟 + 市场空间大"
    if composite >= 5.5:
        return "可行方向：有学术基础，但产品化仍有挑战"
    return "探索性：早期证据，商业化路径尚不明朗"


# ── 兜底 direction（query 完全匹配不上任何疾病时使用）─────────────────────

_SPECIES_FALLBACK_FF: dict[str, str] = {
    "cat": "smart_litterbox",
    "dog": "smart_food_bowl",
    "rabbit": "cage_sensor",
    "bird": "perch_scale",
    "small_mammal": "cage_sensor",
    "reptile": "cage_sensor",
    "universal": "camera_vision",
}

_SPECIES_FALLBACK_RATIONALE: dict[str, str] = {
    "cat": "猫砂盆天然场景契合，被动采集无需宠物配合",
    "dog": "进食/体重监测是犬类最早期健康信号",
    "rabbit": "笼舍环境监测可被动捕获活动量与温湿度变化",
    "bird": "栖架体重秤可完全被动采集，是鸟类最关键健康指标",
    "small_mammal": "笼舍传感器覆盖率高，被动采集活动量与环境参数",
    "reptile": "笼舍温湿度是爬行动物最关键健康代理指标",
    "universal": "摄像头行为分析适用于多种宠物",
}


def _fallback_direction(q, papers: list) -> dict[str, Any]:
    disease = q.condition.primary or (
        q.condition.mesh_terms[0] if q.condition.mesh_terms else "health"
    )
    sp = q.species[0] if q.species else "universal"
    ff = _SPECIES_FALLBACK_FF.get(sp, "camera_vision")
    rationale = _SPECIES_FALLBACK_RATIONALE.get(sp, "被动采集，适用于家庭场景")
    return {
        "name": f"{disease} · 家庭监测（兜底）",
        "species": q.species,
        "form_factor": ff,
        "disease_display": disease,
        "disease_name": disease,
        "disease_code": "—",
        "senior_prevalence": None,
        "early_detection_months": 6,
        "core_signals": [],
        "aux_signals": [],
        "approaches": [
            {
                "title": p.title,
                "top_paper_doi": p.doi,
                "description": (
                    (p.semantic_tldr or p.abstract[:180])
                    if (p.semantic_tldr or p.abstract)
                    else "（摘要缺失）"
                ),
                "top_repo": (
                    p.code_url.rstrip("/").split("github.com/")[-1]
                    if p.code_url
                    else None
                ),
            }
            for p in papers[:3]
        ],
        "clinical_value_score": 6.0,
        "sensing_feasibility_score": 8.0,
        "home_scene_fit_score": 8.0,
        "data_stability_score": 6.0,
        "user_adoption_score": 7.0,
        "cost_power_score": 8.0,
        "requires_blood_draw": False,
        "requires_urine_sample_by_human": False,
        "requires_shaving": False,
        "requires_electrode": False,
        "sensor_unit_cost_usd": 20,
        "regulatory_tier": "wellness",
        "sensing_maturity_label": "量产消费级",
        "sensing_maturity_score": 8.0,
        "consumer_analogs": [],
        "form_factor_rationale": rationale,
        "tech_barrier": "数据异质性",
        "user_barrier": "无（被动采集）",
        "business_barrier": "硬件渠道",
        "interpretability_note": "信号可被兽医直接解读",
        "verdict_hint": "consumer_ready",
        "timeline_now": True,
        "timeline_1_2y": True,
        "timeline_3_5y": False,
        "_disease_relevance": 0.5,
    }


# ── 主入口 ────────────────────────────────────────────────────────────────────


def run(
    user_query: str,
    species: str = "cat",
    depth: str = "standard",
    fmt: ReportFormat = "funnel",
) -> str:
    """跑一趟完整流水线，返回 Markdown 报告。

    depth:
      fast     - 跳过 L3（repo 发现）和 GitHub health fetch；L2 limit=20
      standard - GitHub health fetch for top-5 repos；L2 limit=20（默认）
      deep     - GitHub health fetch for top-10；L2 limit=50

    fmt: funnel | brief | table
    """
    log.info("Pipeline start: query=%r species=%s depth=%s fmt=%s", user_query, species, depth, fmt)

    # L1
    q = parse(user_query)
    if species and species not in q.species:
        q.species = [species]  # type: ignore[list-item]

    # L2
    l2_limit = 50 if depth == "deep" else 20
    papers = query_papers(q, limit=l2_limit)
    log.info("L2 got %d papers", len(papers))

    # L3：fast 模式整个跳过，code_score 退回兜底分
    repos: list = []
    if depth != "fast":
        l3_limit = 20 if depth == "deep" else 10
        repos = link_top_repos_for(q, limit=l3_limit)
        log.info("L3 got %d repos", len(repos))

        # 补充 GitHub 健康度
        health_limit = 10 if depth == "deep" else 5
        enriched: list = []
        for r in repos[:health_limit]:
            try:
                enriched.append(extract_health_metrics(r))
            except Exception as exc:
                log.warning("GitHub health fetch failed for %s: %s", r.full_name, exc)
                enriched.append(r)
        repos = enriched + repos[health_limit:]
    else:
        log.info("L3 skipped (depth=fast)")

    # 打分 spec 路径
    ev_spec = settings.scoring_dir / "evidence_score.yaml"
    code_spec = settings.scoring_dir / "code_score.yaml"
    prod_spec = settings.scoring_dir / "product_score.yaml"

    # 共享的 evidence / code 分（所有 direction 共用同一批 papers/repos）
    evidence_score, ev_breakdown = _score_evidence(papers, q, ev_spec)
    code_score, code_breakdown = _score_code(repos, code_spec)

    top_ev_factor = _top_factor(ev_breakdown)
    top_code_factor = _top_factor(code_breakdown)

    # L5 · 方向生成
    directions = generate_directions(q, papers, repos)
    if not directions:
        directions = [_fallback_direction(q, papers)]

    # L4 · product 线打分 + 合成
    scored_directions: list[dict[str, Any]] = []
    for direction in directions:
        prod_score, prod_breakdown = _score_product(direction, prod_spec)
        top_prod_factor = _top_factor(prod_breakdown)

        ds = compose_direction_score(
            direction_id=direction["name"],
            evidence=(evidence_score, ev_breakdown),
            code=(code_score, code_breakdown),
            product=(prod_score, prod_breakdown),
        )
        direction.update(
            evidence_score=ds.evidence_score,
            code_score=ds.code_score,
            product_score=ds.product_score,
            composite=ds.composite,
            one_line_judgment=_judgment(ds.composite),
            top_evidence_factor=top_ev_factor,
            top_code_factor=top_code_factor,
            top_product_factor=top_prod_factor,
        )
        scored_directions.append(direction)

    known_dois = {p.doi: f"{p.first_author_surname} {p.year}" for p in papers if p.doi}
    known_repos = {r.full_name: r.full_name for r in repos}

    return render_report(
        user_query=user_query,
        scored_directions=scored_directions,
        known_dois=known_dois,
        known_repos=known_repos,
        fmt=fmt,
    )

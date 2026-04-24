"""FastAPI SSE 服务 · 将 pipeline 暴露为 HTTP 接口

启动: pet-health-radar serve
或:  uvicorn pet_health_radar.api:app --reload
"""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, field_validator
from sqlalchemy import func
from sqlmodel import Session, select

from .config import settings
from .l0_ingest.store import Paper, Repo, engine
from .l1_intent import parse
from .l1_intent.mesh_mapper import lookup as mesh_lookup
from .l1_intent.schema import QuerySchema
from .l2_evidence import query_papers
from .l2_evidence.translate import query_to_arxiv, query_to_pubmed, query_to_semantic_query
from .l3_code import extract_health_metrics, link_top_repos_for
from .l4_rank.compose import compose_direction_score
from .l5_report.direction_generator import FORM_FACTOR_PROFILES, _SIGNAL_FF_MAP, generate_directions
from .l6_report import synthesize as synthesize_report
from .pipeline import (
    _fallback_direction,
    _judgment,
    _score_code,
    _score_evidence,
    _score_product,
    _top_factor,
)

log = logging.getLogger(__name__)

WEBAPP_DIR = Path(__file__).resolve().parents[2] / "webapp"

app = FastAPI(title="Pet Health Radar", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── 请求模型 ──────────────────────────────────────────────────────────────────


_VALID_SPECIES = {"cat", "dog", "rabbit", "bird", "small_mammal", "reptile"}
_VALID_DEPTHS = {"fast", "standard", "deep"}


class QueryRequest(BaseModel):
    question: str
    species: list[str] = ["cat"]
    depth: str = "standard"

    @field_validator("question")
    @classmethod
    def question_not_empty(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("question must not be empty")
        if len(v) > 500:
            raise ValueError("question must be 500 characters or fewer")
        return v

    @field_validator("species")
    @classmethod
    def species_valid(cls, v: list[str]) -> list[str]:
        invalid = [s for s in v if s not in _VALID_SPECIES]
        if invalid:
            raise ValueError(f"unknown species: {invalid}. Valid: {sorted(_VALID_SPECIES)}")
        return v or ["cat"]

    @field_validator("depth")
    @classmethod
    def depth_valid(cls, v: str) -> str:
        if v not in _VALID_DEPTHS:
            raise ValueError(f"depth must be one of {_VALID_DEPTHS}")
        return v


# ── 静态文件 ──────────────────────────────────────────────────────────────────


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(WEBAPP_DIR / "index.html")


@app.get("/api/status")
async def status() -> dict[str, Any]:
    with Session(engine()) as sess:
        n_papers = sess.exec(select(func.count()).select_from(Paper)).one()
        n_repos = sess.exec(select(func.count()).select_from(Repo)).one()
    return {"papers": n_papers, "repos": n_repos}


# ── SSE 工具 ──────────────────────────────────────────────────────────────────


def _sse(zone: int | str, data: dict) -> str:
    payload = json.dumps({"zone": zone, "data": data}, ensure_ascii=False, default=str)
    return f"data: {payload}\n\n"


# ── 序列化：Paper → zone3 papers ──────────────────────────────────────────────

_TIER1 = {
    "j feline med surg", "j vet intern med", "javma", "vet j",
    "am j vet res", "j am vet med assoc", "veterinary journal",
    "journal of veterinary internal medicine",
}


def _paper_tier(journal: str) -> int:
    return 1 if any(t in journal.lower() for t in _TIER1) else 2


def _serialize_paper(p: Paper, year_now: int) -> dict:
    age = max(1, year_now - (p.year or year_now))
    mesh = p.mesh_terms or []
    pubmed_q = " ".join(mesh[:4]) if mesh else (p.title or "")[:60]
    return {
        "id": p.pubmed_id or p.doi or p.arxiv_id or "",
        "title": p.title or "",
        "journal": p.journal or "—",
        "year": p.year or 0,
        "tier": _paper_tier(p.journal or ""),
        "evidence": p.evidence_level or "—",
        "citations": p.citations or 0,
        "cpyear": round((p.citations or 0) / age, 1),
        "pubmedQ": pubmed_q,
        "signals": mesh[:3],
        "doi": p.doi,
    }


# ── 序列化：Repo → zone3 repos ────────────────────────────────────────────────


def _serialize_repo(r: Repo) -> dict:
    total = (r.closed_issues_90d or 0) + (r.open_issues or 0)
    close_rate = round(r.closed_issues_90d / total * 100) if total > 0 else 0
    if r.last_commit_at:
        lc = r.last_commit_at
        if lc.tzinfo is None:
            lc = lc.replace(tzinfo=timezone.utc)
        days = (datetime.now(timezone.utc) - lc).days
        last_commit = f"{days}天前"
    else:
        last_commit = "未知"
    return {
        "name": r.full_name.split("/")[-1],
        "full": r.full_name,
        "url": f"https://github.com/{r.full_name}",
        "stars": r.stars or 0,
        "forks": r.forks or 0,
        "lastCommit": last_commit,
        "license": r.license or "—",
        "contributors": r.contributor_count or 0,
        "closeRate": close_rate,
    }


# ── 信号→传感器 features ──────────────────────────────────────────────────────


_SIGNAL_ZH: dict[str, str] = {
    "polydipsia": "多饮",
    "polyuria": "多尿",
    "weight_loss": "体重下降",
    "weight_gain": "体重上升",
    "polyphagia": "多食",
    "reduced_food_intake": "进食减少",
    "litterbox_frequency_change": "如厕频率变化",
    "stranguria": "排尿困难",
    "gait_change": "步态变化",
    "reduced_jumping": "跳跃减少",
    "reduced_activity": "活动减少",
    "behavior_change": "行为改变",
    "sdma_elevation": "SDMA升高",
    "creatinine": "肌酐升高",
    "upc_ratio": "UPC比值异常",
    "urine_sg": "尿比重变化",
}


def _compute_features(directions: list[dict]) -> list[dict]:
    """每个信号找最优传感器，而不是全部继承 Top-1 方向的 form_factor。"""
    # Collect all unique signals from top directions
    all_signals: list[str] = []
    seen_sig: set[str] = set()
    for d in directions[:3]:
        for sig in d.get("core_signals", []):
            if sig not in seen_sig:
                seen_sig.add(sig)
                all_signals.append(sig)

    features: list[dict] = []
    for sig in all_signals:
        # Use _SIGNAL_FF_MAP to find the best form factor for this signal
        ff_candidates = _SIGNAL_FF_MAP.get(sig, [])
        ff_key = ff_candidates[0] if ff_candidates else ""
        profile = FORM_FACTOR_PROFILES.get(ff_key, {})
        display = profile.get("display", ff_key) if ff_key else "—"
        cost_usd = profile.get("sensor_unit_cost_usd", 0)
        cost_str = f"¥{round(cost_usd * 7.2)}" if cost_usd else "—"
        mat_score = profile.get("sensing_maturity_score", 0)
        maturity = "ready" if mat_score >= 8.5 else ("mod" if mat_score >= 6 else "no")
        ok = not profile.get("requires_blood_draw", False) and not profile.get("requires_electrode", False)
        zh_name = _SIGNAL_ZH.get(sig, sig)
        features.append(
            {"signal": f"{zh_name}（{sig}）", "sensor": display, "maturity": maturity, "cost": cost_str, "ok": ok}
        )
    return features


# ── Zone 2 序列化 ─────────────────────────────────────────────────────────────


def _zone2_data(q: QuerySchema) -> dict:
    mesh = []
    for term in q.condition.mesh_terms:
        entry = mesh_lookup(term)
        mesh.append(
            {
                "term": term,
                "id": entry.mesh_id if entry else "",
                "tree": entry.tree_numbers[0] if entry and entry.tree_numbers else "",
            }
        )
    return {
        "query": q.raw_query,
        "species": q.species,
        "condition": q.condition.primary or "",
        "mesh": mesh,
        "monitoringMode": q.monitoring_mode,
        "timeWindow": list(q.time_window),
        "pubmedQuery": query_to_pubmed(q),
        "semanticQuery": query_to_semantic_query(q),
        "arxivQuery": query_to_arxiv(q),
    }


# ── Zone 3 序列化 ─────────────────────────────────────────────────────────────


def _zone3_data(papers: list[Paper], repos: list[Repo], directions: list[dict]) -> dict:
    year_now = datetime.now(timezone.utc).year
    return {
        "papers": [_serialize_paper(p, year_now) for p in papers[:10]],
        "repos": [_serialize_repo(r) for r in repos[:10]],
        "features": _compute_features(directions),
    }


# ── Zone 4 序列化 ─────────────────────────────────────────────────────────────


def _serialize_breakdown(score: float, breakdown: list, top: str) -> dict:
    return {
        "score": round(score, 2),
        "top": top,
        "factors": [
            {
                "name": b.factor,
                "raw": round(float(b.raw_value), 1),
                "weight": round(float(b.weight) * 100),
                "contrib": round(float(b.contribution), 2),
                "note": b.explanation,
            }
            for b in breakdown
        ],
    }


def _zone4_data(
    evidence_score: float,
    ev_breakdown: list,
    code_score: float,
    code_breakdown: list,
    product_score: float,
    prod_breakdown: list,
    top_direction: dict,
) -> dict:
    ev_top = _top_factor(ev_breakdown)
    code_top = _top_factor(code_breakdown)
    prod_top = _top_factor(prod_breakdown)
    composite = round(
        evidence_score * 0.35 + code_score * 0.25 + product_score * 0.40, 2
    )
    hard_penalty = []
    if not top_direction.get("requires_blood_draw"):
        hard_penalty.append("✅ 无侵入性操作")
    if not top_direction.get("requires_urine_sample_by_human"):
        hard_penalty.append("✅ 无需人工采样")
    if not top_direction.get("requires_shaving"):
        hard_penalty.append("✅ 无需剃毛")
    if not top_direction.get("requires_electrode"):
        hard_penalty.append("✅ 无需电极")

    prod_data = _serialize_breakdown(product_score, prod_breakdown, prod_top)
    prod_data["hardPenalty"] = hard_penalty
    prod_data["composite"] = composite

    return {
        "scoring": {
            "evidence": _serialize_breakdown(evidence_score, ev_breakdown, ev_top),
            "code": _serialize_breakdown(code_score, code_breakdown, code_top),
            "product": prod_data,
        }
    }


# ── Zone 5 序列化 ─────────────────────────────────────────────────────────────

_MEDALS = {1: "🥇", 2: "🥈", 3: "🥉"}
_SPECIES_EMOJI = {"cat": "🐱", "dog": "🐶", "rabbit": "🐰", "bird": "🐦", "small_mammal": "🐹", "reptile": "🦎"}


def _verdict_info(composite: float) -> tuple[str, str]:
    if composite >= 7.0:
        return "强推荐", "green"
    if composite >= 5.5:
        return "可行方向", "amber"
    return "探索性", "gray"


def _species_label(species: list[str]) -> str:
    parts = [f"{_SPECIES_EMOJI.get(s, '')} {s}" for s in species]
    return " · ".join(parts)


def _prevalence_str(p: float | None) -> str:
    if p is None:
        return "未知"
    return f"{p:.0%}"


def _zone5_data(scored: list[dict]) -> dict:
    by_composite = sorted(scored, key=lambda d: d.get("composite", 0), reverse=True)
    top3 = by_composite[:3]
    others_raw = by_composite[3:6]

    directions = []
    for i, d in enumerate(top3, start=1):
        composite = d.get("composite", 0)
        verdict, color = _verdict_info(composite)
        ff_key = d.get("form_factor", "")
        ff_display = FORM_FACTOR_PROFILES.get(ff_key, {}).get("display", ff_key)
        directions.append(
            {
                "rank": i,
                "medal": _MEDALS.get(i, ""),
                "verdict": verdict,
                "verdictColor": color,
                "name": d.get("name", ""),
                "species": _species_label(d.get("species", [])),
                "formFactor": ff_key,
                "formFactorDisplay": ff_display,
                "composite": round(composite, 2),
                "evidenceScore": round(d.get("evidence_score", 0), 2),
                "codeScore": round(d.get("code_score", 0), 2),
                "productScore": round(d.get("product_score", 0), 2),
                "judgment": d.get("one_line_judgment", ""),
                "disease": d.get("disease_display", ""),
                "diseaseCode": d.get("disease_code", "—"),
                "prevalence": _prevalence_str(d.get("senior_prevalence")),
                "earlyMonths": d.get("early_detection_months", 6),
                "coreSignals": d.get("core_signals", []),
                "auxSignals": d.get("aux_signals", []),
                "approaches": d.get("approaches", []),
                "maturity": d.get("sensing_maturity_label", ""),
                "maturityScore": round(d.get("sensing_maturity_score", 0), 1),
                "analogs": d.get("consumer_analogs", []),
                "rationale": d.get("form_factor_rationale", ""),
                "techBarrier": d.get("tech_barrier", ""),
                "userBarrier": d.get("user_barrier", ""),
                "bizBarrier": d.get("business_barrier", ""),
                "timelineNow": bool(d.get("timeline_now")),
                "timeline12": bool(d.get("timeline_1_2y")),
                "timeline35": bool(d.get("timeline_3_5y")),
                "topEvidFactor": d.get("top_evidence_factor", "—"),
                "topCodeFactor": d.get("top_code_factor", "—"),
                "topProdFactor": d.get("top_product_factor", "—"),
            }
        )

    others = []
    for i, d in enumerate(others_raw, start=4):
        composite = d.get("composite", 0)
        verdict, color = _verdict_info(composite)
        timeline = (
            "现在" if d.get("timeline_now") else ("1-2年" if d.get("timeline_1_2y") else "3-5年")
        )
        others.append(
            {
                "rank": i,
                "name": d.get("name", ""),
                "composite": round(composite, 2),
                "verdict": verdict,
                "verdictColor": color,
                "timeline": timeline,
            }
        )

    return {"directions": directions, "others": others}


# ── SSE 流式查询入口 ──────────────────────────────────────────────────────────


@app.post("/api/query")
async def query_stream(req: QueryRequest) -> StreamingResponse:
    async def generate():
        try:
            # L1 · 意图解析
            q: QuerySchema = await asyncio.to_thread(parse, req.question)
            if req.species:
                q.species = list(req.species)  # type: ignore[assignment]
            yield _sse(2, _zone2_data(q))

            # L2 · 文献检索
            l2_limit = 50 if req.depth == "deep" else 20
            papers: list[Paper] = await asyncio.to_thread(query_papers, q, l2_limit)
            log.info("L2 got %d papers", len(papers))

            # L3 · 仓库发现 + 健康度抽取
            repos: list[Repo] = []
            if req.depth != "fast":
                l3_limit = 20 if req.depth == "deep" else 10
                repos = await asyncio.to_thread(link_top_repos_for, q, l3_limit)
                health_limit = 10 if req.depth == "deep" else 5
                enriched: list[Repo] = []
                for r in repos[:health_limit]:
                    try:
                        enriched.append(await asyncio.to_thread(extract_health_metrics, r))
                    except Exception as exc:
                        log.warning("GitHub health fetch failed for %s: %s", r.full_name, exc)
                        enriched.append(r)
                repos = enriched + repos[health_limit:]
            log.info("L3 got %d repos", len(repos))

            # L5 方向生成（供 Zone 3 features + Zone 4 product score 使用）
            directions = generate_directions(q, papers, repos)
            if not directions:
                directions = [_fallback_direction(q, papers)]

            yield _sse(3, _zone3_data(papers, repos, directions))

            # L4 · 打分
            ev_spec = settings.scoring_dir / "evidence_score.yaml"
            code_spec = settings.scoring_dir / "code_score.yaml"
            prod_spec = settings.scoring_dir / "product_score.yaml"

            evidence_score, ev_breakdown = await asyncio.to_thread(
                _score_evidence, papers, q, ev_spec
            )
            code_score, code_breakdown = await asyncio.to_thread(_score_code, repos, code_spec)

            # 用 Top-1 方向计算 product score 代表 Zone 4 显示
            top_dir = directions[0]
            product_score, prod_breakdown = await asyncio.to_thread(
                _score_product, top_dir, prod_spec
            )

            yield _sse(4, _zone4_data(
                evidence_score, ev_breakdown,
                code_score, code_breakdown,
                product_score, prod_breakdown,
                top_dir,
            ))

            # L5 · 合成所有方向分数
            scored: list[dict] = []
            for d in directions:
                ps, pb = await asyncio.to_thread(_score_product, d, prod_spec)
                ds = compose_direction_score(
                    direction_id=d["name"],
                    evidence=(evidence_score, ev_breakdown),
                    code=(code_score, code_breakdown),
                    product=(ps, pb),
                )
                d.update(
                    evidence_score=ds.evidence_score,
                    code_score=ds.code_score,
                    product_score=ds.product_score,
                    composite=ds.composite,
                    one_line_judgment=_judgment(ds.composite),
                    top_evidence_factor=_top_factor(ev_breakdown),
                    top_code_factor=_top_factor(code_breakdown),
                    top_product_factor=_top_factor(pb),
                )
                scored.append(d)

            yield _sse(5, _zone5_data(scored))

            # L6 · 研究报告合成（带 DB 总量统计，区分"命中"vs"库总"）
            with Session(engine()) as sess:
                db_totals = {
                    "papers": sess.exec(select(func.count()).select_from(Paper)).one(),
                    "repos": sess.exec(select(func.count()).select_from(Repo)).one(),
                }
            report = await asyncio.to_thread(synthesize_report, q, papers, repos, scored, db_totals)
            yield _sse(6, report)

        except Exception as exc:
            log.exception("Pipeline error: %s", exc)
            yield _sse("error", {"message": str(exc)})

    return StreamingResponse(generate(), media_type="text/event-stream")

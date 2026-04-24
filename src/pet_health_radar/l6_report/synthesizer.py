"""L6 · 研究报告合成器

输入：L1-L5 pipeline 产出（q, papers, repos, scored directions）
输出：结构化 dict，含 5 段内容（methodology / candidates / top3 / conclusion / tech_stack）
       + markdown 全文（供下载/复制）

纯数据变换，无外部调用，无状态。
"""

from __future__ import annotations

from typing import Any

from ..l1_intent.mesh_mapper import lookup as mesh_lookup
from ..l1_intent.schema import QuerySchema
from ..l2_evidence.translate import query_to_arxiv, query_to_pubmed, query_to_semantic_query
from ..l5_report.direction_generator import FORM_FACTOR_PROFILES

# ── 信号中英对照（与 api._SIGNAL_ZH 保持同步） ──────────────────────────────────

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
    "sdma_elevation": "SDMA 升高",
    "creatinine": "肌酐升高",
    "upc_ratio": "UPC 比值异常",
    "urine_sg": "尿比重变化",
}


def _signal_zh(sig: str) -> str:
    zh = _SIGNAL_ZH.get(sig)
    return f"{zh}（{sig}）" if zh else sig


def _species_label(species: list[str]) -> str:
    emoji = {"cat": "🐱", "dog": "🐶", "rabbit": "🐰", "bird": "🐦", "small_mammal": "🐹", "reptile": "🦎"}
    return " / ".join(f"{emoji.get(s, '')} {s}" for s in species)


# ── Section 1: 研究方法 ─────────────────────────────────────────────────────


_SPECIES_ZH = {
    "cat": "🐱 猫 (Cats)",
    "dog": "🐶 犬 (Dogs)",
    "rabbit": "🐰 兔 (Rabbits)",
    "bird": "🐦 鸟 (Birds)",
    "small_mammal": "🐹 小型哺乳动物 (Rodentia, Guinea Pigs)",
    "reptile": "🦎 爬行动物 (Reptiles)",
}


def _mesh_details(q: QuerySchema) -> list[dict]:
    """对每个 MeSH 词条展开：term, id, tree, 解释。"""
    out = []
    for term in (q.condition.mesh_terms or []):
        if not term:
            continue
        entry = mesh_lookup(term)
        out.append({
            "term": term,
            "id": entry.mesh_id if entry else "",
            "tree": entry.tree_numbers[0] if entry and entry.tree_numbers else "",
            "purpose": "物种锁定" if term in {"Cats", "Dogs", "Rabbits", "Birds", "Rodentia", "Reptiles"}
                       else "疾病/症状限定",
        })
    return out


def _strategy_breakdown(q: QuerySchema) -> list[dict]:
    """把 PubMed Boolean query 拆成子句，每条给自然语言解释。"""
    out = []
    sp_tokens = [s for s in q.species if s]
    if sp_tokens:
        out.append({
            "clause": "物种子句",
            "example": "(\"Cats\"[Mesh]) OR (\"Dogs\"[Mesh])" if len(sp_tokens) > 1
                       else f"(\"{sp_tokens[0].capitalize()}s\"[Mesh])",
            "note": f"把结果限定在 { '、'.join(_SPECIES_ZH.get(s, s) for s in sp_tokens) } 相关论文。",
        })
    disease_mesh = [m for m in (q.condition.mesh_terms or []) if m not in {"Cats", "Dogs", "Rabbits", "Birds", "Rodentia", "Reptiles"}]
    if disease_mesh:
        out.append({
            "clause": "疾病/条件子句",
            "example": " OR ".join(f'"{m}"[Mesh]' for m in disease_mesh[:3]),
            "note": f"命中目标健康问题：{ '、'.join(disease_mesh) }。用 MeSH 而非自由词可避免同义词遗漏。",
        })
    if "home_setting" in q.monitoring_mode:
        out.append({
            "clause": "家庭场景子句",
            "example": "(home monitoring OR home-based)",
            "note": "过滤出明确探讨家庭/远程监测的研究，排除纯临床病例。",
        })
    if "non_invasive" in q.monitoring_mode:
        out.append({
            "clause": "非侵入子句",
            "example": "(noninvasive OR non-invasive)",
            "note": "过滤出不需要采血/电极/麻醉等侵入操作的研究。",
        })
    lo, hi = q.time_window
    out.append({
        "clause": "时间窗子句",
        "example": f'("{lo}"[PDAT] : "{hi}"[PDAT])',
        "note": f"只纳入 {lo}–{hi} 年间发表的论文，平衡近期相关性与样本量。",
    })
    return out


def _serialize_matched_paper(p, rank: int) -> dict:
    """为方法章节列出命中论文：标题/期刊/年份/链接。"""
    pmid = getattr(p, "pubmed_id", None) or ""
    doi = getattr(p, "doi", "") or ""
    # 真实 DOI 才给 doi.org 链接；pmid:N 兜底则只用 PubMed
    real_doi = doi if doi and not doi.startswith("pmid:") else ""
    if pmid:
        url = f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
    elif real_doi:
        url = f"https://doi.org/{real_doi}"
    else:
        url = ""
    return {
        "rank": rank,
        "title": getattr(p, "title", "") or "",
        "journal": getattr(p, "journal", "") or "—",
        "year": getattr(p, "year", 0) or 0,
        "pmid": pmid,
        "doi": real_doi,
        "url": url,
        "mesh_terms": (getattr(p, "mesh_terms", []) or [])[:5],
        "tldr": getattr(p, "semantic_tldr", None),
    }


def _methodology(q: QuerySchema, papers: list, repos: list, db_totals: dict | None = None) -> dict:
    mesh_terms = [m for m in (q.condition.mesh_terms or []) if m]
    mesh_list = "、".join(mesh_terms) if mesh_terms else "（未识别到标准 MeSH 词条）"
    species_zh_list = [_SPECIES_ZH.get(s, s) for s in q.species]

    modes = q.monitoring_mode or []
    mode_tags = []
    if "home_setting" in modes:
        mode_tags.append("家庭场景")
    if "non_invasive" in modes:
        mode_tags.append("非侵入式")

    lo, hi = q.time_window

    # 查询解析：自然语言描述 L1 做了什么
    primary = q.condition.primary or ""
    if primary and primary.lower() != "none":
        condition_desc = f"识别到具体病名『{primary}』"
    elif mesh_terms:
        condition_desc = f"未识别到具体病名，但识别到 MeSH 词条"
    else:
        condition_desc = "未识别到具体疾病，按『广撒网』模式覆盖该物种所有高发病率疾病"

    query_interpretation = (
        f"原始查询『{q.raw_query}』被 L1 意图解析层处理为："
        f"物种={ '、'.join(species_zh_list) }；{condition_desc}；"
        f"监测约束={ '、'.join(mode_tags) or '无' }；时间窗={lo}–{hi}。"
    )

    totals = db_totals or {}
    db_total_papers = totals.get("papers", 0)
    db_total_repos = totals.get("repos", 0)
    db_status_warning = None
    if db_total_papers == 0 and db_total_repos == 0:
        db_status_warning = (
            "⚠️ 当前本地库为空（0 篇文献、0 个仓库）。以下分析基于疾病先验与传感器 profile，"
            "未纳入最新文献证据。建议运行 `pet-health-radar ingest --source pubmed` "
            "补充学术数据后重跑。"
        )
    elif len(papers) == 0:
        db_status_warning = (
            f"⚠️ 本地库有 {db_total_papers} 篇文献，但本次查询未命中任何论文。"
            f"可能是关键词过窄或数据库尚未覆盖该主题。建议放宽查询词或增量摄取更多论文。"
        )

    matched_papers = [_serialize_matched_paper(p, i + 1) for i, p in enumerate(papers[:20])]

    return {
        "query": q.raw_query,
        "species": q.species,
        "species_zh": species_zh_list,
        "condition_primary": primary or "（未明确）",
        "mesh_terms": mesh_terms,
        "mesh_list_str": mesh_list,
        "mesh_details": _mesh_details(q),
        "monitoring_modes": mode_tags or ["通用"],
        "time_window": [lo, hi],
        "query_interpretation": query_interpretation,
        "sources": [
            {"name": "PubMed (E-utilities)", "purpose": "同行评议生物医学文献主引擎"},
            {"name": "Semantic Scholar", "purpose": "扩展召回 + TL;DR 摘要"},
            {"name": "arXiv (cs.CV / q-bio)", "purpose": "预印本与计算机视觉/AI 方法"},
            {"name": "GitHub", "purpose": "开源工程实现、仓库健康度"},
        ],
        "keywords": {
            "pubmed": query_to_pubmed(q) or "—",
            "semantic": query_to_semantic_query(q) or "—",
            "arxiv": query_to_arxiv(q) or "—",
        },
        "strategy_breakdown": _strategy_breakdown(q),
        "filters": {
            "year_range": f"{lo}–{hi}",
            "journal_tier": "J Feline Med Surg / JVIM / JAVMA / Vet J 等为 Tier-1",
            "feasibility_filter": "form factor 需满足家庭被动采集 + 非侵入约束",
        },
        "stats": {
            "papers_matched": len(papers),
            "repos_matched": len(repos),
            "papers_in_db": db_total_papers,
            "repos_in_db": db_total_repos,
        },
        "matched_papers": matched_papers,
        "warning": db_status_warning,
    }


# ── Section 2: 候选方向清单 ────────────────────────────────────────────────


def _candidates(directions: list[dict]) -> list[dict]:
    out: list[dict] = []
    for rank, d in enumerate(directions[:10], start=1):
        ff_key = d.get("form_factor", "")
        profile = FORM_FACTOR_PROFILES.get(ff_key, {})

        signals_zh = [_signal_zh(s) for s in d.get("core_signals", [])]

        # 消费化理由：综合 product_score + consumer_analogs + form_factor_rationale
        product_score = d.get("product_score", 0)
        analogs = profile.get("consumer_analogs", [])
        consumerization_reason = (
            f"Product Score {product_score:.1f}/10。"
            f"{profile.get('form_factor_rationale', d.get('form_factor_rationale', ''))}"
            f"{' 已有商业化原型：' + '、'.join(analogs[:3]) + '。' if analogs else ''}"
        )

        # 落地障碍：合并技术/用户/商业三层
        barriers_parts = []
        for label, key in [("技术", "tech_barrier"), ("用户", "user_barrier"), ("商业", "business_barrier")]:
            v = d.get(key) or profile.get(key)
            if v and v != "无（被动采集）":
                barriers_parts.append(f"{label}：{v}")
            elif v == "无（被动采集）" and label == "用户":
                barriers_parts.append("用户：无（被动采集）")
        barriers = " ｜ ".join(barriers_parts)

        timeline = "现在可做" if d.get("timeline_now") else (
            "1-2 年窗口" if d.get("timeline_1_2y") else "3-5 年长线"
        )

        out.append({
            "rank": rank,
            "name": d.get("name", ""),
            "species": _species_label(d.get("species", [])),
            "signals": signals_zh,
            "disease": d.get("disease_display", ""),
            "disease_code": d.get("disease_code", "—"),
            "prevalence": d.get("senior_prevalence"),
            "technical_approach": profile.get("technical_approach", "（技术路线待补充）"),
            "consumerization_reason": consumerization_reason,
            "barriers": barriers,
            "timeline": timeline,
            "composite": round(d.get("composite", 0), 2),
            "evidence_score": round(d.get("evidence_score", 0), 2),
            "code_score": round(d.get("code_score", 0), 2),
            "product_score": round(product_score, 2),
        })
    return out


# ── Section 3: Top 3 推荐 ──────────────────────────────────────────────────


def _top3(directions: list[dict]) -> list[dict]:
    out: list[dict] = []
    for rank, d in enumerate(directions[:3], start=1):
        ff_key = d.get("form_factor", "")
        profile = FORM_FACTOR_PROFILES.get(ff_key, {})
        composite = d.get("composite", 0)
        evidence = d.get("evidence_score", 0)
        code = d.get("code_score", 0)
        product = d.get("product_score", 0)

        # 综合分的贡献拆解：权重 Evidence 35% Code 25% Product 40%
        ev_contrib = evidence * 0.35
        code_contrib = code * 0.25
        prod_contrib = product * 0.40

        # 找主导因子
        contribs = [("Evidence（学术证据）", ev_contrib), ("Code（开源生态）", code_contrib), ("Product（产品化可行性）", prod_contrib)]
        contribs.sort(key=lambda x: x[1], reverse=True)
        dominant = contribs[0][0]

        rationale = (
            f"综合分 {composite:.2f} / 10。"
            f"拆解：Evidence {evidence:.1f}×0.35 + Code {code:.1f}×0.25 + Product {product:.1f}×0.40 "
            f"= {ev_contrib:.2f} + {code_contrib:.2f} + {prod_contrib:.2f}。"
            f"主导维度是 {dominant}（贡献 {max(ev_contrib, code_contrib, prod_contrib):.2f}）。"
            f"判断：{d.get('one_line_judgment') or d.get('interpretability_note', '')}"
        )

        product_form = {
            "form_factor": profile.get("display", ff_key),
            "analogs": profile.get("consumer_analogs", []),
            "maturity": profile.get("sensing_maturity_label", "—"),
            "unit_cost_usd": profile.get("sensor_unit_cost_usd", 0),
        }

        # 与项目的协同点：物种 + 家庭被动采集匹配度
        species_fit = "匹配" if "cat" in d.get("species", []) else "部分匹配（非猫物种）"
        invasive = any([
            d.get("requires_blood_draw"), d.get("requires_electrode"),
            d.get("requires_shaving"), d.get("requires_urine_sample_by_human"),
        ])
        scene_fit = "完全非侵入，符合家庭被动采集" if not invasive else "存在侵入/主动操作，不完全符合家庭场景"
        synergy = f"物种契合度：{species_fit}。场景契合度：{scene_fit}。"

        if d.get("timeline_now"):
            timeline = "**现在适合关注** — 已有成熟消费级原型，可立即启动方向调研与原型验证"
        elif d.get("timeline_1_2y"):
            timeline = "**1-2 年窗口** — 技术基本就绪，待算法/BOM 打磨与临床验证"
        else:
            timeline = "**3-5 年长线** — 核心技术/监管尚未成熟，建议跟踪观察"

        out.append({
            "rank": rank,
            "medal": ["🥇", "🥈", "🥉"][rank - 1] if rank <= 3 else "",
            "name": d.get("name", ""),
            "rationale": rationale,
            "product_form": product_form,
            "synergy": synergy,
            "timeline": timeline,
        })
    return out


# ── Section 4: 结论 ───────────────────────────────────────────────────────


def _conclusion(directions: list[dict], q: QuerySchema) -> str:
    if not directions:
        return (
            "本次调研未能产出具体方向（可能是数据库为空或查询过窄）。"
            "建议先运行数据摄取 `pet-health-radar ingest pubmed`，或调整查询关键词重试。"
        )

    top = directions[:3]
    top_names = [d.get("name", "") for d in top]
    top1_judgment = top[0].get("one_line_judgment", "")

    # 按 timeline_now 筛选可立即启动的方向
    actionable = [d for d in top if d.get("timeline_now")]
    actionable_names = [d.get("name", "") for d in actionable]

    species_label = "、".join(q.species) if q.species else "通用"

    parts = [
        f"针对「{q.raw_query}」这一 {species_label} 家庭健康监测需求，系统筛选出 Top 3 方向："
        f"{'、'.join(top_names)}。",
        f"其中最优方向 Top 1「{top[0].get('name')}」{top1_judgment}。",
    ]
    if actionable_names:
        parts.append(
            f"**现在即可启动的方向**：{'、'.join(actionable_names)} — 这几个方向已有成熟消费级原型，"
            f"对应传感器和 AI 算法在开源社区有大量参考实现，团队可以基于现有硬件栈做快速 MVP 验证。"
        )
    else:
        parts.append("注意：Top 3 中无'现在即可启动'的方向，建议团队跟踪而非立即投入。")

    parts.append(
        "建议按「Top 1 做原型、Top 2/3 做技术预研」的节奏推进，"
        "同时持续用本系统跟踪 PubMed 新发表论文与 GitHub 新开源项目，对新信号和新技术保持敏感。"
    )

    return "\n\n".join(parts)


# ── Section 5: 技术参考（硬件 / AI / GitHub） ──────────────────────────────


def _tech_stack(directions: list[dict]) -> list[dict]:
    out: list[dict] = []
    for d in directions[:3]:
        ff_key = d.get("form_factor", "")
        profile = FORM_FACTOR_PROFILES.get(ff_key, {})
        out.append({
            "direction_name": d.get("name", ""),
            "form_factor": profile.get("display", ff_key),
            "hardware": profile.get("hardware_stack", {}),
            "ai_models": profile.get("ai_models", []),
            "github_refs": profile.get("reference_github", []),
        })
    return out


# ── Markdown 全文渲染 ──────────────────────────────────────────────────────


def _render_markdown(
    q: QuerySchema,
    methodology: dict,
    candidates: list[dict],
    top3: list[dict],
    conclusion: str,
    tech_stack: list[dict],
) -> str:
    lines: list[str] = []

    # Header
    lines.append(f"# 研究报告：{q.raw_query}")
    lines.append("")
    lines.append(f"**物种**：{_species_label(q.species)}　**时间窗**：{methodology['time_window'][0]}–{methodology['time_window'][1]}")
    lines.append("")
    lines.append("---")
    lines.append("")

    # Section 1
    lines.append("## 1. 研究方法")
    lines.append("")
    if methodology.get("warning"):
        lines.append(f"> {methodology['warning']}")
        lines.append("")

    lines.append("### 1.1 查询解析")
    lines.append("")
    lines.append(methodology["query_interpretation"])
    lines.append("")

    lines.append("### 1.2 数据源")
    lines.append("")
    for src in methodology["sources"]:
        lines.append(f"- **{src['name']}** — {src['purpose']}")
    lines.append("")

    # MeSH 词条详情（关键改进：逐条解释）
    if methodology.get("mesh_details"):
        lines.append("### 1.3 MeSH 词条（已归一化）")
        lines.append("")
        lines.append("| 词条 | MeSH ID | 树位置 | 用途 |")
        lines.append("|------|---------|--------|------|")
        for m in methodology["mesh_details"]:
            lines.append(f"| {m['term']} | `{m['id'] or '—'}` | `{m['tree'] or '—'}` | {m['purpose']} |")
        lines.append("")

    # 检索策略子句拆解（关键改进：不只是 raw query）
    lines.append("### 1.4 检索策略拆解")
    lines.append("")
    for s in methodology["strategy_breakdown"]:
        lines.append(f"- **{s['clause']}** — `{s['example']}`")
        lines.append(f"    说明：{s['note']}")
    lines.append("")
    lines.append("**最终拼装后的 PubMed 查询**：")
    lines.append("")
    lines.append(f"```")
    lines.append(methodology["keywords"]["pubmed"])
    lines.append(f"```")
    lines.append("")
    lines.append(f"- **Semantic Scholar 等价查询**：`{methodology['keywords']['semantic']}`")
    lines.append(f"- **arXiv 等价查询**：`{methodology['keywords']['arxiv']}`")
    lines.append("")

    lines.append("### 1.5 筛选条件")
    lines.append("")
    lines.append(f"- 年份范围：{methodology['filters']['year_range']}")
    lines.append(f"- 期刊 Tier 优先：{methodology['filters']['journal_tier']}")
    lines.append(f"- 场景约束：{methodology['filters']['feasibility_filter']}")
    lines.append(f"- 监测模式：{ '、'.join(methodology['monitoring_modes']) }")
    lines.append("")

    lines.append("### 1.6 本地库统计")
    lines.append("")
    s = methodology["stats"]
    lines.append(f"- 本次查询命中：{s['papers_matched']} 篇文献 · {s['repos_matched']} 个仓库")
    lines.append(f"- 本地库总量：{s['papers_in_db']} 篇文献 · {s['repos_in_db']} 个仓库")
    lines.append("")

    # 匹配文献清单（关键改进：真实论文链接）
    matched = methodology.get("matched_papers", [])
    if matched:
        lines.append(f"### 1.7 命中的 {len(matched)} 篇文献（按相关性排序）")
        lines.append("")
        for p in matched:
            title = p["title"] or "（无标题）"
            link_part = f"[PubMed ↗]({p['url']})" if p["url"] else ""
            meta = f"_{p['journal']}_, {p['year']}" if p["year"] else f"_{p['journal']}_"
            lines.append(f"{p['rank']}. **{title}** — {meta} {link_part}")
            if p.get("tldr"):
                lines.append(f"    > {p['tldr']}")
            elif p.get("mesh_terms"):
                lines.append(f"    _MeSH_: {', '.join(p['mesh_terms'])}")
        lines.append("")

    # Section 2
    lines.append(f"## 2. 候选方向梳理（共 {len(candidates)} 个）")
    lines.append("")
    for c in candidates:
        lines.append(f"### 方向 {c['rank']}：{c['name']}")
        lines.append("")
        lines.append(f"- **监测指标**：{'、'.join(c['signals']) if c['signals'] else '（暂无核心信号）'}")
        prev_str = f"（老年患病率 {c['prevalence']:.0%}）" if isinstance(c["prevalence"], (int, float)) else ""
        lines.append(f"- **对应健康问题**：{c['disease']}（{c['disease_code']}）{prev_str}")
        lines.append(f"- **当前技术路线**：{c['technical_approach']}")
        lines.append(f"- **消费化潜力**：{c['consumerization_reason']}")
        lines.append(f"- **落地障碍**：{c['barriers']}")
        lines.append(f"- **时间线**：{c['timeline']}")
        lines.append(f"- **评分**：综合 {c['composite']} ｜ Evidence {c['evidence_score']} ｜ Code {c['code_score']} ｜ Product {c['product_score']}")
        lines.append("")

    # Section 3
    lines.append("## 3. Top 3 推荐方向")
    lines.append("")
    for t in top3:
        lines.append(f"### {t['medal']} Top {t['rank']}：{t['name']}")
        lines.append("")
        lines.append(f"**排序理由**：{t['rationale']}")
        lines.append("")
        pf = t["product_form"]
        analogs_str = f"（对标 {'、'.join(pf['analogs'][:3])}）" if pf["analogs"] else ""
        lines.append(f"**产品形态建议**：{pf['form_factor']} {analogs_str} ｜ 成熟度：{pf['maturity']} ｜ 单位 BOM 约 ${pf['unit_cost_usd']}")
        lines.append("")
        lines.append(f"**与项目协同点**：{t['synergy']}")
        lines.append("")
        lines.append(f"**建议时间线**：{t['timeline']}")
        lines.append("")

    # Section 4
    lines.append("## 4. 结论")
    lines.append("")
    lines.append(conclusion)
    lines.append("")

    # Appendix: Tech Stack
    lines.append("## 附录 A：技术参考（Top 3 方向对应硬件 / AI / 工程）")
    lines.append("")
    for ts in tech_stack:
        lines.append(f"### {ts['direction_name']}（形态：{ts['form_factor']}）")
        lines.append("")
        hw = ts["hardware"]
        if hw:
            lines.append("**硬件载体**")
            if hw.get("sensors"):
                lines.append(f"- 传感器：{'、'.join(hw['sensors'])}")
            if hw.get("mcu"):
                lines.append(f"- MCU：{hw['mcu']}")
            if hw.get("connectivity"):
                lines.append(f"- 连接：{hw['connectivity']}")
            if hw.get("power"):
                lines.append(f"- 供电：{hw['power']}")
            lines.append("")
        if ts["ai_models"]:
            lines.append("**AI 模型 / 算法**")
            for m in ts["ai_models"]:
                lines.append(f"- **{m['name']}** — {m['purpose']}")
            lines.append("")
        if ts["github_refs"]:
            lines.append("**GitHub 工程参考**")
            for g in ts["github_refs"]:
                lines.append(f"- [{g['repo']}](https://github.com/{g['repo']}) — {g['desc']}")
            lines.append("")

    lines.append("---")
    lines.append("")
    lines.append("_由 Pet Health Radar · L6 研究报告合成器自动生成。_")

    return "\n".join(lines)


# ── 主入口 ─────────────────────────────────────────────────────────────────


def synthesize(
    q: QuerySchema,
    papers: list,
    repos: list,
    directions: list[dict],
    db_totals: dict | None = None,
) -> dict[str, Any]:
    """合成一份完整研究报告。

    `directions` 应该是经过 L4 打分合成的 scored directions（含 composite/evidence/code/product 分）。
    `db_totals` 可选，形如 {"papers": N, "repos": M} — 库总量统计，区别于本次查询命中数。
    """
    methodology = _methodology(q, papers, repos, db_totals)
    candidates = _candidates(directions)
    top3 = _top3(directions)
    conclusion = _conclusion(directions, q)
    tech_stack = _tech_stack(directions)

    markdown = _render_markdown(q, methodology, candidates, top3, conclusion, tech_stack)

    return {
        "methodology": methodology,
        "candidates": candidates,
        "top3": top3,
        "conclusion": conclusion,
        "tech_stack": tech_stack,
        "markdown": markdown,
    }

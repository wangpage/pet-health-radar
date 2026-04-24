"""L5 漏斗报告装配 · Top-N direction → Markdown

支持三种格式：
  funnel  - 详细方向简报（默认），每个 direction 渲染 direction_brief.j2
  brief   - 2-3 段纯文本摘要，适合快速阅读
  table   - Markdown 表格，一行一方向，适合比较
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from ..config import settings
from .citation_guard import GuardedRenderer

TEMPLATES_DIR = Path(__file__).parent / "templates"

ReportFormat = Literal["funnel", "brief", "table"]


def _pick_top3(scored: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """按 composite 排序 + form_factor 多样性硬约束。"""
    sorted_list = sorted(scored, key=lambda d: d.get("composite", 0), reverse=True)
    picked: list[dict[str, Any]] = []
    seen_form: set[str] = set()
    for d in sorted_list:
        ff = d.get("form_factor") or "unknown"
        if len(picked) < 2:
            picked.append(d)
            seen_form.add(ff)
            continue
        # 第三个必须引入一种新 form factor
        if len(picked) == 2 and ff in seen_form:
            continue
        picked.append(d)
        if len(picked) == 3:
            break
    # 若 form factor 太单一凑不满，退让
    for d in sorted_list:
        if len(picked) >= 3:
            break
        if d not in picked:
            picked.append(d)
    return picked[:3]


def _render_brief(user_query: str, scored_directions: list[dict[str, Any]]) -> str:
    """简洁摘要格式：2-3 段，无评分细节，适合快速阅读。"""
    top3 = _pick_top3(scored_directions)
    lines: list[str] = [
        f"# {user_query} · 调研摘要",
        "",
        f"分析了 **{len(scored_directions)}** 个候选方向，推荐 Top {len(top3)}：",
        "",
    ]
    for i, d in enumerate(top3, start=1):
        composite = d.get("composite", 0)
        lines.append(
            f"**{i}. {d.get('name', '—')}**"
            f"（综合分 {composite:.1f}/10 · {d.get('form_factor', '')}）"
        )
        lines.append(f"> {d.get('one_line_judgment', '—')}")
        lines.append("")
        lines.append(f"- **疾病关联**: {d.get('disease_display', '—')}"
                     f"（老年宠物患病率 {d.get('senior_prevalence') or '未知'}）")
        lines.append(f"- **场景逻辑**: {d.get('form_factor_rationale', '—')}")
        lines.append(f"- **主要障碍**: {d.get('tech_barrier', '—')}")
        lines.append(f"- **已有参考产品**: {', '.join(d.get('consumer_analogs') or []) or '尚无'}")
        lines.append("")
    return "\n".join(lines)


def _render_table(user_query: str, scored_directions: list[dict[str, Any]]) -> str:
    """表格格式：每行一方向，适合多方向横向比较。"""
    # 按 composite 降序排列
    sorted_dirs = sorted(scored_directions, key=lambda d: d.get("composite", 0), reverse=True)
    lines: list[str] = [
        f"# {user_query} · 方向比较表",
        "",
        f"> 共 {len(sorted_dirs)} 个候选方向，按综合分降序排列。",
        "",
        "| # | 方向 | 疾病 | Form Factor | 综合分 | Evidence | Code | Product | 时间线 | 一句话判断 |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for i, d in enumerate(sorted_dirs, start=1):
        timeline = (
            "现在"
            if d.get("timeline_now")
            else ("1-2年" if d.get("timeline_1_2y") else "3-5年")
        )
        lines.append(
            f"| {i} "
            f"| {d.get('name', '—')} "
            f"| {d.get('disease_display', '—')} "
            f"| {d.get('form_factor', '—')} "
            f"| **{d.get('composite', 0):.2f}** "
            f"| {d.get('evidence_score', 0):.1f} "
            f"| {d.get('code_score', 0):.1f} "
            f"| {d.get('product_score', 0):.1f} "
            f"| {timeline} "
            f"| {d.get('one_line_judgment', '—')} |"
        )
    return "\n".join(lines)


def render_report(
    user_query: str,
    scored_directions: list[dict[str, Any]],
    known_dois: dict[str, str],
    known_repos: dict[str, str],
    fmt: ReportFormat = "funnel",
    templates_dir: Path = TEMPLATES_DIR,
) -> str:
    """渲染报告，支持 funnel / brief / table 三种格式。

    known_dois / known_repos 是 citation_guard 的白名单（仅 funnel 格式使用）。
    """
    if fmt == "brief":
        return _render_brief(user_query, scored_directions)
    if fmt == "table":
        return _render_table(user_query, scored_directions)

    # funnel（默认）
    renderer = GuardedRenderer(templates_dir, known_dois, known_repos)
    top3 = _pick_top3(scored_directions)

    sections: list[str] = [
        f"# 调研简报 · {user_query}",
        "",
        f"> 自动生成。候选方向 {len(scored_directions)} 个，Top-3 推荐如下。",
        "",
    ]
    for d in top3:
        sections.append(renderer.render("direction_brief.j2", direction=d))
        sections.append("\n---\n")

    tail = scored_directions[3:5] if len(scored_directions) > 3 else []
    if tail:
        sections.append("## 其他值得关注的候选\n")
        sections.append("| # | 方向 | composite | 一句话判断 |\n|---|---|---|---|")
        for i, d in enumerate(tail, start=4):
            sections.append(
                f"| {i} | {d.get('name', '')} | {d.get('composite', 0):.2f} "
                f"| {d.get('one_line_judgment', '—')} |"
            )

    return "\n".join(sections)


def save_report(md: str, filename: str) -> Path:
    settings.references_dir.parent  # ensure ROOT exists; references_dir is under ROOT
    out_dir = Path(__file__).resolve().parents[3] / "examples"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / filename
    out_path.write_text(md)
    return out_path

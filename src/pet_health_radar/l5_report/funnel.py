"""L5 漏斗报告装配 · Top-N direction → Markdown brief

MVP 范围：
  - 拿 L4 已经打分完的 DirectionScore 列表
  - 强制 Top-3 来自至少 2 种 form_factor（ARCHITECTURE.md §2 L5）
  - 每个 direction 渲染一份 brief，最后拼成一份 overview
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ..config import settings
from .citation_guard import GuardedRenderer

TEMPLATES_DIR = Path(__file__).parent / "templates"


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


def render_report(
    user_query: str,
    scored_directions: list[dict[str, Any]],
    known_dois: dict[str, str],
    known_repos: dict[str, str],
    templates_dir: Path = TEMPLATES_DIR,
) -> str:
    """渲染一份"Top-3 方向简报 + 候选 Top-5 列表"的完整 brief。

    known_dois / known_repos 是 citation_guard 的白名单。
    """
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

    # 候选 Top-4..5 以简表形式追加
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

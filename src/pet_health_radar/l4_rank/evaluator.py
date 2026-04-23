"""通用加权评分器 · 读 scoring/*.yaml，输出可解释的 ScoreBreakdown

ENGINEERING.md §C6 + P4。
每个子分数都附：raw_value / normalized / weight / contribution / explanation / source。
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel


class ScoreBreakdown(BaseModel):
    factor: str
    raw_value: float
    normalized: float
    weight: float
    contribution: float
    explanation: str
    source: str = "unknown"


SAFE_FUNCS = {
    "log": math.log,
    "log10": math.log10,
    "sqrt": math.sqrt,
    "min": min,
    "max": max,
    "abs": abs,
    "clip": lambda x, lo, hi: max(lo, min(hi, x)),
}


def _get_dotted(subject: dict[str, Any] | Any, path: str) -> Any:
    """subject.foo.bar 或 dict 嵌套。不存在返回 0."""
    cur: Any = subject
    for key in path.split("."):
        if isinstance(cur, dict):
            cur = cur.get(key)
        else:
            cur = getattr(cur, key, None)
        if cur is None:
            return 0
    if isinstance(cur, bool):
        return 1.0 if cur else 0.0
    return cur


def _eval_transform(expr: str, x: float) -> float:
    """安全执行 transform。仅暴露 SAFE_FUNCS + x。"""
    return float(eval(expr, {"__builtins__": {}}, {"x": x, **SAFE_FUNCS}))  # noqa: S307


def _eval_when(expr: str, subject: dict[str, Any] | Any) -> bool:
    """hard_penalties.when 表达式：允许 subject.foo 形式。"""
    ctx: dict[str, Any] = {"__builtins__": {}, **SAFE_FUNCS}

    class Ns:
        def __init__(self, inner):
            self._inner = inner

        def __getattr__(self, name):
            return _get_dotted(self._inner, name)

    top = (
        ("direction", "paper", "repo")
        if isinstance(subject, dict)
        else ("direction", "paper", "repo")
    )
    for n in top:
        ctx[n] = Ns(subject.get(n) if isinstance(subject, dict) else subject)
    try:
        return bool(eval(expr, ctx))  # noqa: S307
    except Exception:
        return False


def evaluate(spec_path: Path, subject: Any) -> tuple[float, list[ScoreBreakdown]]:
    """对一个 subject（Paper / Repo / Direction dict）求某一线分数。

    返回 (total_0_to_10, breakdown_list)。
    """
    spec = yaml.safe_load(Path(spec_path).read_text())
    breakdown: list[ScoreBreakdown] = []

    for f in spec["factors"]:
        raw = _get_dotted(subject, f["extractor"])
        try:
            raw_f = float(raw)
        except (TypeError, ValueError):
            raw_f = 0.0
        transform = f.get("transform", "x")
        normalized = _eval_transform(transform, raw_f)
        normalized = max(0.0, min(10.0, normalized))
        breakdown.append(
            ScoreBreakdown(
                factor=f["id"],
                raw_value=raw_f,
                normalized=normalized,
                weight=float(f["weight"]),
                contribution=normalized * float(f["weight"]),
                explanation=f.get("explainer", "").strip(),
                source=str(_get_dotted(subject, "_source_ref") or "unknown"),
            )
        )

    # hard_penalties：允许 set_to / max_value / multiply
    for p in spec.get("hard_penalties", []) or []:
        if not _eval_when(p["when"], subject):
            continue
        for b in breakdown:
            if b.factor != p["factor"]:
                continue
            if "set_to" in p:
                b.normalized = float(p["set_to"])
            if "max_value" in p:
                b.normalized = min(b.normalized, float(p["max_value"]))
            if "multiply" in p:
                b.normalized *= float(p["multiply"])
            b.contribution = b.normalized * b.weight
            b.explanation += f" [hard_penalty: {p.get('reason', '')}]"

    total = sum(b.contribution for b in breakdown)
    return total, breakdown

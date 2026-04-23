"""三线合成 · evidence / code / product → composite

ARCHITECTURE.md §4.4。权重在 scoring/composite.yaml。
"""

from __future__ import annotations

import yaml
from pydantic import BaseModel

from ..config import settings
from .evaluator import ScoreBreakdown


class DirectionScore(BaseModel):
    direction_id: str
    evidence_score: float
    code_score: float
    product_score: float
    composite: float
    evidence_breakdown: list[ScoreBreakdown] = []
    code_breakdown: list[ScoreBreakdown] = []
    product_breakdown: list[ScoreBreakdown] = []


def _weights() -> dict[str, float]:
    path = settings.scoring_dir / "composite.yaml"
    if not path.exists():
        # 默认权重，ARCHITECTURE.md §4.4
        return {"evidence_score": 0.40, "code_score": 0.25, "product_score": 0.35}
    data = yaml.safe_load(path.read_text()) or {}
    return data.get("composite", {}).get("weights", {})


def compose_direction_score(
    direction_id: str,
    evidence: tuple[float, list[ScoreBreakdown]],
    code: tuple[float, list[ScoreBreakdown]],
    product: tuple[float, list[ScoreBreakdown]],
) -> DirectionScore:
    w = _weights()
    composite = (
        evidence[0] * w.get("evidence_score", 0.40)
        + code[0] * w.get("code_score", 0.25)
        + product[0] * w.get("product_score", 0.35)
    )
    return DirectionScore(
        direction_id=direction_id,
        evidence_score=evidence[0],
        code_score=code[0],
        product_score=product[0],
        composite=composite,
        evidence_breakdown=evidence[1],
        code_breakdown=code[1],
        product_breakdown=product[1],
    )

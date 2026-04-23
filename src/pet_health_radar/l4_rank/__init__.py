"""L4 质量评估层 · 三线打分

ARCHITECTURE.md §2 L4 + ENGINEERING.md §C6。
evaluator.py 是通用加权器（60 行），scoring/*.yaml 是权重表。修权重不改代码。
"""

from .compose import compose_direction_score
from .evaluator import ScoreBreakdown, evaluate

__all__ = ["evaluate", "ScoreBreakdown", "compose_direction_score"]

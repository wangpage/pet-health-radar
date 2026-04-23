"""L1 语义理解层 · 自然语言 → QuerySchema

ARCHITECTURE.md §2 L1。
关键设计：QuerySchema 同时是 prompt 约束、解析器、校验器（ENGINEERING.md P2）。
"""

from .parser import parse
from .schema import ConditionSpec, QuerySchema

__all__ = ["parse", "QuerySchema", "ConditionSpec"]

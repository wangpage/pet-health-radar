"""L2 文献检索层 · 只读本地库

ARCHITECTURE.md §1.5 invariant：L2 不打外部 API。
若本地库命中不足，走 semantic_scholar.search 补盲 → 数据入 L0 → 重查。
"""

from .query import query_papers
from .translate import query_to_pubmed, query_to_semantic_query

__all__ = ["query_papers", "query_to_pubmed", "query_to_semantic_query"]

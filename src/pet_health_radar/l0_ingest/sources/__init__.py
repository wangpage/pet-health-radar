"""数据源包 · 一个文件一个源。

每个源遵守 ENGINEERING.md P1 Resource-as-Function 模式：
  - 暴露一个 ingest(since=...) 函数
  - 归一化为 store.Paper / store.Repo 后 yield 或批量 upsert
  - 幂等：primary_key 冲突 → merge，不 append

v2 迁移到 dlt @resource 时，现有 ingest() 函数直接包 @dlt.resource 即可。
"""

from . import arxiv, github, huggingface, paperswithcode, pubmed, rss, semantic_scholar

__all__ = [
    "pubmed",
    "arxiv",
    "semantic_scholar",
    "paperswithcode",
    "github",
    "huggingface",
    "rss",
]

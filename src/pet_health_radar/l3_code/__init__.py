"""L3 仓库/模型发现层 · 把"学术方向"落到可跑代码

ARCHITECTURE.md §2 L3。
数据已由 L0 灌入本地库；本层只做健康度字段抽取 + paper↔repo 映射。
"""

from .github_health import extract_health_metrics
from .linker import link_top_repos_for

__all__ = ["extract_health_metrics", "link_top_repos_for"]

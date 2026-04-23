"""OpportunityCard · L4 → L5 内部数据契约

设计参考 `/Users/page/.codex/docs/cat-health-monitoring-skill-architecture.md` §5.1。

作用：取代 pipeline.py 里的 ad-hoc direction dict，让 L4 打分结果到 L5 渲染
之间的数据流有显式 schema，配合 ENGINEERING.md §4 跨层 invariant "所有内部数据流
也必须过 Pydantic"。
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

Verdict = Literal["consumer_ready", "research_valuable_but_hard", "low_single_value"]
Timeline = Literal["now", "1-2y", "3-5y", "defer"]


class ApproachSummary(BaseModel):
    """一个方向下的一条技术路线。"""

    title: str
    top_paper_doi: Optional[str] = None
    top_paper_pmid: Optional[str] = None
    description: str
    top_repo: Optional[str] = None


class OpportunityCard(BaseModel):
    """一个候选方向的完整评估卡片。L4 填完后交给 L5 渲染。"""

    # 基本信息
    direction_id: str = Field(description="稳定 id，和 ground_truth/ckd.yaml 对齐")
    name: str
    species: list[str] = Field(default_factory=lambda: ["cat"])
    form_factor: str
    sensing: list[str] = Field(default_factory=list)

    # 健康关联
    core_signals: list[str] = Field(default_factory=list)
    aux_signals: list[str] = Field(default_factory=list)
    primary_diseases: list[str] = Field(default_factory=list)
    disease_display: str = ""
    disease_code: str = "—"
    senior_prevalence: Optional[float] = None
    early_detection_months: Optional[int] = None

    # 技术路线 + 证据
    approaches: list[ApproachSummary] = Field(default_factory=list)
    linked_pubmed_ids: list[str] = Field(default_factory=list)

    # 打分（来自 L4）
    evidence_score: float = 0.0
    code_score: float = 0.0
    product_score: float = 0.0
    composite: float = 0.0

    # 评分拆解的 top 因子（L5 模板用）
    top_evidence_factor: str = ""
    top_code_factor: str = ""
    top_product_factor: str = ""

    # 产品化判断
    sensing_maturity_label: str = ""
    sensing_maturity_score: float = 0.0
    consumer_analogs: list[str] = Field(default_factory=list)
    form_factor_rationale: str = ""
    tech_barrier: str = ""
    user_barrier: str = ""
    business_barrier: str = ""

    verdict: Optional[Verdict] = None
    verdict_rationale: str = ""
    blocking_risks: list[str] = Field(default_factory=list)

    # 时间线
    timeline_now: bool = False
    timeline_1_2y: bool = False
    timeline_3_5y: bool = False
    timeline: Timeline = "defer"

    one_line_judgment: str = ""

    def as_template_ctx(self) -> dict:
        """序列化成 Jinja2 模板吃的 dict。保持对 direction_brief.j2 的兼容。"""
        return self.model_dump()

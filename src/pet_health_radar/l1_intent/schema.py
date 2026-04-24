"""QuerySchema Pydantic 模型 · L1 → L2 唯一接口契约

对应 ARCHITECTURE.md L1 的 Query Schema YAML。
模糊症状必须 emit clarification_question，不允许 LLM 瞎猜。
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

Species = Literal["cat", "dog", "rabbit", "bird", "small_mammal", "reptile", "universal"]
FormFactor = Literal["wearable", "ambient", "litterbox", "bowl", "implant", "collar"]
SensingMode = Literal["vision", "imu", "ppg", "optical", "weight", "temperature", "audio"]


class ConditionSpec(BaseModel):
    primary: Optional[str] = Field(
        default=None,
        description="规范化疾病名。留 None 表示用户没提具体疾病，走 broad 检索",
    )
    mesh_terms: list[str] = Field(default_factory=list)
    is_vague: bool = Field(
        default=False,
        description="用户说法太模糊（例如'好像瘦了'）时置 True",
    )
    clarification_question: Optional[str] = None

    @model_validator(mode="after")
    def _require_clarify_if_vague(self):
        if self.is_vague and not self.clarification_question:
            raise ValueError(
                "Vague symptom detected but no clarification_question provided. "
                "L1 prompt must ask user rather than guess."
            )
        return self


class ProductConstraint(BaseModel):
    price_tier: Literal["consumer", "prosumer", "medical"] = "consumer"
    form_factor: list[FormFactor] = Field(default_factory=list)
    non_invasive_required: bool = True


class EvidenceFilter(BaseModel):
    min_level: Literal[
        "opinion", "review", "case_series", "cohort", "rct", "meta_analysis"
    ] = "cohort"
    exclude: list[str] = Field(default_factory=lambda: ["case_report"])


class QuerySchema(BaseModel):
    """L1 输出、L2 输入。唯一对外结构。"""

    species: list[Species] = Field(default_factory=lambda: ["cat"])
    domain: Literal["veterinary_health"] = "veterinary_health"
    condition: ConditionSpec = Field(default_factory=ConditionSpec)
    monitoring_mode: list[Literal["non_invasive", "invasive", "home_setting", "clinic_setting"]] = (
        Field(default_factory=lambda: ["non_invasive", "home_setting"])
    )
    sensing_hint: Optional[list[SensingMode]] = None
    time_window: tuple[int, int] = (2020, 2026)
    evidence_filter: EvidenceFilter = Field(default_factory=EvidenceFilter)
    product_constraint: ProductConstraint = Field(default_factory=ProductConstraint)
    output_format: Literal["funnel_report", "brief", "table"] = "funnel_report"

    raw_query: str = Field(default="", description="用户原文，透传给 L5 用于 raw_abstract 引用")

    @field_validator("time_window")
    @classmethod
    def _valid_window(cls, v):
        lo, hi = v
        if lo > hi:
            raise ValueError("time_window[0] must be <= time_window[1]")
        return v

"""instructor + Anthropic Claude · 自然语言 → QuerySchema

ENGINEERING.md P2 Schema-First Output。
测试环境可通过 parse(..., _fake=QuerySchema(...)) 跳过 LLM 调用。
"""

from __future__ import annotations

import logging
from typing import Optional

from ..config import settings
from .mesh_mapper import mesh_for
from .schema import ConditionSpec, QuerySchema

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a veterinary research query parser.

Your job: convert one natural-language question about animal health into a strict
QuerySchema object.

Rules:
1. Always include species (default "cat" if unspecified).
2. If the user's symptom is VAGUE (e.g. "my cat seems thin", "something is off"),
   set condition.is_vague=True AND emit a clarification_question. Do NOT guess
   a specific disease.
3. condition.primary must be a concrete disease name from the references when
   unambiguous; otherwise leave null.
4. monitoring_mode: if the user mentions "home", "non-invasive", mark accordingly.
5. time_window: default (2020, 2026) unless the user specifies years.
6. Keep the original user text in raw_query for downstream citation.

Return ONLY the QuerySchema structure; no commentary."""


def _enrich_mesh(schema: QuerySchema, user_input: str) -> QuerySchema:
    """启发式：如果 LLM 没填 mesh_terms，用本地 mesh_mapper 补。"""
    if not schema.condition.mesh_terms:
        phrases = [p for p in user_input.replace("，", ",").split() if len(p) > 1]
        # 简单分词：中文按空白/标点粗分即可
        terms = mesh_for(phrases + [user_input])
        schema.condition.mesh_terms = terms
    return schema


def _fallback_parse(user_input: str) -> QuerySchema:
    """无 LLM key 时的保底：全量走 mesh_mapper + 默认字段。

    失去了 clarify vague 的能力，但至少不崩。
    CLI/测试环境用。
    """
    schema = QuerySchema(raw_query=user_input)
    # 按空白分词 + 整句同查，覆盖"慢性肾病"这种中文复合词
    tokens = [t for t in user_input.replace("，", " ").replace(",", " ").split() if t]
    schema.condition = ConditionSpec(
        mesh_terms=mesh_for(tokens + [user_input]),
    )
    return schema


def parse(user_input: str, _fake: Optional[QuerySchema] = None) -> QuerySchema:
    """主入口。测试传 _fake 绕过 LLM。"""
    if _fake is not None:
        return _fake

    if not settings.qwen_api_key:
        log.warning("No qwen_api_key; falling back to rule-based parse")
        return _fallback_parse(user_input)

    import instructor
    import openai

    client = instructor.from_openai(
        openai.OpenAI(api_key=settings.qwen_api_key, base_url=settings.qwen_base_url)
    )
    schema = client.chat.completions.create(
        model=settings.qwen_model,
        max_tokens=2000,
        response_model=QuerySchema,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_input},
        ],
    )
    schema.raw_query = user_input
    return _enrich_mesh(schema, user_input)

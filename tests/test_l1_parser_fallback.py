"""L1 parser fallback 路径 · 无 LLM key 时仍能产出合规 QuerySchema"""

from __future__ import annotations

import yaml
from pathlib import Path

from pet_health_radar.l1_intent import parse
from pet_health_radar.l1_intent.schema import ConditionSpec, QuerySchema


def test_fallback_produces_valid_schema(no_api_keys):
    q = parse("猫 慢性肾病 家庭监测")
    assert isinstance(q, QuerySchema)
    assert "cat" in q.species
    assert q.raw_query == "猫 慢性肾病 家庭监测"


def test_fake_injection_bypasses_llm():
    fake = QuerySchema(
        raw_query="test",
        species=["cat"],
        condition=ConditionSpec(primary="obesity"),
    )
    got = parse("anything", _fake=fake)
    assert got is fake


def test_vague_must_clarify_via_validator():
    import pytest

    with pytest.raises(ValueError, match="clarification"):
        ConditionSpec(is_vague=True, clarification_question=None)


def test_all_golden_queries_parse_without_crash(no_api_keys):
    path = Path(__file__).parent / "fixtures" / "golden_queries.yaml"
    cases = yaml.safe_load(path.read_text())
    for case in cases:
        q = parse(case["input"])
        assert isinstance(q, QuerySchema)
        assert q.raw_query == case["input"]

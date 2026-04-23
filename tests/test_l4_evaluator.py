"""L4 通用加权器 · 能读 YAML + 支持 hard_penalties"""

from __future__ import annotations

from pathlib import Path

import yaml

from pet_health_radar.l4_rank.compose import compose_direction_score
from pet_health_radar.l4_rank.evaluator import evaluate


def _write(tmp_path: Path, name: str, spec: dict) -> Path:
    p = tmp_path / name
    p.write_text(yaml.safe_dump(spec))
    return p


def test_evaluator_basic_weighting(tmp_path):
    spec = {
        "version": 1,
        "score_name": "toy",
        "factors": [
            {"id": "a", "weight": 0.6, "extractor": "direction.a", "transform": "x"},
            {"id": "b", "weight": 0.4, "extractor": "direction.b", "transform": "x * 2"},
        ],
    }
    path = _write(tmp_path, "toy.yaml", spec)
    total, br = evaluate(path, {"direction": {"a": 5, "b": 3}})
    # a: 5 * 0.6 = 3.0; b: min(6, 10) * 0.4 = 2.4 → 5.4
    assert abs(total - 5.4) < 1e-6
    assert len(br) == 2
    assert br[0].raw_value == 5
    assert br[0].contribution == 3.0


def test_evaluator_clips_to_0_10(tmp_path):
    spec = {
        "version": 1,
        "score_name": "toy",
        "factors": [
            {"id": "a", "weight": 1.0, "extractor": "direction.a", "transform": "x * 100"},
        ],
    }
    path = _write(tmp_path, "toy.yaml", spec)
    total, br = evaluate(path, {"direction": {"a": 5}})
    assert br[0].normalized == 10.0
    assert total == 10.0


def test_hard_penalty_set_to(tmp_path):
    spec = {
        "version": 1,
        "score_name": "toy",
        "factors": [
            {"id": "core", "weight": 1.0, "extractor": "direction.core", "transform": "x"},
        ],
        "hard_penalties": [
            {"when": "direction.blocker", "factor": "core", "set_to": 0, "reason": "blocked"},
        ],
    }
    path = _write(tmp_path, "toy.yaml", spec)
    total, br = evaluate(path, {"direction": {"core": 9, "blocker": True}})
    assert br[0].normalized == 0
    assert "blocked" in br[0].explanation
    assert total == 0


def test_real_scoring_yamls_parse():
    """Wave 0 的三份 scoring/*.yaml 必须能加载并解析."""
    from pet_health_radar.config import settings

    for name in ["evidence_score.yaml", "code_score.yaml", "product_score.yaml"]:
        data = yaml.safe_load((settings.scoring_dir / name).read_text())
        assert data["version"] >= 1, f"{name} version must be >= 1"
        assert isinstance(data["factors"], list) and data["factors"]
        weights_sum = sum(f["weight"] for f in data["factors"])
        assert abs(weights_sum - 1.0) < 1e-6, f"{name} weights sum to {weights_sum}"


def test_compose_uses_composite_yaml():
    ds = compose_direction_score(
        "test",
        evidence=(8.0, []),
        code=(5.0, []),
        product=(7.0, []),
    )
    # 默认权重 0.40/0.25/0.35
    expected = 8 * 0.40 + 5 * 0.25 + 7 * 0.35
    assert abs(ds.composite - expected) < 1e-6

"""回归测试 · paper_adapter / repo_adapter / direction_generator

覆盖三个新模块的核心计算逻辑；全部不依赖外部 API 或本地库数据。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from pet_health_radar.l4_rank.paper_adapter import (
    PaperScoringContext,
    _infer_evidence_level,
)
from pet_health_radar.l4_rank.repo_adapter import RepoScoringContext
from pet_health_radar.l5_report.direction_generator import generate_directions

SCORING_DIR = Path(__file__).parent.parent / "scoring"


# ──────────────────────────────────────────────────────────────────────────────
# Mock helpers
# ──────────────────────────────────────────────────────────────────────────────


class _Paper:
    """Mock Paper object，覆盖 PaperScoringContext 所需字段。"""

    doi = "10.1111/jvim.12345"
    title = "Longitudinal cohort study of chronic kidney disease in cats"
    abstract = "A prospective study over 5 years..."
    journal = "Journal of Veterinary Internal Medicine"
    journal_issn = "0891-6640"
    evidence_level = None  # 故意留 None，测推断路径
    citations = 200
    year = 2022
    mesh_terms = ["Renal Insufficiency, Chronic", "Cats", "Biomarkers"]
    species_tags = ["cat"]
    semantic_tldr = None
    code_url = None
    first_author_surname = "Smith"


class _Repo:
    """Mock Repo object，覆盖 RepoScoringContext 所需字段。"""

    full_name = "catlab/ckd-detection"
    stars_last_90d = 80
    commit_count_90d = 45
    has_pretrained = True
    has_demo = False
    closed_issues_90d = 12
    open_issues = 20
    contributor_count = 7
    license = "MIT"
    last_commit_at = datetime.now(timezone.utc) - timedelta(days=10)


# ──────────────────────────────────────────────────────────────────────────────
# _infer_evidence_level
# ──────────────────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "title, abstract, expected",
    [
        (
            "A systematic review and meta-analysis of feline CKD biomarkers",
            "We pooled 20 studies...",
            "meta_analysis",
        ),
        (
            "Randomized controlled trial of dietary intervention in cats",
            "Placebo-controlled double-blind design...",
            "rct",
        ),
        (
            "Prospective cohort study of weight loss in senior cats",
            "Longitudinal observational study...",
            "cohort",
        ),
        (
            "Case report: urethral obstruction in a young male cat",
            "We report a clinical case of...",
            "case_series",
        ),
        (
            "A review of current evidence for feline hyperthyroidism treatment",
            "This review of the literature summarizes...",
            "review",
        ),
        (
            "Editor's perspective on feline nutrition",
            "In our opinion this approach may work.",
            "opinion",
        ),
    ],
)
def test_infer_evidence_level(title, abstract, expected):
    assert _infer_evidence_level(title, abstract) == expected


# ──────────────────────────────────────────────────────────────────────────────
# PaperScoringContext
# ──────────────────────────────────────────────────────────────────────────────


def test_paper_context_journal_tier():
    ctx = PaperScoringContext(_Paper())
    # JVIM ISSN 0891-6640 → tier 9
    assert ctx.journal_tier == 9.0


def test_paper_context_evidence_level_inferred():
    # evidence_level=None + title says "cohort study" → inferred as cohort (score 7)
    ctx = PaperScoringContext(_Paper())
    assert ctx.evidence_level_score == 7.0


def test_paper_context_evidence_level_explicit():
    p = _Paper()
    p.evidence_level = "meta_analysis"
    ctx = PaperScoringContext(p)
    assert ctx.evidence_level_score == 10.0


def test_paper_context_citations_per_year():
    p = _Paper()
    p.citations = 200
    p.year = 2022
    ctx = PaperScoringContext(p)
    now = datetime.now().year
    expected = 200 / max(1, now - 2022 + 1)
    assert abs(ctx.citations_per_year - expected) < 0.01


def test_paper_context_years_since_pub():
    p = _Paper()
    p.year = 2020
    ctx = PaperScoringContext(p)
    assert ctx.years_since_pub == datetime.now().year - 2020


def test_paper_context_mesh_jaccard_with_query():
    ctx = PaperScoringContext(
        _Paper(), query_mesh_terms=["Renal Insufficiency, Chronic", "Cats"]
    )
    # paper has {"renal insufficiency, chronic", "cats", "biomarkers"}
    # query has {"renal insufficiency, chronic", "cats"}
    # intersection=2, union=3 → 2/3
    assert abs(ctx.mesh_jaccard_with_query - 2 / 3) < 0.01


def test_paper_context_mesh_jaccard_no_query():
    ctx = PaperScoringContext(_Paper(), query_mesh_terms=[])
    assert ctx.mesh_jaccard_with_query == 0.5  # 中性分


def test_paper_context_is_retracted_always_false():
    assert PaperScoringContext(_Paper()).is_retracted is False


def test_paper_context_full_evidence_score():
    """端到端：evidence_score.yaml 打分不崩，且值在 [0, 10]。"""
    from pet_health_radar.l4_rank.evaluator import evaluate

    ctx = PaperScoringContext(_Paper(), query_mesh_terms=["Renal Insufficiency, Chronic"])
    score, breakdown = evaluate(SCORING_DIR / "evidence_score.yaml", {"paper": ctx})
    assert 0.0 <= score <= 10.0
    assert len(breakdown) == 5  # evidence_score.yaml 有 5 个因子
    assert all(0.0 <= b.normalized <= 10.0 for b in breakdown)


# ──────────────────────────────────────────────────────────────────────────────
# RepoScoringContext
# ──────────────────────────────────────────────────────────────────────────────


def test_repo_context_issue_close_rate():
    ctx = RepoScoringContext(_Repo())
    # 12 / (20 + 1) ≈ 0.571
    assert abs(ctx.issue_close_rate_90d - 12 / 21) < 0.001


def test_repo_context_license_score_mit():
    ctx = RepoScoringContext(_Repo())
    assert ctx.license_score == 10  # MIT → 10


def test_repo_context_license_score_unknown():
    r = _Repo()
    r.license = None
    ctx = RepoScoringContext(r)
    assert ctx.license_score == 0


def test_repo_context_non_author_contributors():
    ctx = RepoScoringContext(_Repo())
    assert ctx.non_author_contributors == 6  # 7 - 1


def test_repo_context_last_commit_days_ago_recent():
    ctx = RepoScoringContext(_Repo())
    assert ctx.last_commit_days_ago <= 15  # committed 10 days ago


def test_repo_context_last_commit_days_ago_unknown():
    r = _Repo()
    r.last_commit_at = None
    ctx = RepoScoringContext(r)
    assert ctx.last_commit_days_ago == 9999


def test_repo_context_hard_penalty_not_triggered():
    """最近提交的 repo 不触发 two-year hard penalty。"""
    from pet_health_radar.l4_rank.evaluator import evaluate

    ctx = RepoScoringContext(_Repo())
    score, breakdown = evaluate(SCORING_DIR / "code_score.yaml", {"repo": ctx})
    star_growth = next(b for b in breakdown if b.factor == "star_growth_90d")
    # last_commit_days_ago=10 < 730，penalty 不触发
    assert star_growth.normalized > 0


def test_repo_context_hard_penalty_triggered():
    """两年没提交的 repo star_growth 分乘以 0.3。"""
    from pet_health_radar.l4_rank.evaluator import evaluate

    r = _Repo()
    r.stars_last_90d = 100
    r.last_commit_at = datetime.now(timezone.utc) - timedelta(days=800)
    ctx = RepoScoringContext(r)
    score_penalized, bk = evaluate(SCORING_DIR / "code_score.yaml", {"repo": ctx})

    # 比不触发 penalty 时的分数低
    r2 = _Repo()
    r2.stars_last_90d = 100
    ctx2 = RepoScoringContext(r2)
    score_normal, _ = evaluate(SCORING_DIR / "code_score.yaml", {"repo": ctx2})
    assert score_penalized < score_normal


def test_repo_context_full_code_score():
    from pet_health_radar.l4_rank.evaluator import evaluate

    ctx = RepoScoringContext(_Repo())
    score, breakdown = evaluate(SCORING_DIR / "code_score.yaml", {"repo": ctx})
    assert 0.0 <= score <= 10.0
    assert len(breakdown) == 7  # code_score.yaml 有 7 个因子


# ──────────────────────────────────────────────────────────────────────────────
# direction_generator
# ──────────────────────────────────────────────────────────────────────────────


def _make_query(species, primary, mesh_terms, raw_query=""):
    from pet_health_radar.l1_intent.schema import ConditionSpec, QuerySchema

    q = QuerySchema(raw_query=raw_query or primary)
    q.species = species
    q.condition = ConditionSpec(primary=primary, mesh_terms=mesh_terms)
    return q


def test_generate_directions_cat_ckd():
    q = _make_query(["cat"], "chronic kidney disease", ["Renal Insufficiency, Chronic"])
    dirs = generate_directions(q, papers=[], repos=[])
    assert len(dirs) >= 1
    names = [d["name"] for d in dirs]
    assert any("CKD" in n or "肾" in n for n in names)
    # CKD 疾病老年患病率 0.35 → clinical_value_score = 10
    ckd_dir = dirs[0]
    assert ckd_dir["clinical_value_score"] == 10.0


def test_generate_directions_dog_obesity():
    q = _make_query(["dog"], "obesity", ["Obesity"], raw_query="狗 肥胖 体重")
    dirs = generate_directions(q, papers=[], repos=[])
    assert len(dirs) >= 1
    form_factors = {d["form_factor"] for d in dirs}
    assert form_factors & {"smart_food_bowl", "smart_scale"}


def test_generate_directions_multispecies():
    q = _make_query(["cat", "dog"], "osteoarthritis", ["Osteoarthritis"])
    dirs = generate_directions(q, papers=[], repos=[])
    # 猫 + 犬都有骨关节炎，合并后应去重，不应出现重复方向
    names = [d["name"] for d in dirs]
    assert len(names) == len(set(names))


def test_generate_directions_unrelated_query():
    # 和所有疾病都不相关的 query → relevance < 0.05 → 方向数为 0
    q = _make_query(["cat"], None, [], raw_query="xyz zzz completely unrelated")
    dirs = generate_directions(q, papers=[], repos=[])
    assert len(dirs) == 0


def test_generate_directions_all_fields_present():
    """每个 direction 必须包含 product_score.yaml 所有 extractor 字段。"""
    required_fields = [
        "clinical_value_score",
        "sensing_feasibility_score",
        "home_scene_fit_score",
        "data_stability_score",
        "user_adoption_score",
        "cost_power_score",
        "requires_blood_draw",
        "requires_urine_sample_by_human",
        "requires_shaving",
        "requires_electrode",
        "sensor_unit_cost_usd",
        "regulatory_tier",
        "form_factor",
        "disease_display",
        "core_signals",
        "approaches",
        "consumer_analogs",
        "timeline_now",
    ]
    q = _make_query(["cat"], "obesity", ["Obesity"])
    dirs = generate_directions(q, papers=[], repos=[])
    assert dirs, "应生成至少一个方向"
    for field in required_fields:
        assert field in dirs[0], f"缺少字段: {field}"


def test_generate_directions_product_score_valid():
    """每个 direction 的 product_score 都能通过 evaluator 求出 [0,10] 分数。"""
    from pet_health_radar.l4_rank.evaluator import evaluate

    q = _make_query(["cat"], "chronic kidney disease", ["Renal Insufficiency, Chronic"])
    dirs = generate_directions(q, papers=[], repos=[])
    for d in dirs:
        score, _ = evaluate(SCORING_DIR / "product_score.yaml", {"direction": d})
        assert 0.0 <= score <= 10.0, f"{d['name']}: product_score={score} 超范围"

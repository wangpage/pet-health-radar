"""E2E smoke test · 端到端跑一遍 pipeline（本地库为空也应能出一份最小 brief）"""

from __future__ import annotations

from datetime import datetime, timezone

import yaml
from pathlib import Path
from sqlmodel import Session

from pet_health_radar import pipeline
from pet_health_radar.l0_ingest.store import Paper, engine, init_db


def _seed_minimal_papers():
    init_db()
    with Session(engine()) as sess:
        sess.merge(
            Paper(
                doi="10.1111/jvim.1111",
                title="Feline chronic kidney disease home monitoring using litterbox sensors",
                title_norm="felinechronickidneydiseasehomemonitoringusinglitterboxsensors",
                abstract="We evaluate a litterbox-integrated sensor for early CKD detection in cats at home.",
                first_author_surname="Tanaka",
                year=2024,
                journal="Journal of Veterinary Internal Medicine",
                journal_issn="0891-6640",
                mesh_terms=["Cats", "Kidney Diseases", "Monitoring, Physiologic"],
                species_tags=["cat"],
                source_names=["pubmed"],
                citations=8,
                ingested_at=datetime.now(timezone.utc),
            )
        )
        sess.commit()


def test_pipeline_runs_end_to_end(no_api_keys):
    _seed_minimal_papers()
    md = pipeline.run("猫 慢性肾病 家庭监测 非侵入式", species="cat")
    assert "调研简报" in md
    # 应该回收到 Tanaka 2024
    assert "Tanaka" in md or "Feline chronic kidney disease" in md
    # 没有悬空引用
    assert "UNRESOLVED" not in md


def test_ground_truth_yaml_loads():
    gt = yaml.safe_load((Path(__file__).parent / "fixtures" / "ground_truth" / "ckd.yaml").read_text())
    assert gt["query"]
    assert len(gt["candidate_pool"]) >= 8
    assert gt["thresholds"]["recall_at_20"] >= 0.5

    # verdict 三分法：每个 candidate 必须有合法 verdict，词表必须覆盖
    vocab = set(gt["verdict_vocab"])
    assert vocab == {"consumer_ready", "research_valuable_but_hard", "low_single_value"}
    for cand in gt["candidate_pool"]:
        assert cand["verdict"] in vocab, f"{cand['id']} has invalid verdict {cand.get('verdict')!r}"
        assert cand.get("verdict_rationale"), f"{cand['id']} missing verdict_rationale"

"""Wave 0 烟雾测试：schema 能建表 + config 能加载。"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlmodel import Session, select

from pet_health_radar.config import settings
from pet_health_radar.l0_ingest.store import IngestState, Paper, Repo, engine, init_db


def test_init_db_idempotent():
    init_db()
    init_db()  # 再跑一次不该崩


def test_paper_roundtrip():
    init_db()
    with Session(engine()) as sess:
        sess.merge(
            Paper(
                doi="10.1111/jvim.9999",
                title="Feline CKD home monitoring",
                title_norm="felinCKDhomemonitoring".lower(),
                abstract="Test abstract.",
                year=2024,
                journal="JVIM",
                mesh_terms=["Cats", "Kidney Diseases"],
                species_tags=["cat"],
                source_names=["test"],
                ingested_at=datetime.now(timezone.utc),
            )
        )
        sess.commit()
        got = sess.exec(select(Paper).where(Paper.doi == "10.1111/jvim.9999")).first()
        assert got is not None
        assert got.mesh_terms == ["Cats", "Kidney Diseases"]


def test_config_has_sensible_defaults():
    assert settings.references_dir.name == "references"
    assert settings.scoring_dir.name == "scoring"
    assert settings.depth in ("fast", "standard", "deep")

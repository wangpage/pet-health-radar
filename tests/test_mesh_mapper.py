"""L1 MeSH mapper · 领域 YAML 必须能加载 + 查询命中"""

from __future__ import annotations

from pet_health_radar.l1_intent.mesh_mapper import load_entries, lookup, mesh_for


def test_load_entries():
    entries = load_entries()
    assert len(entries) >= 10
    # 必须命中核心疾病
    natural_all = {n for e in entries for n in e.natural}
    assert "CKD" in natural_all or "chronic_kidney_disease" in natural_all or any(
        "肾" in n for n in natural_all
    )


def test_lookup_cat():
    e = lookup("cat")
    assert e is not None
    assert e.mesh == "Cats"


def test_lookup_ckd():
    e = lookup("慢性肾病")
    assert e is not None
    assert "Kidney Diseases" in e.mesh


def test_mesh_for_batch():
    out = mesh_for(["猫", "慢性肾病", "gibberish"])
    assert "Cats" in out
    assert "Kidney Diseases" in out

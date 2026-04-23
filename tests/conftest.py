"""pytest 全局 fixtures · VCR + 内存 SQLite

ENGINEERING.md C9。VCR cassette 让 CI 不联网；测试用内存 SQLite 隔离。
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
import vcr
from sqlmodel import SQLModel

CASSETTE_DIR = Path(__file__).parent / "fixtures" / "cassettes"
CASSETTE_DIR.mkdir(parents=True, exist_ok=True)


@pytest.fixture(scope="session")
def vcr_config():
    return {
        "cassette_library_dir": str(CASSETTE_DIR),
        "record_mode": "once",
        "filter_headers": ["authorization", "x-api-key", "api-key"],
        "match_on": ["method", "scheme", "host", "path", "query"],
    }


@pytest.fixture(autouse=True)
def _isolated_db(tmp_path, monkeypatch):
    """每个测试用隔离的 SQLite 文件。避免 tests 互相污染。"""
    from pet_health_radar import config, http_client

    monkeypatch.setattr(config.settings, "sqlite_path", tmp_path / "test_radar.db")
    monkeypatch.setattr(config.settings, "http_cache_path", tmp_path / "test_hishel.sqlite")
    monkeypatch.setattr(config.settings, "scheduler_db", tmp_path / "test_scheduler.db")
    # 清 http_client 的 storage 缓存单例
    monkeypatch.setattr(http_client, "_STORAGE", None)

    # 重建 schema
    from pet_health_radar.l0_ingest.store import engine

    SQLModel.metadata.create_all(engine())
    yield


@pytest.fixture
def no_api_keys(monkeypatch):
    """某些测试明确禁止走外部 API。"""
    from pet_health_radar import config

    for k in [
        "anthropic_api_key",
        "github_token",
        "pubmed_api_key",
        "semantic_scholar_key",
        "hf_token",
    ]:
        monkeypatch.setattr(config.settings, k, "")
    monkeypatch.setenv("CI", "1")

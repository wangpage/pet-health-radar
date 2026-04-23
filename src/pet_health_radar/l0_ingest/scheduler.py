"""Huey periodic tasks · 每日拉取 + 每小时 RSS

ENGINEERING.md P6。单进程单 SQLite 文件，断电可续。
运行: `uv run huey_consumer pet_health_radar.l0_ingest.scheduler.huey`
"""

from __future__ import annotations

import logging

from huey import SqliteHuey
from huey.api import crontab

from ..config import settings
from . import linker
from .sources import arxiv, github, huggingface, paperswithcode, pubmed, rss, semantic_scholar
from .store import init_db

log = logging.getLogger(__name__)

settings.scheduler_db.parent.mkdir(parents=True, exist_ok=True)
huey = SqliteHuey(filename=str(settings.scheduler_db))


@huey.on_startup()
def _startup():
    init_db()
    log.info("Scheduler started; SQLite DB at %s", settings.sqlite_path)


@huey.periodic_task(crontab(hour="6", minute="0"))
def daily_api_pull():
    """每天 06:00 本地：拉所有 API 源。按源顺序执行，避免并发超配额。"""
    log.info("daily_api_pull begin")
    pubmed.ingest()
    arxiv.ingest()
    semantic_scholar.ingest()
    github.ingest()
    huggingface.ingest()
    paperswithcode.ingest()
    log.info("daily_api_pull done")


@huey.periodic_task(crontab(minute="*/30"))
def rss_poll():
    """每 30 分钟拉一次 RSS，走 last_seen 增量。"""
    rss.ingest()


@huey.periodic_task(crontab(day_of_week="0", hour="2", minute="0"))
def weekly_link_refresh():
    """每周日 02:00：重跑 paper↔repo 桥 + 去重。"""
    linker.rebuild()


def run_once():
    """脚手架：非 huey 环境下手动跑一次全量，便于本地 smoke test。"""
    init_db()
    daily_api_pull.call_local()
    rss_poll.call_local()
    linker.rebuild()

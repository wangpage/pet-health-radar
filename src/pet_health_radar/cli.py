"""Typer CLI · `pet-health-radar query "..."`

ENGINEERING.md C10。
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.markdown import Markdown

from . import pipeline
from .l0_ingest import scheduler
from .l0_ingest.store import init_db

app = typer.Typer(name="pet-health-radar", no_args_is_help=True, help="宠物健康方向调研 Skill")
console = Console()


@app.command()
def query(
    question: str = typer.Argument(..., help="自然语言问题"),
    species: str = typer.Option("cat", help="cat / dog / rabbit / ..."),
    depth: str = typer.Option("standard", help="fast | standard | deep"),
    format: str = typer.Option("funnel", help="funnel | brief | table"),
    save: Optional[Path] = typer.Option(None, help="同时写入指定路径"),
):
    """跑一次完整查询，输出 Markdown 报告。"""
    md = pipeline.run(question, species=species, depth=depth)
    if format == "funnel":
        console.print(Markdown(md))
    else:
        console.print(md)
    if save:
        save.write_text(md)
        console.print(f"\n[green]Saved to {save}[/green]")


@app.command()
def ingest(
    source: str = typer.Option("all", help="all | pubmed | arxiv | github | huggingface | semantic | rss | pwc"),
):
    """从外部源灌一批数据到本地库。"""
    init_db()
    if source == "all":
        scheduler.run_once()
        return
    from .l0_ingest.sources import (
        arxiv,
        github,
        huggingface,
        paperswithcode,
        pubmed,
        rss,
        semantic_scholar,
    )
    mapping = {
        "pubmed": pubmed.ingest,
        "arxiv": arxiv.ingest,
        "github": github.ingest,
        "huggingface": huggingface.ingest,
        "semantic": semantic_scholar.ingest,
        "pwc": paperswithcode.ingest,
        "rss": rss.ingest,
    }
    fn = mapping.get(source)
    if not fn:
        raise typer.BadParameter(f"Unknown source: {source}")
    n = fn()
    console.print(f"[green]{source}: {n} items[/green]")


@app.command("init-db")
def init_db_cmd():
    """创建本地 SQLite schema（papers / repos / events / ingest_state）。"""
    init_db()
    from .config import settings

    console.print(f"[green]DB initialized at {settings.sqlite_path}[/green]")


if __name__ == "__main__":
    app()

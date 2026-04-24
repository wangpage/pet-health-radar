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
from .l1_intent import parse as _parse_intent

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
    """跑一次完整查询，输出 Markdown 报告。

    depth=fast 跳过 L3 repo 发现，速度最快（~5s）。
    format=brief 输出 2-3 段摘要；format=table 输出比较表格。
    """
    valid_formats = ("funnel", "brief", "table")
    if format not in valid_formats:
        raise typer.BadParameter(f"--format 必须是 {valid_formats} 之一，当前: {format!r}")

    # 澄清问句：先快速 parse，若 query 模糊则追问一次，再合并 question
    _q = _parse_intent(question)
    if _q.condition.is_vague and _q.condition.clarification_question:
        console.print(f"\n[yellow]⚠  问题较模糊[/yellow]\n  {_q.condition.clarification_question}\n")
        try:
            extra = typer.prompt("请补充说明（直接回车跳过）", default="")
        except (KeyboardInterrupt, typer.Abort):
            extra = ""
        if extra.strip():
            question = f"{question} {extra.strip()}"

    md = pipeline.run(question, species=species, depth=depth, fmt=format)  # type: ignore[arg-type]

    # funnel 格式用 rich 渲染 Markdown，其余直接打印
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


@app.command()
def serve(
    host: str = typer.Option("127.0.0.1", help="监听地址"),
    port: int = typer.Option(8000, help="监听端口"),
    reload: bool = typer.Option(False, help="开发模式自动重载"),
):
    """启动 Web 界面服务（http://127.0.0.1:8000）。"""
    import uvicorn

    from .api import app as fastapi_app

    init_db()
    console.print(f"[green]Pet Health Radar → http://{host}:{port}[/green]")
    uvicorn.run(
        "pet_health_radar.api:app" if reload else fastapi_app,
        host=host,
        port=port,
        reload=reload,
    )


if __name__ == "__main__":
    app()

"""全局配置与 API key 收口。

所有敏感配置通过 `.env` 或 env var 注入。启动时 fail-fast 校验。
"""

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ROOT / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # LLM — Qwen (DashScope, OpenAI-compatible)
    qwen_api_key: str = Field(default="", description="L1/L5 LLM 调用，通义千问")
    qwen_base_url: str = Field(default="https://dashscope.aliyuncs.com/compatible-mode/v1")
    qwen_model: str = Field(default="qwen-plus", description="支持 function calling 的模型")

    # 兼容旧字段（留空即可）
    anthropic_api_key: str = Field(default="", description="已废弃，改用 qwen_api_key")

    github_token: str = Field(default="", description="L3 GitHub 健康度抽取")
    pubmed_api_key: str = Field(default="", description="L2 PubMed 主引擎，有 key 配额 3→10 req/s")
    pubmed_email: str = Field(default="pet-health-radar@example.com", description="Entrez 礼貌字段")
    semantic_scholar_key: str = Field(default="", description="L2 语义补盲")
    hf_token: str = Field(default="", description="L3 HuggingFace 模型发现")

    sqlite_path: Path = Field(default=ROOT / "cache" / "radar.db")
    http_cache_path: Path = Field(default=ROOT / "cache" / "hishel.sqlite")
    scheduler_db: Path = Field(default=ROOT / "cache" / "scheduler.db")

    references_dir: Path = Field(default=ROOT / "references")
    scoring_dir: Path = Field(default=ROOT / "scoring")

    depth: Literal["fast", "standard", "deep"] = "standard"


settings = Settings()


def require(key: str) -> str:
    """强校验单项 key，缺失即 raise。CLI/scheduler 启动时调。"""
    value = getattr(settings, key, "")
    if not value:
        raise RuntimeError(
            f"Missing required setting: {key}. "
            f"Set it in .env or as env var {key.upper()}. See .env.example."
        )
    return value

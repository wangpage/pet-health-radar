"""MeSH 映射表加载器 · references/veterinary_mesh.yaml 的访问封装

启动时加载并 Pydantic 校验；查询 O(1)。
"""

from __future__ import annotations

from functools import cache
from typing import Optional

import yaml
from pydantic import BaseModel

from ..config import settings


class MeshEntry(BaseModel):
    natural: list[str]
    mesh: str = ""
    mesh_id: str = ""
    tree_numbers: list[str] = []
    species_scope: str = "universal"
    keyword_fallback: Optional[str] = None


@cache
def load_entries() -> list[MeshEntry]:
    path = settings.references_dir / "veterinary_mesh.yaml"
    with path.open() as f:
        data = yaml.safe_load(f) or []
    return [MeshEntry(**e) for e in data]


def lookup(phrase: str) -> MeshEntry | None:
    """输入自然语言短语，返回 MeshEntry；无匹配返回 None。大小写不敏感。"""
    low = phrase.lower().strip()
    for entry in load_entries():
        if any(low == nat.lower() for nat in entry.natural):
            return entry
    # 退一步：子串匹配
    for entry in load_entries():
        if any(nat.lower() in low for nat in entry.natural):
            return entry
    return None


def mesh_for(phrases: list[str]) -> list[str]:
    """批量输入短语，输出 MeSH 主词（非空）列表，去重保序。"""
    out: list[str] = []
    seen: set[str] = set()
    for p in phrases:
        e = lookup(p)
        if e and e.mesh and e.mesh not in seen:
            out.append(e.mesh)
            seen.add(e.mesh)
    return out

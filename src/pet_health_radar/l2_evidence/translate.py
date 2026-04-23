"""QuerySchema → 各源 Query 字符串

ARCHITECTURE.md §2 L2 · 检索策略 · Query 翻译表。
纯函数，易测试。
"""

from __future__ import annotations

from ..l1_intent.schema import QuerySchema


def query_to_pubmed(q: QuerySchema) -> str:
    """构造 PubMed E-utilities 布尔 query。"""
    parts: list[str] = []
    species_clauses = []
    for sp in q.species:
        if sp == "cat":
            species_clauses.append('"Cats"[Mesh]')
        elif sp == "dog":
            species_clauses.append('"Dogs"[Mesh]')
        elif sp == "rabbit":
            species_clauses.append('"Rabbits"[Mesh]')
    if species_clauses:
        parts.append("(" + " OR ".join(species_clauses) + ")")

    mesh = [f'"{m}"[Mesh]' for m in q.condition.mesh_terms if m]
    if mesh:
        parts.append("(" + " OR ".join(mesh) + ")")
    elif q.condition.primary:
        parts.append(q.condition.primary)

    if "home_setting" in q.monitoring_mode:
        parts.append("(home monitoring OR home-based)")
    if "non_invasive" in q.monitoring_mode:
        parts.append("(noninvasive OR non-invasive)")

    lo, hi = q.time_window
    parts.append(f'("{lo}"[PDAT] : "{hi}"[PDAT])')

    return " AND ".join(parts)


def query_to_semantic_query(q: QuerySchema) -> str:
    """Semantic Scholar 走自然语言，拼一个信息密集的短句。"""
    bits: list[str] = []
    if "cat" in q.species:
        bits.append("feline")
    if q.condition.primary:
        bits.append(q.condition.primary.replace("_", " "))
    else:
        bits.extend(q.condition.mesh_terms[:3])
    if "home_setting" in q.monitoring_mode:
        bits.append("home monitoring")
    if "non_invasive" in q.monitoring_mode:
        bits.append("noninvasive")
    return " ".join(bits).strip()


def query_to_arxiv(q: QuerySchema) -> str:
    """arXiv 主要覆盖 AI 方法面，用关键词走 abs:。"""
    bits = []
    if "cat" in q.species:
        bits.append("(abs:feline OR abs:cat)")
    if q.condition.mesh_terms:
        terms = " OR ".join(f'abs:"{t}"' for t in q.condition.mesh_terms[:3])
        bits.append(f"({terms})")
    if q.sensing_hint and "vision" in q.sensing_hint:
        bits.append("cat:cs.CV")
    return " AND ".join(bits) if bits else "abs:feline"

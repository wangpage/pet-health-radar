"""QuerySchema → 各源 Query 字符串

ARCHITECTURE.md §2 L2 · 检索策略 · Query 翻译表。
纯函数，易测试。
"""

from __future__ import annotations

from ..l1_intent.schema import QuerySchema


_PUBMED_SPECIES_MESH: dict[str, str] = {
    "cat": '"Cats"[Mesh]',
    "dog": '"Dogs"[Mesh]',
    "rabbit": '"Rabbits"[Mesh]',
    "bird": '"Birds"[Mesh]',
    "small_mammal": '"Rodentia"[Mesh] OR "Guinea Pigs"[Mesh] OR "Cricetinae"[Mesh]',
    "reptile": '"Reptiles"[Mesh]',
}

_SEMANTIC_SPECIES_KEYWORDS: dict[str, str] = {
    "cat": "feline cat",
    "dog": "canine dog",
    "rabbit": "rabbit lagomorph",
    "bird": "avian parrot bird",
    "small_mammal": "rodent hamster guinea pig chinchilla",
    "reptile": "reptile lizard snake",
    "universal": "veterinary companion animal",
}

_ARXIV_SPECIES_TERMS: dict[str, str] = {
    "cat": "(abs:feline OR abs:cat)",
    "dog": "(abs:canine OR abs:dog)",
    "rabbit": "(abs:rabbit OR abs:lagomorph)",
    "bird": "(abs:avian OR abs:parrot OR abs:bird)",
    "small_mammal": "(abs:hamster OR abs:guinea pig OR abs:rodent)",
    "reptile": "(abs:reptile OR abs:lizard)",
}


def query_to_pubmed(q: QuerySchema) -> str:
    """构造 PubMed E-utilities 布尔 query。"""
    parts: list[str] = []
    species_clauses = []
    for sp in q.species:
        clause = _PUBMED_SPECIES_MESH.get(sp)
        if clause:
            species_clauses.append(clause)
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
    for sp in q.species:
        kw = _SEMANTIC_SPECIES_KEYWORDS.get(sp)
        if kw:
            bits.append(kw)
            break  # 一个物种关键词就够，避免 query 过长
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
    species_terms = [_ARXIV_SPECIES_TERMS[sp] for sp in q.species if sp in _ARXIV_SPECIES_TERMS]
    if species_terms:
        bits.append(" OR ".join(species_terms) if len(species_terms) > 1 else species_terms[0])
    if q.condition.mesh_terms:
        terms = " OR ".join(f'abs:"{t}"' for t in q.condition.mesh_terms[:3])
        bits.append(f"({terms})")
    if q.sensing_hint and "vision" in q.sensing_hint:
        bits.append("cat:cs.CV")
    return " AND ".join(bits) if bits else "abs:veterinary"

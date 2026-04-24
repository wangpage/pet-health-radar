"""PubMed E-utilities 采集 · L2 主引擎

SOURCES.md §一 · 1。配额 3 req/s（无 key）/ 10 req/s（有 key）。
本模块只处理"抓取 + 归一化入库"，L2 查询不来这里。
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from datetime import datetime, timezone
from typing import Any
from xml.etree import ElementTree as ET

from sqlmodel import Session, select

from ...config import settings
from ...http_client import client, get_text
from ..store import IngestState, Paper, engine

log = logging.getLogger(__name__)

EUTILS_BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"

# 覆盖所有主要宠物物种的 MeSH 查询（原 CAT_MESH_QUERY 已扩展）
COMPANION_ANIMAL_QUERY = (
    '"Cats"[Mesh] OR "Dogs"[Mesh] OR "Rabbits"[Mesh] OR "Birds"[Mesh] '
    'OR "Guinea Pigs"[Mesh] OR "Hamsters"[Mesh] OR "Reptiles"[Mesh] '
    'OR "Chinchilla"[Mesh]'
)
# 向后兼容
CAT_MESH_QUERY = COMPANION_ANIMAL_QUERY


def _esearch(term: str, retmax: int = 500, mindate: str | None = None) -> list[str]:
    """返回匹配的 PMID 列表。"""
    params: dict[str, Any] = {
        "db": "pubmed",
        "term": term,
        "retmax": retmax,
        "retmode": "json",
        "tool": "pet-health-radar",
        "email": settings.pubmed_email,
    }
    if settings.pubmed_api_key:
        params["api_key"] = settings.pubmed_api_key
    if mindate:
        params["mindate"] = mindate
        params["datetype"] = "pdat"
    with client("pubmed") as c:
        data = _http_get_json(c, f"{EUTILS_BASE}/esearch.fcgi", params)
    return data.get("esearchresult", {}).get("idlist", [])


def _efetch(pmids: list[str]) -> str:
    """返回 PubMed XML 原文，批量模式（分片以避免 URI 过长 414）。"""
    if not pmids:
        return ""
    # NCBI 推荐 efetch 批次 <= 200；这里用 100 更保守避免 URI 长度限制。
    BATCH = 100
    parts: list[str] = []
    with client("pubmed") as c:
        for i in range(0, len(pmids), BATCH):
            chunk = pmids[i:i + BATCH]
            params = {
                "db": "pubmed",
                "id": ",".join(chunk),
                "retmode": "xml",
                "tool": "pet-health-radar",
                "email": settings.pubmed_email,
            }
            if settings.pubmed_api_key:
                params["api_key"] = settings.pubmed_api_key
            parts.append(get_text(c, f"{EUTILS_BASE}/efetch.fcgi", params=params))
    # 拼成一个伪 <PubmedArticleSet> 便于 _parse_xml 一次处理
    combined_inner = "".join(
        p.split("<PubmedArticleSet>", 1)[-1].rsplit("</PubmedArticleSet>", 1)[0]
        for p in parts if "<PubmedArticleSet>" in p
    )
    return f"<PubmedArticleSet>{combined_inner}</PubmedArticleSet>"


def _http_get_json(c, url: str, params: dict[str, Any]) -> Any:
    # 绕开 http_client.get_json 的 json() 预期，PubMed esearch 是 JSON
    from ...http_client import get_json
    return get_json(c, url, params=params)


def _parse_xml(xml_text: str) -> Iterator[Paper]:
    """解析 efetch XML → Paper 实例流。"""
    if not xml_text:
        return
    root = ET.fromstring(xml_text)
    for art in root.findall(".//PubmedArticle"):
        try:
            yield _one_article(art)
        except Exception as e:  # noqa: BLE001
            log.warning("Failed to parse PubMed article: %s", e)


def _one_article(art: ET.Element) -> Paper:
    citation = art.find("MedlineCitation")
    assert citation is not None
    article = citation.find("Article")
    assert article is not None

    pmid = (citation.findtext("PMID") or "").strip()
    title = (article.findtext(".//ArticleTitle") or "").strip()
    abstract = " ".join(
        (t.text or "") for t in article.findall(".//Abstract/AbstractText")
    ).strip()
    year_text = article.findtext(".//PubDate/Year") or article.findtext(".//PubDate/MedlineDate") or ""
    year = _parse_year(year_text)
    journal = (article.findtext(".//Journal/Title") or "").strip()
    journal_issn = article.findtext(".//Journal/ISSN")

    doi = None
    for id_el in article.findall(".//ELocationID"):
        if id_el.get("EIdType") == "doi":
            doi = (id_el.text or "").strip().lower() or None
            break

    first_author = ""
    a = article.find(".//AuthorList/Author")
    if a is not None:
        first_author = (a.findtext("LastName") or "").strip()

    mesh_terms = [
        (m.findtext("DescriptorName") or "").strip()
        for m in citation.findall(".//MeshHeadingList/MeshHeading")
    ]
    species_tags = _infer_species(mesh_terms, title + " " + abstract)

    # Paper.doi is the primary key (SQLite NOT NULL). Many PubMed articles
    # lack a DOI; fall back to a synthetic key using the PMID so schema is satisfied.
    effective_doi = doi if doi else (f"pmid:{pmid}" if pmid else None)

    return Paper(
        doi=effective_doi,
        pubmed_id=pmid or None,
        title=title,
        title_norm=_norm_title(title),
        abstract=abstract,
        first_author_surname=first_author,
        year=year,
        journal=journal,
        journal_issn=journal_issn,
        mesh_terms=mesh_terms,
        species_tags=species_tags,
        source_names=["pubmed"],
        ingested_at=datetime.now(timezone.utc),
        raw_source_url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else None,
    )


def _parse_year(text: str) -> int:
    # MedlineDate 像 "2024 Jan-Feb"，年就是前 4 位
    text = text.strip()
    if not text:
        return 0
    try:
        return int(text[:4])
    except ValueError:
        return 0


def _norm_title(title: str) -> str:
    return "".join(c.lower() for c in title if c.isalnum())


def _infer_species(mesh: list[str], text: str) -> list[str]:
    tags: list[str] = []
    lower = text.lower()
    if "Cats" in mesh or "feline" in lower or " cat " in lower or "cats " in lower:
        tags.append("cat")
    if "Dogs" in mesh or "canine" in lower or " dog " in lower or "dogs " in lower:
        tags.append("dog")
    if "Rabbits" in mesh or "rabbit" in lower or "lagomorph" in lower or "oryctolagus" in lower:
        tags.append("rabbit")
    if "Birds" in mesh or "avian" in lower or "psittacine" in lower or "parrot" in lower or "cockatiel" in lower:
        tags.append("bird")
    if any(m in mesh for m in ("Guinea Pigs", "Hamsters", "Chinchilla")) or any(
        k in lower for k in ("guinea pig", "hamster", "chinchilla", "gerbil", "ferret")
    ):
        tags.append("small_mammal")
    if "Reptiles" in mesh or "reptile" in lower or "lizard" in lower or "gecko" in lower or "snake" in lower:
        tags.append("reptile")
    return tags or ["universal"]


def ingest(since: str | None = None, limit: int = 500, query: str = COMPANION_ANIMAL_QUERY) -> int:
    """入库 since 之后发布的宠物相关论文（猫/狗/兔/鸟/小型哺乳/爬行动物）。返回写入条数。

    since: YYYY/MM/DD 或 YYYY；None 时走 IngestState 里记录的水位线。
    """
    with Session(engine()) as sess:
        state = sess.exec(
            select(IngestState).where(IngestState.source_name == "pubmed")
        ).first()
        if since is None and state and state.last_seen_key:
            since = state.last_seen_key

    pmids = _esearch(query, retmax=limit, mindate=since)
    xml = _efetch(pmids)

    count = 0
    with Session(engine()) as sess:
        for paper in _parse_xml(xml):
            sess.merge(paper)
            count += 1

        latest_year = datetime.now(timezone.utc).strftime("%Y/%m/%d")
        if state is None:
            state = IngestState(source_name="pubmed")
        state.last_run_at = datetime.now(timezone.utc)
        state.last_seen_key = latest_year
        state.items_last_run = count
        state.error_message = None
        sess.merge(state)
        sess.commit()

    log.info("PubMed ingest done: %d papers", count)
    return count

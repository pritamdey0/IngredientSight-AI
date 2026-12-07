"""PubMed E-utilities search (direct HTTP, no Gemini).

Used by the batch Research Agent. Returns article metadata only, plus best-effort
abstracts via a single batched ``efetch`` call. Failures degrade to an empty
paper list so a research outage never breaks the product analysis. Results are
memoised per ingredient.
"""

import logging
import re
import threading

import httpx

from core.config import settings

logger = logging.getLogger("ingredientsight.pubmed")

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"

_ARTICLE_RE = re.compile(r"<PubmedArticle>.*?</PubmedArticle>", re.DOTALL)
_PMID_RE = re.compile(r"<PMID[^>]*>(\d+)</PMID>")
_ABSTRACT_RE = re.compile(r"<AbstractText[^>]*>(.*?)</AbstractText>", re.DOTALL)
_TAG_RE = re.compile(r"<[^>]+>")

_cache: dict[str, dict] = {}
_cache_lock = threading.Lock()


def clear_cache() -> None:
    """Drop the in-memory research cache (used by tests)."""
    with _cache_lock:
        _cache.clear()


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", _TAG_RE.sub(" ", text)).strip()


def _fetch_abstracts(client: httpx.Client, pmids: list[str]) -> dict[str, str]:
    """Return ``{pmid: abstract}`` using one batched efetch request."""
    if not pmids:
        return {}
    try:
        response = client.get(
            f"{EUTILS}/efetch.fcgi",
            params={
                "db": "pubmed",
                "id": ",".join(pmids),
                "rettype": "abstract",
                "retmode": "xml",
                "email": settings.pubmed_email,
            },
        )
        response.raise_for_status()
    except Exception as exc:  # noqa: BLE001 - abstracts are optional enrichment
        logger.warning("PubMed abstract fetch failed for %s: %s", pmids, exc)
        return {}

    abstracts: dict[str, str] = {}
    for article in _ARTICLE_RE.findall(response.text):
        pmid_match = _PMID_RE.search(article)
        if not pmid_match:
            continue
        pmid = pmid_match.group(1)
        parts = [_clean(part) for part in _ABSTRACT_RE.findall(article)]
        text = " ".join(part for part in parts if part)
        if text:
            abstracts[pmid] = text
    return abstracts


def _lookup(ingredient: str, max_results: int) -> dict:
    query = f'"{ingredient}" AND (skin OR cosmetic OR irritation OR allergy OR toxicity)'
    params = {
        "db": "pubmed",
        "term": query,
        "retmax": max_results,
        "retmode": "json",
        "email": settings.pubmed_email,
    }
    search_url = f"https://pubmed.ncbi.nlm.nih.gov/?term={ingredient}"
    try:
        with httpx.Client(timeout=20) as client:
            search = client.get(f"{EUTILS}/esearch.fcgi", params=params)
            search.raise_for_status()
            ids = search.json().get("esearchresult", {}).get("idlist", [])
            if not ids:
                return {"source": "PubMed", "query": ingredient, "papers": [], "url": search_url}

            summary = client.get(
                f"{EUTILS}/esummary.fcgi",
                params={
                    "db": "pubmed",
                    "id": ",".join(ids),
                    "retmode": "json",
                    "email": settings.pubmed_email,
                },
            )
            summary.raise_for_status()
            result = summary.json().get("result", {})

            abstracts = _fetch_abstracts(client, ids) if settings.pubmed_fetch_abstracts else {}

            papers = []
            for pmid in ids:
                item = result.get(pmid, {})
                papers.append(
                    {
                        "pmid": pmid,
                        "title": item.get("title", ""),
                        "pubdate": item.get("pubdate", ""),
                        "journal": item.get("fulljournalname", ""),
                        "abstract": abstracts.get(pmid, ""),
                        "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                    }
                )
            return {"source": "PubMed", "query": ingredient, "papers": papers, "url": search_url}
    except Exception as exc:  # noqa: BLE001 - any network/parse error degrades
        logger.warning("PubMed lookup failed for '%s': %s", ingredient, exc)
        return {
            "source": "PubMed",
            "query": ingredient,
            "papers": [],
            "error": str(exc),
            "url": search_url,
        }


def search_pubmed(ingredient: str, max_results: int | None = None) -> dict:
    """Return PubMed metadata (and best-effort abstracts), memoised by name."""
    max_results = max_results or settings.pubmed_max_results
    key = f"{ingredient.strip().casefold()}|{max_results}"
    with _cache_lock:
        cached = _cache.get(key)
    if cached is not None:
        return cached

    result = _lookup(ingredient, max_results)
    with _cache_lock:
        _cache[key] = result
    return result

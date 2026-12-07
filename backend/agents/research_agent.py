"""Research Agent — batch research of the WHOLE ingredient list.

Responsibilities (all Python / direct HTTP, NO Gemini calls):
- search PubChem for each ingredient and collect compound metadata,
- search PubMed for literature metadata and best-effort abstracts,
- derive clearly-attributed hazard signals from retrieved literature text,
- build ONE combined research object covering every ingredient.

Missing data is never fabricated: each ingredient carries an explicit
``research_status`` and ``missing`` list, and the combined object reports a
``research_summary``. Research is memoised so repeated ingredients/products are
served from cache.
"""

import logging
from concurrent.futures import ThreadPoolExecutor

from core.config import settings
from services.pubchem_service import search_compound
from services.pubmed_service import search_pubmed

logger = logging.getLogger("ingredientsight.research")

# Category → representative keywords. A match is a literature keyword
# co-occurrence record, NOT a hazard determination.
_HAZARD_TERMS: dict[str, tuple[str, ...]] = {
    "irritation": ("irritant", "irritation", "irritating"),
    "sensitization": ("sensitiz", "sensitiz", "contact sensit"),
    "allergy": ("allerg", "contact dermatitis", "urticaria"),
    "toxicity": ("toxic", "toxicity", "cytotoxic", "hepatotoxic", "nephrotoxic"),
    "carcinogenicity": ("carcinogen", "cancer", "tumor", "tumour"),
    "reproductive_developmental": ("reproductive toxicity", "teratogen", "developmental toxicity"),
    "phototoxicity": ("phototoxic", "photoallerg"),
    "endocrine_activity": ("endocrine", "estrogenic", "antiandrogen", "androgenic"),
}


def _literature_text(papers: list[dict]) -> list[tuple[str, str]]:
    """Return ``(pmid, lowercased_text)`` for each paper that has text."""
    out = []
    for paper in papers:
        text = " ".join(
            part for part in (paper.get("title", ""), paper.get("abstract", "")) if part
        ).lower()
        if text:
            out.append((str(paper.get("pmid", "")), text))
    return out


def derive_hazard_data(papers: list[dict]) -> dict:
    """Derive attributed hazard signals from PubMed titles/abstracts.

    Each signal records the category, the matched keyword, and the PMID it was
    found in. This is keyword co-occurrence in literature metadata, not a hazard
    classification, and is labelled as such.
    """
    signals: list[dict] = []
    for pmid, text in _literature_text(papers):
        for category, keywords in _HAZARD_TERMS.items():
            for keyword in keywords:
                if keyword in text:
                    signals.append(
                        {
                            "category": category,
                            "matched_term": keyword,
                            "pmid": pmid,
                            "source": "PubMed",
                            "evidence_type": "literature keyword match (title/abstract)",
                        }
                    )
                    break
    note = (
        "Keyword co-occurrence in retrieved PubMed titles/abstracts. "
        "Not a hazard determination and not concentration-adjusted."
        if signals
        else "No hazard-related keywords were found in the retrieved PubMed titles/abstracts."
    )
    return {"source": "literature-metadata", "signals": signals, "note": note}


def _sources(pubchem: dict, pubmed: dict, papers: list[dict]) -> list[dict]:
    sources: list[dict] = []
    if pubchem.get("found"):
        sources.append({"label": "PubChem compound record", "url": pubchem.get("url")})
    if papers:
        sources.append({"label": "PubMed search results", "url": pubmed.get("url")})
    for paper in papers:
        if paper.get("url"):
            sources.append(
                {"label": f"PubMed {paper.get('pmid', '')}".strip(), "url": paper["url"]}
            )
    return sources


def _research_status(pubchem: dict, papers: list[dict], pubmed: dict) -> str:
    pubchem_found = bool(pubchem.get("found"))
    pubmed_failed = bool(pubmed.get("error"))
    pubchem_failed = bool(pubchem.get("error"))

    if pubchem_found and papers:
        return "completed"
    if pubchem_found or papers:
        return "partial"
    if pubchem_failed and pubmed_failed:
        return "failed"
    return "not_found"


def research_ingredient(ingredient: str, normalized_name: str | None = None) -> dict:
    """Research a single ingredient via direct PubChem + PubMed API calls."""
    normalized_name = normalized_name or ingredient
    pubchem = search_compound(ingredient)
    pubmed = search_pubmed(ingredient)
    papers = list(pubmed.get("papers", []))
    hazard = derive_hazard_data(papers)

    missing: list[str] = []
    if not pubchem.get("found"):
        missing.append("No PubChem compound record found.")
    if not papers:
        missing.append("No PubMed literature records found.")
    if papers and not any(paper.get("abstract") for paper in papers):
        missing.append("PubMed records had no abstracts available.")

    return {
        "name": ingredient,
        "normalized_name": normalized_name,
        "pubchem_data": pubchem,
        "pubmed_data": papers,
        "hazard_data": hazard,
        "sources": _sources(pubchem, pubmed, papers),
        "missing": missing,
        "research_status": _research_status(pubchem, papers, pubmed),
    }


def build_research_object(
    ingredients: list[str],
    product_name: str | None = None,
    cache: dict[str, dict] | None = None,
) -> dict:
    """Research every ingredient and return ONE combined research object."""
    if cache is None:
        cache = {}

    unique: dict[str, str] = {}
    for ingredient in ingredients:
        key = ingredient.strip().casefold()
        if key and key not in unique:
            unique[key] = ingredient

    max_workers = max(1, min(settings.research_max_workers, len(unique) or 1))
    logger.info(
        "Researching %d unique ingredient(s) from %d label entries via PubChem/PubMed with %d worker(s).",
        len(unique),
        len(ingredients),
        max_workers,
    )

    by_key: dict[str, dict] = {}

    def _cached_research(key: str, name: str) -> dict:
        if key in cache:
            return cache[key]
        record = research_ingredient(name, name)
        cache[key] = record
        return record

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        futures = {pool.submit(_cached_research, key, name): key for key, name in unique.items()}
        for future, key in futures.items():
            try:
                by_key[key] = future.result()
            except Exception as exc:  # noqa: BLE001 - never let one ingredient break the batch
                logger.error("Research failed for '%s': %s", unique[key], exc)
                by_key[key] = {
                    "name": unique[key],
                    "normalized_name": unique[key],
                    "pubchem_data": {"found": False, "error": str(exc)},
                    "pubmed_data": [],
                    "hazard_data": {"signals": [], "note": "Research failed."},
                    "sources": [],
                    "missing": ["Research failed for this ingredient."],
                    "research_status": "failed",
                }

    # ``unique`` preserves first-seen order, so the combined object lists each
    # ingredient exactly once even if the caller passes duplicates.
    ordered = [by_key[key] for key in unique if key in by_key]

    summary = {"total_ingredients": len(ordered), "researched": 0, "partially_researched": 0, "not_found": 0, "failed": 0}
    for record in ordered:
        status = record.get("research_status")
        if status == "completed":
            summary["researched"] += 1
        elif status == "partial":
            summary["partially_researched"] += 1
        elif status == "failed":
            summary["failed"] += 1
        else:
            summary["not_found"] += 1

    logger.info("Research complete: %s", summary)
    return {
        "product_name": product_name,
        "ingredients": ordered,
        "research_summary": summary,
    }

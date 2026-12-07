"""Evidence Agent — deterministic evidence organisation (NO Gemini calls).

Takes the combined research object produced by the Research Agent and turns it
into a clean, per-ingredient evidence package for the Safety Agent and the
Report Agent:

- associates PubChem facts and PubMed records with the correct ingredient,
- separates direct data (facts) from uncertain/absent evidence,
- computes a data-availability grade (NOT a scientific certainty grade),
- collects source records with URLs.

Everything here is pure Python so this agent adds zero LLM calls.
"""

import logging
from collections import defaultdict

logger = logging.getLogger("ingredientsight.evidence")


def _evidence_strength(pubchem_found: bool, paper_count: int, abstract_count: int) -> str:
    """Grade *data availability* for an ingredient (not scientific certainty)."""
    score = (1 if pubchem_found else 0) + min(paper_count, 2) + min(abstract_count, 2)
    if score <= 0:
        return "Insufficient"
    if score <= 1:
        return "Low"
    if score <= 3:
        return "Moderate"
    return "High"


def _known_facts(record: dict) -> list[str]:
    pubchem = record.get("pubchem_data", {}) or {}
    papers = record.get("pubmed_data", []) or []
    facts: list[str] = []

    if pubchem.get("found"):
        if pubchem.get("cid"):
            facts.append(f"PubChem CID {pubchem['cid']}.")
        if pubchem.get("molecular_formula"):
            facts.append(f"Molecular formula: {pubchem['molecular_formula']}.")
        if pubchem.get("molecular_weight"):
            facts.append(f"Molecular weight: {pubchem['molecular_weight']} g/mol.")
        if pubchem.get("iupac_name"):
            facts.append(f"IUPAC name: {pubchem['iupac_name']}.")
    else:
        facts.append("No PubChem compound record was found for this name.")

    abstract_count = sum(1 for paper in papers if paper.get("abstract"))
    if papers:
        facts.append(f"{len(papers)} PubMed record(s) matched; {abstract_count} include abstracts.")
    else:
        facts.append("No PubMed records matched this name.")

    signal_count = len((record.get("hazard_data", {}) or {}).get("signals", []))
    if signal_count:
        facts.append(
            f"{signal_count} hazard-keyword signal(s) co-occurred in retrieved literature metadata."
        )
    return facts


def _possible_concerns(record: dict) -> list[str]:
    signals = (record.get("hazard_data", {}) or {}).get("signals", [])
    if not signals:
        return []
    grouped: dict[str, list[dict]] = defaultdict(list)
    for signal in signals:
        grouped[signal.get("category", "unspecified")].append(signal)

    concerns: list[str] = []
    for category, items in grouped.items():
        label = category.replace("_", " ").title()
        pmids = sorted({item.get("pmid", "") for item in items if item.get("pmid")})
        terms = sorted({item.get("matched_term", "") for item in items})
        pmid_note = f" (PMIDs: {', '.join(pmids)})" if pmids else ""
        concerns.append(
            f"{label}: literature metadata mentions {', '.join(terms)}{pmid_note}. "
            "Keyword co-occurrence only, not a hazard determination."
        )
    return concerns


def _source_records(record: dict) -> list[dict]:
    records: list[dict] = []
    pubchem = record.get("pubchem_data", {}) or {}
    if pubchem.get("found"):
        records.append(
            {"type": "PubChem", "id": pubchem.get("cid"), "url": pubchem.get("url")}
        )
    pubmed = record.get("pubmed_data", []) or []
    for paper in pubmed:
        records.append(
            {
                "type": "PubMed",
                "id": paper.get("pmid"),
                "title": paper.get("title"),
                "url": paper.get("url"),
            }
        )
    return records


def _summary(record: dict, strength: str) -> str:
    status = record.get("research_status", "not_found")
    pubchem = record.get("pubchem_data", {}) or {}
    paper_count = len(record.get("pubmed_data", []) or [])
    if status == "failed":
        return "External research could not be completed for this ingredient."
    if pubchem.get("found"):
        return (
            f"PubChem compound record found; {paper_count} PubMed record(s) retrieved. "
            f"Data availability: {strength}."
        )
    return (
        f"No PubChem compound record found; {paper_count} PubMed record(s) retrieved. "
        f"Data availability: {strength}."
    )


def assess_evidence(research_object: dict) -> dict:
    """Organise the combined research object into a per-ingredient evidence package."""
    evidence_items: list[dict] = []
    for record in research_object.get("ingredients", []):
        pubchem_found = bool((record.get("pubchem_data", {}) or {}).get("found"))
        papers = record.get("pubmed_data", []) or []
        paper_count = len(papers)
        abstract_count = sum(1 for paper in papers if paper.get("abstract"))
        strength = _evidence_strength(pubchem_found, paper_count, abstract_count)

        limitations = [
            "Evidence strength reflects data availability, not scientific certainty.",
            "PubMed records may contain only titles/metadata; abstracts are best-effort.",
            "Absence of findings is not evidence of safety.",
        ]
        limitations.extend(record.get("missing", []))

        evidence_items.append(
            {
                "ingredient": record.get("name"),
                "normalized_name": record.get("normalized_name"),
                "summary": _summary(record, strength),
                "evidence_strength": strength,
                "known_facts": _known_facts(record),
                "possible_concerns": _possible_concerns(record),
                "limitations": limitations,
                "source_records": _source_records(record),
                "missing": record.get("missing", []),
                "research_status": record.get("research_status"),
            }
        )

    summary = {
        "total_ingredients": len(evidence_items),
        "with_pubchem": sum(
            1
            for item in evidence_items
            if any(rec.get("type") == "PubChem" for rec in item["source_records"])
        ),
        "with_literature": sum(1 for item in evidence_items if item["source_records"]),
        "insufficient": sum(1 for item in evidence_items if item["evidence_strength"] == "Insufficient"),
    }
    logger.info("Evidence package built: %s", summary)
    return {"ingredients": evidence_items, "evidence_summary": summary}


def index_evidence(evidence_package: dict) -> dict[str, dict]:
    """Index evidence items by normalised ingredient name."""
    return {
        (item.get("normalized_name") or item.get("ingredient", "")).strip().casefold(): item
        for item in evidence_package.get("ingredients", [])
    }

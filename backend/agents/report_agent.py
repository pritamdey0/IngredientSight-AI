"""Report Agent — deterministic, template-based report generation (NO Gemini).

The Safety Agent already produced the interpretive content. This agent only
combines that output with the ingredient research data and product information
using fixed Python templates, so it adds ZERO Gemini calls.

The emitted report keeps the exact field names the existing frontend consumes
(product_overview, overall_summary, ingredient_count, ingredient_results,
notable_findings, limitations, consumer_guidance, disclaimer, and per-ingredient
research/evidence/safety blocks).
"""

import logging

logger = logging.getLogger("ingredientsight.report")

_DISCLAIMER = (
    "Automated, evidence-informed overview only. Not medical advice and not a "
    "regulatory safety determination. Ingredient-list analysis alone cannot "
    "establish finished-product safety when concentration and formulation are "
    "unavailable."
)
_BASE_LIMITATIONS = [
    "Concentration, formulation, route of exposure and intended use are unknown and can change risk.",
    "Ingredient-list analysis alone cannot establish the complete safety of a finished product.",
    "Hazard signals describe potential hazards, not realised risk at the product's exposure level.",
    "Evidence derived from literature metadata may not reflect the latest or most relevant studies.",
]
_DEFAULT_GUIDANCE = (
    "Use this as a starting point for your own research. Patch-test new products, "
    "follow label directions, and consult a qualified professional if you have known "
    "allergies, sensitivities or a medical condition."
)


def _index(records: list[dict]) -> dict[str, dict]:
    index: dict[str, dict] = {}
    for record in records:
        key = (record.get("normalized_name") or record.get("ingredient") or record.get("name", ""))
        index[key.strip().casefold()] = record
    return index


def _research_block(record: dict | None) -> dict:
    if not record:
        return {"pubchem": {}, "pubmed": {"papers": [], "url": None}}
    papers = record.get("pubmed_data", []) or []
    pubmed_url = None
    for paper in papers:
        if paper.get("url"):
            pubmed_url = f"https://pubmed.ncbi.nlm.nih.gov/?term={record.get('name', '')}"
            break
    return {
        "pubchem": record.get("pubchem_data", {}) or {},
        "pubmed": {"papers": papers, "url": pubmed_url},
    }


def _evidence_block(evidence: dict | None) -> dict:
    if not evidence:
        return {
            "summary": "No evidence was assembled for this ingredient.",
            "evidence_strength": "Insufficient",
            "known_facts": [],
            "possible_concerns": [],
            "limitations": list(_BASE_LIMITATIONS),
            "source_records": [],
        }
    return {
        "summary": evidence.get("summary"),
        "evidence_strength": evidence.get("evidence_strength", "Insufficient"),
        "known_facts": evidence.get("known_facts", []),
        "possible_concerns": evidence.get("possible_concerns", []),
        "limitations": evidence.get("limitations", []),
        "source_records": evidence.get("source_records", []),
    }


def _safety_block(safety: dict | None, name: str) -> dict:
    if not safety:
        safety = {}
    return {
        "ingredient": safety.get("ingredient") or name,
        "overall_signal": safety.get("overall_signal", "Insufficient evidence"),
        "confidence": safety.get("confidence", "Low"),
        "irritation_or_sensitization": safety.get("irritation_or_sensitization", ""),
        "toxicity_context": safety.get("toxicity_context", ""),
        "usage_context": safety.get("usage_context", ""),
        "what_is_unknown": safety.get("what_is_unknown", []),
        "consumer_note": safety.get("consumer_note", ""),
    }


def _unique(items: list[str]) -> list[str]:
    out: list[str] = []
    for item in items:
        if item and item not in out:
            out.append(item)
    return out


def create_product_report(
    product_name: str | None,
    product_type: str | None,
    ingredients: list[str],
    research_object: dict,
    evidence_package: dict,
    safety_assessment: dict,
    gemini_calls: int | None = None,
) -> dict:
    """Build the final consumer report deterministically (no Gemini call)."""
    research_index = _index(research_object.get("ingredients", []))
    evidence_index = _index(evidence_package.get("ingredients", []))
    safety_index = _index(safety_assessment.get("ingredients", []))

    ingredient_results: list[dict] = []
    for name in ingredients:
        key = name.strip().casefold()
        record = research_index.get(key)
        ingredient_results.append(
            {
                "ingredient": name,
                "research_status": (record or {}).get("research_status"),
                "research": _research_block(record),
                "evidence": _evidence_block(evidence_index.get(key)),
                "safety": _safety_block(safety_index.get(key), name),
                "sources": (record or {}).get("sources", []),
            }
        )

    signals = [
        item["safety"]["overall_signal"]
        for item in ingredient_results
        if item["safety"]["overall_signal"] != "No clear concern found"
    ]
    notable_findings = _unique(list(safety_assessment.get("notable_findings", [])))
    if not notable_findings and signals:
        notable_findings.append(
            f"{len(signals)} ingredient(s) were flagged as 'Potential concern' or 'Insufficient evidence'."
        )

    limitations = _unique(list(_BASE_LIMITATIONS) + list(safety_assessment.get("limitations", [])))

    sources: list[dict] = []
    seen_urls: set[str] = set()
    for item in ingredient_results:
        for source in item.get("sources", []) or []:
            url = source.get("url")
            if url and url not in seen_urls:
                seen_urls.add(url)
                sources.append(source)

    product_summary = safety_assessment.get("product_summary") or (
        f"Analysed {len(ingredient_results)} ingredient(s). "
        "See the per-ingredient findings and their evidence limitations below."
    )

    report = {
        "product_name": product_name,
        "product_type": product_type,
        "ingredient_count": len(ingredient_results),
        "product_overview": product_summary,
        "overall_summary": product_summary,
        "ingredient_results": ingredient_results,
        "notable_findings": notable_findings,
        "limitations": limitations,
        "consumer_guidance": safety_assessment.get("consumer_guidance") or _DEFAULT_GUIDANCE,
        "disclaimer": _DISCLAIMER,
        "sources": sources,
        "research_summary": research_object.get("research_summary", {}),
        "evidence_summary": evidence_package.get("evidence_summary", {}),
    }
    if gemini_calls is not None:
        report["gemini_calls"] = gemini_calls

    logger.info(
        "Report generated for '%s' with %d ingredient(s) and %d source(s).",
        product_name or "product",
        len(ingredient_results),
        len(sources),
    )
    return report

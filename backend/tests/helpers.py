"""Shared fixtures for the optimized-workflow tests (no network calls)."""


def make_pubchem(name: str, found: bool = True, error: str | None = None) -> dict:
    record = {
        "source": "PubChem",
        "query": name,
        "found": found,
        "cid": 753 if found else None,
        "title": name,
        "molecular_formula": "C3H8O3" if found else None,
        "molecular_weight": "92.09" if found else None,
        "iupac_name": "propane-1,2,3-triol" if found else None,
        "url": "https://pubchem.ncbi.nlm.nih.gov/compound/753",
    }
    if error:
        record["error"] = error
    return record


def make_papers(count: int = 1, with_abstract: bool = True, title: str = "skin irritation of X") -> list[dict]:
    papers = []
    for index in range(count):
        pmid = str(1000 + index)
        papers.append(
            {
                "pmid": pmid,
                "title": title,
                "journal": "Journal of Testing",
                "pubdate": "2021",
                "abstract": "mild irritation was observed in some subjects" if with_abstract else "",
                "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
            }
        )
    return papers


def make_research_record(
    name: str,
    *,
    pubchem_found: bool = True,
    papers: list[dict] | None = None,
    signals: list[dict] | None = None,
    status: str = "completed",
) -> dict:
    papers = papers if papers is not None else make_papers()
    if signals is None:
        signals = [{"category": "irritation", "matched_term": "irritation", "pmid": "1000"}] if papers else []
    return {
        "name": name,
        "normalized_name": name,
        "pubchem_data": make_pubchem(name, found=pubchem_found),
        "pubmed_data": papers,
        "hazard_data": {"source": "literature-metadata", "signals": signals, "note": "test"},
        "sources": [{"label": "PubChem compound record", "url": "https://pubchem.ncbi.nlm.nih.gov/compound/753"}],
        "missing": [] if pubchem_found and papers else ["No PubMed literature records found."],
        "research_status": status,
    }


def make_research_object(records: list[dict]) -> dict:
    return {
        "product_name": "Sample Product",
        "ingredients": records,
        "research_summary": {"total_ingredients": len(records)},
    }

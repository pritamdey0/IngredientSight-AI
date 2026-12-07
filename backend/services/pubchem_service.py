"""PubChem REST lookup (direct HTTP, no Gemini).

Used by the batch Research Agent to enrich every ingredient with compound
metadata. All failures degrade to a structured "not found" record so a single
bad name never breaks the product analysis. Results are memoised per name.
"""

import logging
import threading
from urllib.parse import quote

import httpx

logger = logging.getLogger("ingredientsight.pubchem")

BASE = "https://pubchem.ncbi.nlm.nih.gov/rest/pug"
PROPERTIES = (
    "Title,MolecularFormula,MolecularWeight,IUPACName,"
    "CanonicalSMILES,IsomericSMILES,XLogP,TPSA,"
    "HBondDonorCount,HBondAcceptorCount"
)

_cache: dict[str, dict] = {}
_cache_lock = threading.Lock()


def _cache_key(ingredient: str) -> str:
    return ingredient.strip().casefold()


def clear_cache() -> None:
    """Drop the in-memory research cache (used by tests)."""
    with _cache_lock:
        _cache.clear()


def _normalize(raw_properties: list[dict], ingredient: str) -> dict:
    first = raw_properties[0] if raw_properties else {}
    cid = first.get("CID")
    return {
        "source": "PubChem",
        "query": ingredient,
        "found": bool(first),
        "cid": cid,
        "title": first.get("Title"),
        "molecular_formula": first.get("MolecularFormula"),
        "molecular_weight": first.get("MolecularWeight"),
        "iupac_name": first.get("IUPACName"),
        "canonical_smiles": first.get("CanonicalSMILES") or first.get("ConnectivitySMILES"),
        "xlogp": first.get("XLogP"),
        "tpsa": first.get("TPSA"),
        "h_bond_donor_count": first.get("HBondDonorCount"),
        "h_bond_acceptor_count": first.get("HBondAcceptorCount"),
        "properties": raw_properties[:3],
        "url": (
            f"https://pubchem.ncbi.nlm.nih.gov/compound/{cid}"
            if cid
            else f"https://pubchem.ncbi.nlm.nih.gov/#query={quote(ingredient)}"
        ),
    }


def _not_found(ingredient: str, note: str | None = None, error: str | None = None) -> dict:
    record = {
        "source": "PubChem",
        "query": ingredient,
        "found": False,
        "cid": None,
        "properties": [],
        "url": f"https://pubchem.ncbi.nlm.nih.gov/#query={quote(ingredient)}",
    }
    if note:
        record["note"] = note
    if error:
        record["error"] = error
    return record


def _lookup(ingredient: str) -> dict:
    try:
        with httpx.Client(timeout=15) as client:
            response = client.get(
                f"{BASE}/compound/name/{quote(ingredient, safe='')}/property/{PROPERTIES}/JSON"
            )
            if response.status_code == 200:
                props = response.json().get("PropertyTable", {}).get("Properties", [])
                return _normalize(props, ingredient)
            # Try the safer POST endpoint for names containing special characters.
            response = client.post(
                f"{BASE}/compound/name/property/{PROPERTIES}/JSON",
                data={"name": ingredient},
            )
            if response.status_code == 200:
                props = response.json().get("PropertyTable", {}).get("Properties", [])
                return _normalize(props, ingredient)
    except Exception as exc:  # noqa: BLE001 - any network/parse error degrades
        logger.warning("PubChem lookup failed for '%s': %s", ingredient, exc)
        return _not_found(ingredient, error=str(exc))
    return _not_found(ingredient, note="No compound record returned.")


def search_compound(ingredient: str) -> dict:
    """Return PubChem metadata for an ingredient, memoised by normalised name."""
    key = _cache_key(ingredient)
    with _cache_lock:
        cached = _cache.get(key)
    if cached is not None:
        return cached

    result = _lookup(ingredient)
    with _cache_lock:
        _cache[key] = result
    return result

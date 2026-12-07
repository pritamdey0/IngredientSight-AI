"""Safety Agent — ONE Gemini call for the whole ingredient list.

The optimized workflow passes the complete research object + evidence package
to this agent, which analyses every ingredient together in a single structured
Gemini request (split into controlled batches only when the label is genuinely
too large for one payload).

Design guarantees:
- one Gemini call for a normal-sized label; no per-ingredient LLM loop,
- token-aware payload preparation with an explicit, logged fallback when a
  payload is oversized (abstracts are omitted and flagged, never silently lost),
- structured-JSON validation with a graceful degraded result on malformed
  output or exhausted retries,
- hazard is never equated with risk; concentration/formulation/exposure caveats
  and evidence limitations are always carried into the output.
"""

import json
import logging

from core.config import settings
from services.gemini_limiter import LLMUnavailableError
from services.llm_service import estimate_tokens, invoke_json

logger = logging.getLogger("ingredientsight.safety")

_DEFAULT_SIGNAL = "Insufficient evidence"
_VALID_SIGNALS = {
    "No clear concern found",
    "Potential concern",
    "Insufficient evidence",
}


def _ingredient_payload(record: dict, evidence: dict, *, include_abstracts: bool = True) -> dict:
    pubchem = record.get("pubchem_data", {}) or {}
    publications = []
    for paper in record.get("pubmed_data", []) or []:
        item = {
            "pmid": paper.get("pmid"),
            "title": paper.get("title"),
            "journal": paper.get("journal"),
            "pubdate": paper.get("pubdate"),
        }
        if include_abstracts and paper.get("abstract"):
            item["abstract"] = paper["abstract"]
        publications.append(item)

    payload = {
        "name": record.get("name"),
        "normalized_name": record.get("normalized_name"),
        "pubchem": {
            "found": pubchem.get("found"),
            "cid": pubchem.get("cid"),
            "molecular_formula": pubchem.get("molecular_formula"),
            "molecular_weight": pubchem.get("molecular_weight"),
            "iupac_name": pubchem.get("iupac_name"),
        },
        "literature_signals": [
            {
                "category": signal.get("category"),
                "matched_term": signal.get("matched_term"),
                "pmid": signal.get("pmid"),
            }
            for signal in (record.get("hazard_data", {}) or {}).get("signals", [])
        ],
        "evidence_summary": evidence.get("summary"),
        "evidence_strength": evidence.get("evidence_strength"),
        "known_facts": evidence.get("known_facts", []),
        "possible_concerns": evidence.get("possible_concerns", []),
        "publications": publications,
        "missing": record.get("missing", []),
        "research_status": record.get("research_status"),
    }
    return payload


def _prepare_payloads(research_object: dict, evidence_index: dict[str, dict]) -> list[dict]:
    """Build per-ingredient payloads, dropping abstracts only if oversized."""
    records = research_object.get("ingredients", [])
    payloads = [
        _ingredient_payload(
            record,
            evidence_index.get((record.get("normalized_name") or record.get("name", "")).strip().casefold(), {}),
        )
        for record in records
    ]

    total_chars = len(json.dumps(payloads, ensure_ascii=False))
    if total_chars > settings.safety_batch_max_chars:
        logger.warning(
            "Safety payload is %d chars (~%d tokens), above the %d-char budget; "
            "omitting PubMed abstracts and flagging each ingredient.",
            total_chars,
            total_chars // max(1, settings.chars_per_token),
            settings.safety_batch_max_chars,
        )
        payloads = [
            _ingredient_payload(
                record,
                evidence_index.get(
                    (record.get("normalized_name") or record.get("name", "")).strip().casefold(), {}
                ),
                include_abstracts=False,
            )
            for record in records
        ]
        for payload in payloads:
            payload["abstracts_omitted_for_payload"] = True
    return payloads


def _chunk(payloads: list[dict]) -> list[list[dict]]:
    """Split payloads into batches bounded by ingredient count and char budget."""
    batches: list[list[dict]] = []
    current: list[dict] = []
    current_chars = 0
    for payload in payloads:
        size = len(json.dumps(payload, ensure_ascii=False))
        over_count = len(current) >= settings.safety_batch_max_ingredients
        over_chars = bool(current) and current_chars + size > settings.safety_batch_max_chars
        if current and (over_count or over_chars):
            batches.append(current)
            current = []
            current_chars = 0
        current.append(payload)
        current_chars += size
    if current:
        batches.append(current)
    return batches


def _build_prompt(batch: list[dict], product_name: str | None, product_type: str | None, index: int, total: int) -> str:
    return f"""You are an evidence-informed cosmetic/consumer-product safety assistant.
Product name: {product_name or "not specified"}
Product type: {product_type or "not specified"}
This is batch {index} of {total}. Analyse EVERY ingredient listed below, separately.

Return ONLY a JSON object with this exact shape:
{{
  "ingredients": [
    {{
      "name": "<ingredient name>",
      "normalized_name": "<normalized name>",
      "overall_signal": "No clear concern found" | "Potential concern" | "Insufficient evidence",
      "irritation_or_sensitization": "<short text or empty string>",
      "toxicity_context": "<short text or empty string>",
      "usage_context": "<short text or empty string>",
      "confidence": "Low" | "Moderate" | "High",
      "what_is_unknown": ["<short item>", ...],
      "consumer_note": "<1-2 sentence plain-language note>"
    }}
  ],
  "product_summary": "<short overall summary>",
  "notable_findings": ["<short item>", ...],
  "limitations": ["<short item>", ...],
  "consumer_guidance": "<short guidance>"
}}

Rules:
- Use ONLY the supplied evidence; never invent study results, concentrations, citations or source URLs.
- A hazard signal does not make an ingredient unsafe: consider concentration, formulation, route of exposure and intended product use.
- Distinguish established hazards from possible risks and uncertain findings; say "Insufficient evidence" when data is missing.
- Do not claim an ingredient (or the product) is universally safe or unsafe; this is not a regulatory determination.
- State that an ingredient list alone cannot establish finished-product safety when concentration/formulation are unknown.
- Output valid JSON only, with no surrounding prose.

Research data (JSON):
{json.dumps(batch, ensure_ascii=False)}
"""


def _normalize_item(item: dict, fallback: dict) -> dict:
    signal = item.get("overall_signal")
    if signal not in _VALID_SIGNALS:
        signal = _DEFAULT_SIGNAL
    return {
        "ingredient": item.get("name") or fallback.get("name"),
        "normalized_name": item.get("normalized_name") or fallback.get("normalized_name"),
        "overall_signal": signal,
        "irritation_or_sensitization": item.get("irritation_or_sensitization") or "",
        "toxicity_context": item.get("toxicity_context") or "",
        "usage_context": item.get("usage_context") or "",
        "confidence": item.get("confidence") or "Low",
        "what_is_unknown": item.get("what_is_unknown") or [
            "Concentration and finished-product formulation are unknown."
        ],
        "consumer_note": item.get("consumer_note") or "",
    }


def _degraded_batch(batch: list[dict], reason: str) -> dict:
    """Deterministic fallback when a batch cannot be assessed by the model."""
    return {
        "ingredients": [
            _normalize_item(
                {
                    "name": payload.get("name"),
                    "normalized_name": payload.get("normalized_name"),
                    "overall_signal": _DEFAULT_SIGNAL,
                    "what_is_unknown": [reason],
                    "consumer_note": (
                        "This ingredient could not be assessed automatically. "
                        "Re-run the analysis later or review the linked sources."
                    ),
                },
                payload,
            )
            for payload in batch
        ],
        "product_summary": None,
        "notable_findings": [],
        "limitations": [reason],
        "consumer_guidance": None,
    }


def _call_batch(batch: list[dict], product_name: str | None, product_type: str | None, index: int, total: int) -> dict:
    prompt = _build_prompt(batch, product_name, product_type, index, total)
    logger.info(
        "Safety batch %d/%d: %d ingredient(s), ~%d estimated tokens.",
        index,
        total,
        len(batch),
        estimate_tokens(prompt),
    )
    try:
        parsed = invoke_json(prompt, label=f"safety:batch{index}")
    except LLMUnavailableError as exc:
        logger.warning("Safety batch %d unavailable: %s", index, exc)
        return _degraded_batch(batch, "The language model was rate limited or unavailable.")

    if not isinstance(parsed.get("ingredients"), list):
        logger.warning("Safety batch %d returned malformed/structured-invalid JSON.", index)
        return _degraded_batch(batch, "The language model returned an unreadable response for this batch.")

    fallback_by_key = {
        (payload.get("normalized_name") or payload.get("name", "")).strip().casefold(): payload
        for payload in batch
    }
    normalized = []
    for item in parsed["ingredients"]:
        if not isinstance(item, dict):
            continue
        key = (item.get("normalized_name") or item.get("name", "")).strip().casefold()
        fallback = fallback_by_key.get(key)
        if fallback is None:
            continue
        normalized.append(_normalize_item(item, fallback))

    return {
        "ingredients": normalized,
        "product_summary": parsed.get("product_summary"),
        "notable_findings": [str(x) for x in parsed.get("notable_findings", []) if x],
        "limitations": [str(x) for x in parsed.get("limitations", []) if x],
        "consumer_guidance": parsed.get("consumer_guidance"),
    }


def _merge(batch_results: list[dict], payloads: list[dict]) -> dict:
    by_key: dict[str, dict] = {}
    notable: list[str] = []
    limitations: list[str] = []
    product_summary = None
    consumer_guidance = None

    for result in batch_results:
        for item in result.get("ingredients", []):
            key = (item.get("normalized_name") or item.get("ingredient", "")).strip().casefold()
            by_key[key] = item
        for finding in result.get("notable_findings", []):
            if finding not in notable:
                notable.append(finding)
        for limitation in result.get("limitations", []):
            if limitation not in limitations:
                limitations.append(limitation)
        if product_summary is None and result.get("product_summary"):
            product_summary = result["product_summary"]
        if consumer_guidance is None and result.get("consumer_guidance"):
            consumer_guidance = result["consumer_guidance"]

    ordered: list[dict] = []
    for payload in payloads:
        key = (payload.get("normalized_name") or payload.get("name", "")).strip().casefold()
        ordered.append(by_key.get(key) or _normalize_item({}, payload))

    return {
        "ingredients": ordered,
        "product_summary": product_summary,
        "notable_findings": notable,
        "limitations": limitations,
        "consumer_guidance": consumer_guidance,
    }


def assess_safety(
    research_object: dict,
    evidence_package: dict,
    product_name: str | None = None,
    product_type: str | None = None,
) -> dict:
    """Assess ALL ingredients in a single Gemini call (batched only if oversized)."""
    from agents.evidence_agent import index_evidence

    payloads = _prepare_payloads(research_object, index_evidence(evidence_package))
    if not payloads:
        return {
            "ingredients": [],
            "product_summary": None,
            "notable_findings": [],
            "limitations": ["No ingredients were available for assessment."],
            "consumer_guidance": None,
            "batches": 0,
            "llm_status": "no_input",
        }

    batches = _chunk(payloads)
    logger.info(
        "Safety Agent: %d ingredient(s) in %d Gemini batch(es).", len(payloads), len(batches)
    )

    batch_results = [
        _call_batch(batch, product_name, product_type, index, len(batches))
        for index, batch in enumerate(batches, start=1)
    ]
    merged = _merge(batch_results, payloads)
    merged["batches"] = len(batches)
    merged["llm_status"] = "ok"
    return merged

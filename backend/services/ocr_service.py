"""Gemini Vision OCR for product-label photos.

Extracts the ingredient (INCI) declaration from a product image using ONE
multimodal Gemini request and returns a validated, structured object:

    image bytes ──► Gemini Vision OCR ──► {product_name, ingredients, warnings, ...}
                                                    │
                                                    ▼
                     Research → Evidence → Safety → Report

This replaces the previous Tesseract/Pillow pipeline (both removed). The request
goes through :mod:`services.gemini_limiter`, so it shares the process-wide rate
limit, retry policy and call counters with the rest of the app, and retries are
bounded (it never retries endlessly).
"""

from __future__ import annotations

import json
import logging
import re
import threading
from typing import Any

from google import genai
from google.genai import types

from core.config import settings
from services.gemini_limiter import call_with_retry

logger = logging.getLogger("ingredientsight.ocr")

# Formats accepted from the upload endpoint; sent to Gemini as an inline part.
_SUPPORTED_MIME_TYPES = {"image/jpeg", "image/png", "image/webp"}
_MIME_ALIASES = {"image/jpg": "image/jpeg"}

_OCR_PROMPT = (
    "You are a precise OCR engine for cosmetic and personal-care product labels.\n"
    "Read the INGREDIENT (INCI) declaration printed on this photo and extract it.\n\n"
    "Rules:\n"
    "- Transcribe ingredient names EXACTLY as printed: keep the original spelling, "
    "punctuation, commas, brackets and their original order.\n"
    "- Split the declaration into individual ingredient names for 'ingredients'.\n"
    "- Do NOT guess, translate, correct, merge, reorder, add or invent ingredients. "
    "Only report text that is actually visible on the label.\n"
    "- Include everything between the 'Ingredients'/'INGREDIENTS' heading and the next "
    "heading (e.g. directions/warnings), including text across multiple columns.\n"
    "- 'product_name' is the product/brand name if clearly visible, otherwise an empty string.\n"
    "- 'other_detected_text' is any other readable label text (warnings, directions, numbers); "
    "keep it short.\n"
    "- 'ocr_confidence' is your honest assessment: high, medium or low.\n"
    "- 'warnings' lists concrete reasons the read may be unreliable (e.g. 'text is blurry', "
    "'part of the list is cut off', 'glare across the list'); use an empty list if none.\n"
    "- If no ingredient declaration is visible or readable, return empty strings/arrays and "
    "explain why in 'warnings'.\n\n"
    "Return only the requested JSON object."
)

_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "product_name": {"type": "string"},
        "ingredients_text": {
            "type": "string",
            "description": "The full ingredient declaration verbatim as one string.",
        },
        "ingredients": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Individual ingredient names, in the order printed.",
        },
        "other_detected_text": {"type": "string"},
        "ocr_confidence": {"type": "string", "enum": ["high", "medium", "low"]},
        "warnings": {"type": "array", "items": {"type": "string"}},
    },
    "required": [
        "product_name",
        "ingredients_text",
        "ingredients",
        "other_detected_text",
        "ocr_confidence",
        "warnings",
    ],
    "propertyOrdering": [
        "product_name",
        "ingredients_text",
        "ingredients",
        "other_detected_text",
        "ocr_confidence",
        "warnings",
    ],
}

_client: genai.Client | None = None
_client_lock = threading.Lock()


def _api_key() -> str:
    """Prefer ``GEMINI_API_KEY``; fall back to the shared ``GOOGLE_API_KEY``."""
    return settings.gemini_api_key or settings.google_api_key


def _get_client() -> genai.Client:
    global _client
    if not _api_key():
        raise RuntimeError(
            "GEMINI_API_KEY (or GOOGLE_API_KEY) is missing. Add it to backend/.env"
        )
    if _client is None:
        with _client_lock:
            if _client is None:
                _client = genai.Client(
                    api_key=_api_key(),
                    http_options=types.HttpOptions(
                        timeout=int(settings.ocr_timeout_seconds * 1000)
                    ),
                )
    return _client


def _normalize_mime(mime_type: str | None) -> str:
    mime = (mime_type or "").split(";", 1)[0].strip().lower()
    return _MIME_ALIASES.get(mime, mime)


def _generate(image_bytes: bytes, mime_type: str) -> Any:
    """Issue the single multimodal OCR request (called under the shared limiter)."""
    client = _get_client()
    return client.models.generate_content(
        model=settings.ocr_model,
        contents=[
            types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
            _OCR_PROMPT,
        ],
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=_RESPONSE_SCHEMA,
            temperature=0.0,
        ),
    )


def _response_text(response: Any) -> str:
    """Best-effort text extraction from a Gemini response."""
    try:
        text = response.text
    except Exception:  # noqa: BLE001 - ``.text`` raises when there is no text part
        text = None
    if isinstance(text, str) and text.strip():
        return text

    parts: list[str] = []
    for candidate in getattr(response, "candidates", None) or []:
        content = getattr(candidate, "content", None)
        for part in getattr(content, "parts", None) or []:
            part_text = getattr(part, "text", None)
            if part_text:
                parts.append(part_text)
    return "".join(parts)


def _extract_json_object(text: str) -> str:
    """Trim to the outermost ``{ ... }`` span, tolerating fences and prose."""
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.split("\n", 1)[-1]
        stripped = stripped.rsplit("```", 1)[0].strip()
    start, end = stripped.find("{"), stripped.rfind("}")
    if start != -1 and end != -1 and end > start:
        return stripped[start : end + 1]
    return stripped


def _parse_json(text: str) -> dict[str, Any] | None:
    """Parse a JSON object, returning ``None`` (never raising) when malformed."""
    try:
        parsed = json.loads(_extract_json_object(text))
    except (json.JSONDecodeError, ValueError):
        logger.warning("Gemini Vision OCR returned non-JSON content.")
        return None
    return parsed if isinstance(parsed, dict) else None


def _clean_str(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _clean_list(values: Any) -> list[str]:
    if not isinstance(values, list):
        return []
    return [text for text in (_clean_str(v) for v in values) if text]


def _coerce(data: dict[str, Any] | None) -> dict[str, Any]:
    """Validate and normalise the model output into the fixed OCR shape."""
    if not data:
        return {
            "product_name": "",
            "ingredients_text": "",
            "ingredients": [],
            "other_detected_text": "",
            "ocr_confidence": "low",
            "warnings": ["The OCR model did not return a readable result."],
        }

    confidence = _clean_str(data.get("ocr_confidence")).lower()
    if confidence not in {"high", "medium", "low"}:
        confidence = "low"

    ingredients = _clean_list(data.get("ingredients"))
    if not ingredients:
        # Defensive: if only the free-text declaration came back, split it.
        text = _clean_str(data.get("ingredients_text"))
        if text:
            ingredients = [
                part.strip(" .:-()")
                for part in re.split(r"[,;•|]", text)
                if len(part.strip()) > 2
            ]

    return {
        "product_name": _clean_str(data.get("product_name")),
        "ingredients_text": _clean_str(data.get("ingredients_text")),
        "ingredients": ingredients,
        "other_detected_text": _clean_str(data.get("other_detected_text")),
        "ocr_confidence": confidence,
        "warnings": _clean_list(data.get("warnings")),
    }


def extract_label_from_image(image_bytes: bytes, mime_type: str | None = None) -> dict[str, Any]:
    """Run Gemini Vision OCR once and return the validated structured result.

    Returns a dict with ``product_name``, ``ingredients_text``, ``ingredients``,
    ``other_detected_text``, ``ocr_confidence`` and ``warnings``. Raises
    :class:`ValueError` for an unusable upload, and
    :class:`services.gemini_limiter.LLMUnavailableError` when Gemini stays
    unavailable after the bounded retries.
    """
    mime = _normalize_mime(mime_type)
    if mime not in _SUPPORTED_MIME_TYPES:
        raise ValueError(f"Unsupported image type '{mime_type}'. Use JPG, JPEG, PNG or WEBP.")
    if not image_bytes:
        raise ValueError("The image is empty.")

    response = call_with_retry(
        lambda _prompt: _generate(image_bytes, mime),
        _OCR_PROMPT,
        label="gemini-vision-ocr",
    )
    result = _coerce(_parse_json(_response_text(response)))
    logger.info(
        "Gemini Vision OCR: %d ingredient(s), confidence=%s, %d warning(s).",
        len(result["ingredients"]),
        result["ocr_confidence"],
        len(result["warnings"]),
    )
    return result

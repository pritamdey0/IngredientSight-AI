"""Gemini access point.

All calls go through :mod:`services.gemini_limiter` so the shared rate limit,
retry policy and call counters apply no matter which agent or worker thread is
calling. The optimized workflow issues a single Gemini request per product (the
Safety Agent), so this module is intentionally small.
"""

import json
import logging
import threading
from typing import Any

from langchain_google_genai import ChatGoogleGenerativeAI

from core.config import settings
from services.gemini_limiter import call_with_retry, serving_model_name

logger = logging.getLogger("ingredientsight.llm")

_llm: ChatGoogleGenerativeAI | None = None
_llm_lock = threading.Lock()


def _build_llm() -> ChatGoogleGenerativeAI:
    return ChatGoogleGenerativeAI(
        model=settings.google_model,
        google_api_key=settings.google_api_key,
        timeout=60,
        # Retries are handled centrally so every attempt counts against the
        # shared rate limit instead of retrying invisibly inside the SDK.
        max_retries=0,
    )


def get_llm() -> ChatGoogleGenerativeAI:
    global _llm
    if not settings.google_api_key:
        raise RuntimeError("GOOGLE_API_KEY is missing. Add it to backend/.env")
    if _llm is None:
        with _llm_lock:
            if _llm is None:
                _llm = _build_llm()
                _log_model_routing()
    return _llm


def _log_model_routing() -> None:
    """Record which model is configured and which one actually serves it."""
    serving = serving_model_name(settings.google_model)
    if serving != settings.google_model:
        logger.info(
            "Configured model '%s' is served by '%s'; the Gemini quota applies to the serving model.",
            settings.google_model,
            serving,
        )
    else:
        logger.info("Using Gemini model '%s'.", settings.google_model)


def estimate_tokens(text: str) -> int:
    """Cheap token estimate used for payload-size validation before calling Gemini."""
    ratio = max(1, settings.chars_per_token)
    return len(text) // ratio + 1


def _extract_json_object(text: str) -> str:
    """Best-effort extraction of a JSON object from a model reply.

    Handles fenced code blocks and leading/trailing prose by trimming to the
    outermost ``{ ... }`` span.
    """
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.split("\n", 1)[-1]
        stripped = stripped.rsplit("```", 1)[0].strip()
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start != -1 and end != -1 and end > start:
        return stripped[start : end + 1]
    return stripped


def parse_json_object(text: str) -> dict[str, Any] | None:
    """Parse a JSON object from raw model text, or return ``None`` if malformed."""
    try:
        parsed = json.loads(_extract_json_object(text))
    except (json.JSONDecodeError, ValueError):
        return None
    return parsed if isinstance(parsed, dict) else None


def invoke_json(prompt: str, *, label: str = "gemini") -> dict:
    """Call Gemini through the shared limiter and parse a JSON object reply.

    Returns ``{"raw_response": text}`` when the reply is not valid JSON so that
    callers can detect the malformed response and degrade gracefully instead of
    crashing.
    """
    llm = get_llm()
    response = call_with_retry(lambda text: llm.invoke(text), prompt, label=label)

    content = response.content
    if isinstance(content, list):
        content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
    text = str(content).strip()

    parsed = parse_json_object(text)
    if parsed is None:
        logger.warning("%s: Gemini returned non-JSON content; returning raw response.", label)
        return {"raw_response": text}
    return parsed

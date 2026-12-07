"""Centralized Gemini rate limiting, retry handling and call accounting.

Every Gemini call in the application goes through :func:`call_with_retry`, so
the whole process shares one sliding-window budget, one concurrency cap and one
set of counters.

The optimized workflow fans out only ONE Gemini request per product (the Safety
Agent), so the limiter mostly protects against concurrent product jobs rather
than against per-ingredient fan-out. Retries cover 429/RESOURCE_EXHAUSTED as
well as transient 5xx / network errors, with exponential backoff plus jitter,
honouring Google's suggested delay when present.

Nothing here is web-framework specific: it is plain ``threading``, so it works
with the LangGraph nodes and the background worker that already exist.
"""

from __future__ import annotations

import logging
import random
import re
import threading
import time
from collections import deque
from contextlib import contextmanager
from typing import Any, Callable

import httpx

from core.config import settings

logger = logging.getLogger("ingredientsight.gemini")

# Google reports the suggested wait in a few different shapes depending on
# which layer raised the error, so match all of the common ones.
_RETRY_DELAY_PATTERNS = (
    re.compile(r"retry in ([\d.]+)\s*s", re.IGNORECASE),
    re.compile(r"retry_?delay['\"]?\s*[:=]\s*['\"]?(\d+(?:\.\d+)?)s", re.IGNORECASE),
    re.compile(r"'seconds'\s*:\s*(\d+)", re.IGNORECASE),
    re.compile(r"retry_delay\s*\{\s*seconds:\s*(\d+)", re.IGNORECASE),
    re.compile(r"retry.?after[\"'\s:]*([\d.]+)", re.IGNORECASE),
)

# HTTP status codes worth retrying: rate limiting plus transient server errors.
_RETRYABLE_HTTP_CODES = {408, 429, 500, 502, 503, 504}

# gRPC-style status strings worth retrying.
_RETRYABLE_STATUS_STRINGS = {
    "RESOURCE_EXHAUSTED",
    "INTERNAL",
    "UNAVAILABLE",
    "DEADLINE_EXCEEDED",
    "ABORTED",
    "UNKNOWN",
}

_RETRYABLE_TEXT_TOKENS = (
    "429",
    "500",
    "503",
    "RESOURCE_EXHAUSTED",
    "RATE LIMIT",
    "QUOTA",
    "OVERLOADED",
    "TEMPORARILY UNAVAILABLE",
    "SERVICE UNAVAILABLE",
    "DEADLINE EXCEEDED",
    "INTERNAL ERROR",
    "TIMED OUT",
    "TIMEOUT",
    "CONNECTION RESET",
    "CONNECTION ABORTED",
)


class LLMUnavailableError(RuntimeError):
    """Raised when a Gemini request keeps failing after all retry attempts."""


class GeminiStats:
    """Thread-safe counters so each analysis can report its Gemini usage."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.calls = 0
        self.retries = 0
        self.rate_limited = 0
        self.failures = 0

    def reset(self) -> None:
        with self._lock:
            self.calls = 0
            self.retries = 0
            self.rate_limited = 0
            self.failures = 0

    def record_call(self, *, retry: bool = False) -> None:
        with self._lock:
            self.calls += 1
            if retry:
                self.retries += 1

    def record_rate_limit(self) -> None:
        with self._lock:
            self.rate_limited += 1

    def record_failure(self) -> None:
        with self._lock:
            self.failures += 1

    def snapshot(self) -> dict[str, int]:
        with self._lock:
            return {
                "calls": self.calls,
                "retries": self.retries,
                "rate_limited": self.rate_limited,
                "failures": self.failures,
            }


# One stats object for the whole process; analyses diff it before/after.
stats = GeminiStats()


def snapshot_stats() -> dict[str, int]:
    return stats.snapshot()


def reset_stats() -> None:
    stats.reset()


def serving_model_name(model_name: str) -> str:
    """Return the model that actually serves the request.

    Google rerouted the ``gemini-2.5-*`` aliases to Gemini 3.x serving models.
    ``langchain-google-genai`` keeps the mapping; read it defensively so this
    stays correct if the library changes, and fall back to the configured name.
    """
    try:
        from langchain_google_genai.chat_models import _REROUTED_GEMINI_25_MODELS

        normalized = model_name.lower().rsplit("/", 1)[-1]
        return _REROUTED_GEMINI_25_MODELS.get(normalized, model_name)
    except Exception:  # pragma: no cover - only when the private map disappears
        return model_name


def _redact(text: str) -> str:
    """Strip the configured API key (and obvious key params) from a message."""
    key = settings.google_api_key
    if key and key in text:
        text = text.replace(key, "[redacted]")
    return re.sub(r"(?i)(x-goog-api-key|key)=[\w.\-]+", r"\1=[redacted]", text)


def _is_rate_limit_error(exc: BaseException) -> bool:
    code = getattr(exc, "code", None)
    if isinstance(code, int) and code == 429:
        return True
    status = getattr(exc, "status", None)
    if isinstance(status, str) and status.upper() == "RESOURCE_EXHAUSTED":
        return True
    text = str(exc).upper()
    return (
        "429" in text
        or "RESOURCE_EXHAUSTED" in text
        or "RATE LIMIT" in text
        or "QUOTA" in text
    )


def _is_retryable_error(exc: BaseException) -> bool:
    """True for rate limits, transient 5xx and network errors worth a retry."""
    for attr in ("code", "status_code"):
        code = getattr(exc, attr, None)
        if isinstance(code, int) and code in _RETRYABLE_HTTP_CODES:
            return True
    status = getattr(exc, "status", None)
    if isinstance(status, str) and status.upper() in _RETRYABLE_STATUS_STRINGS:
        return True
    if isinstance(exc, (httpx.TransportError, httpx.TimeoutException)):
        return True
    if isinstance(exc, (TimeoutError, ConnectionError)):
        return True
    text = str(exc).upper()
    return any(token in text for token in _RETRYABLE_TEXT_TOKENS)


def _suggested_retry_delay(exc: BaseException) -> float | None:
    """Google's suggested retry delay in seconds, when the error carries one."""
    text = str(exc)
    for pattern in _RETRY_DELAY_PATTERNS:
        match = pattern.search(text)
        if match:
            try:
                return float(match.group(1))
            except ValueError:
                continue

    retry_delay = getattr(exc, "retry_delay", None)
    if retry_delay is not None:
        seconds = getattr(retry_delay, "seconds", None)
        if seconds is not None:
            return float(seconds)
        try:
            return float(retry_delay)
        except (TypeError, ValueError):
            pass
    return None


def _backoff_delay(attempt: int, suggested: float | None) -> float:
    """Exponential backoff with jitter, floored by Google's suggestion."""
    base = max(0.1, settings.gemini_retry_base_delay)
    cap = max(base, settings.gemini_retry_max_delay)
    exponential = min(cap, base * (2 ** (attempt - 1)))
    delay = exponential + random.uniform(0, exponential * 0.5)
    if suggested is not None:
        delay = max(delay, suggested) + random.uniform(0, 1.0)
    return min(delay, cap)


class SlidingWindowLimiter:
    """Thread-safe limiter: at most ``max_calls`` per ``period`` seconds.

    Also caps how many requests are in flight at once, so several concurrent
    product analyses cannot open a burst of simultaneous connections.
    """

    def __init__(self, max_calls: int, period_seconds: float, max_concurrent: int):
        self._max_calls = max(1, max_calls)
        self._period = max(1.0, period_seconds)
        self._timestamps: deque[float] = deque()
        self._lock = threading.Lock()
        self._slots = threading.BoundedSemaphore(max(1, max_concurrent))

    @property
    def max_calls(self) -> int:
        return self._max_calls

    @property
    def period_seconds(self) -> float:
        return self._period

    @contextmanager
    def slot(self):
        """Block until a concurrency slot and a rate slot are both available."""
        self._slots.acquire()
        try:
            self._wait_for_rate_slot()
            yield
        finally:
            self._slots.release()

    def _wait_for_rate_slot(self) -> None:
        while True:
            with self._lock:
                now = time.monotonic()
                while self._timestamps and now - self._timestamps[0] >= self._period:
                    self._timestamps.popleft()
                if len(self._timestamps) < self._max_calls:
                    self._timestamps.append(now)
                    logger.debug(
                        "Rate slot acquired (%d/%d in the last %.0fs).",
                        len(self._timestamps),
                        self._max_calls,
                        self._period,
                    )
                    return
                used = len(self._timestamps)
                wait_for = self._period - (now - self._timestamps[0])
            wait_for = max(wait_for, 0.05)
            logger.info(
                "Gemini rate limit reached (%d/%d used in %.0fs); waiting %.2fs before the next call.",
                used,
                self._max_calls,
                self._period,
                wait_for,
            )
            time.sleep(wait_for)


# One limiter for the whole process: shared by every agent and worker thread.
limiter = SlidingWindowLimiter(
    max_calls=settings.gemini_max_requests_per_minute,
    period_seconds=60.0,
    max_concurrent=settings.gemini_max_concurrent_requests,
)


def call_with_retry(invoke: Callable[[str], Any], prompt: str, *, label: str = "gemini") -> Any:
    """Run ``invoke(prompt)`` under the shared rate limit, retrying transient errors.

    Only retryable errors (429/RESOURCE_EXHAUSTED, transient 5xx and network
    failures) are retried, with exponential backoff plus jitter that honours
    Google's suggested delay. Other errors propagate immediately. After the
    retry budget is exhausted :class:`LLMUnavailableError` is raised. Retries are
    bounded by ``settings.gemini_max_retries``.
    """
    attempt = 0
    last_error: BaseException | None = None

    while attempt < settings.gemini_max_retries:
        attempt += 1
        try:
            with limiter.slot():
                started = time.monotonic()
                stats.record_call(retry=attempt > 1)
                response = invoke(prompt)
            logger.info(
                "%s: Gemini response received (attempt %d, %.2fs).",
                label,
                attempt,
                time.monotonic() - started,
            )
            return response
        except Exception as exc:  # noqa: BLE001 - classified below
            last_error = exc
            if not _is_retryable_error(exc):
                logger.error("%s: Gemini call failed: %s", label, _redact(str(exc)))
                raise
            rate_limited = _is_rate_limit_error(exc)
            if rate_limited:
                stats.record_rate_limit()
            if attempt >= settings.gemini_max_retries:
                break
            suggested = _suggested_retry_delay(exc)
            delay = _backoff_delay(attempt, suggested)
            logger.warning(
                "%s: %s on attempt %d/%d%s; retrying in %.2fs.",
                label,
                "rate limited" if rate_limited else "transient Gemini error",
                attempt,
                settings.gemini_max_retries,
                f" (server suggested {suggested:.0f}s)" if suggested else "",
                delay,
            )
            time.sleep(delay)

    stats.record_failure()
    logger.error(
        "%s: giving up after %d attempts of repeated Gemini failures.",
        label,
        settings.gemini_max_retries,
    )
    raise LLMUnavailableError(
        f"Gemini unavailable after {settings.gemini_max_retries} attempts: "
        f"{_redact(str(last_error))}"
    )

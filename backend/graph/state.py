from typing import TypedDict, Any


class ProductState(TypedDict, total=False):
    # Inputs
    ingredients: list[str]
    product_name: str | None
    product_type: str | None

    # Research Agent → ONE combined research object for every ingredient
    research: dict[str, Any]
    # Evidence Agent → clean, per-ingredient evidence package (Python only)
    evidence: dict[str, Any]
    # Safety Agent → structured safety assessment (ONE Gemini call)
    safety: dict[str, Any]
    # Report Agent → final deterministic report
    report: dict[str, Any]

    # Per-workflow memo of finished ingredient research, keyed by normalised
    # ingredient name, so repeated ingredients are researched only once.
    cache: dict[str, dict[str, Any]]

    # Number of Gemini requests issued for this analysis (for logging/telemetry).
    gemini_calls: int

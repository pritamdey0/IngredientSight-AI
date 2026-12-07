from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    google_api_key: str = ""
    google_model: str = "gemini-2.5-flash"
    pubmed_email: str = "ingredient-sight@example.com"
    max_ingredients: int = 50

    # ── Gemini Vision OCR ───────────────────────────────────────────────────
    # Label OCR uses a multimodal Gemini model via the official google-genai
    # SDK. ``GEMINI_API_KEY`` is preferred; it falls back to the shared
    # ``GOOGLE_API_KEY`` so a single key can serve the whole application.
    gemini_api_key: str = ""
    ocr_model: str = "gemini-2.5-flash"
    ocr_timeout_seconds: float = 60.0

    # ── Gemini rate limiting ────────────────────────────────────────────────
    # Free tier allows ~15 generate-content requests per minute per project for
    # the *serving* model (gemini-2.5-flash is served by gemini-3.5-flash-lite).
    # Stay below that; the whole process shares one budget.
    gemini_max_requests_per_minute: int = 12
    gemini_max_concurrent_requests: int = 2
    gemini_max_retries: int = 5
    gemini_retry_base_delay: float = 2.0
    gemini_retry_max_delay: float = 60.0

    # ── Safety agent payload batching ───────────────────────────────────────
    # The Safety Agent analyses the WHOLE ingredient list in one Gemini call.
    # These bounds only kick in for very large labels; a normal label stays a
    # single call. Batches are merged deterministically and nothing is silently
    # dropped (oversized fields are omitted and explicitly flagged instead).
    safety_batch_max_ingredients: int = 25
    safety_batch_max_chars: int = 60000
    # Rough characters-per-token ratio used to validate payload size.
    chars_per_token: int = 4

    # ── Research (PubChem / PubMed) ─────────────────────────────────────────
    # These are direct HTTP API calls, not Gemini calls, so they may run in
    # parallel more aggressively than the Gemini limiter allows.
    research_max_workers: int = 6
    pubmed_max_results: int = 5
    pubmed_fetch_abstracts: bool = True
    # Optional NCBI API key. Raises the E-utilities limit from ~3 to 10 req/s.
    pubmed_api_key: str = ""
    # Minimum seconds between PubMed HTTP calls (throttle shared by all workers).
    pubmed_request_interval: float = 0.34

    # ── Deployment ──────────────────────────────────────────────────────────
    # Comma-separated list of browser origins allowed to call the API, or "*"
    # to allow any origin (development default). Set this to your deployed
    # frontend origin in production, e.g. "https://ingredientsight.vercel.app".
    cors_origins: str = "*"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()

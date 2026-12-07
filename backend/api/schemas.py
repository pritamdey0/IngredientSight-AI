from pydantic import BaseModel, Field
from typing import Any


class IngredientRequest(BaseModel):
    ingredients: list[str] = Field(min_length=1, max_length=50)
    product_name: str | None = None
    product_type: str | None = None


class OcrResult(BaseModel):
    product_name: str | None = None
    ingredients_text: str | None = None
    ingredients: list[str] = Field(default_factory=list)
    other_detected_text: str | None = None
    ocr_confidence: str | None = None
    warnings: list[str] = Field(default_factory=list)


class JobCreated(BaseModel):
    job_id: str
    status: str
    message: str
    # Populated for the image path only; None for text submissions.
    ocr: OcrResult | None = None


class JobStatus(BaseModel):
    job_id: str
    status: str
    progress: int = 0
    message: str = ""
    error: str | None = None


class AnalysisReport(BaseModel):
    job_id: str
    status: str
    report: dict[str, Any] | None = None
    error: str | None = None

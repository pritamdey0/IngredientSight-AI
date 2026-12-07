from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from api.schemas import IngredientRequest, JobCreated, JobStatus, AnalysisReport, OcrResult
from services.ocr_service import extract_label_from_image
from services.gemini_limiter import LLMUnavailableError
from services.ingredient_normalizer import normalize_ingredients
from workers.analysis_worker import submit_analysis, get_job, get_job_report

router = APIRouter()


@router.post("/analyze", response_model=JobCreated)
def analyze_ingredients(payload: IngredientRequest):
    cleaned = normalize_ingredients(payload.ingredients)
    if not cleaned:
        raise HTTPException(status_code=422, detail="No valid ingredients were provided.")
    job_id = submit_analysis(
        ingredients=cleaned,
        product_name=payload.product_name,
        product_type=payload.product_type,
    )
    return JobCreated(job_id=job_id, status="queued", message="Analysis started in background.")


@router.post("/analyze-image", response_model=JobCreated)
async def analyze_image(
    file: UploadFile = File(...),
    product_name: str | None = Form(default=None),
    product_type: str | None = Form(default=None),
):
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=415, detail="Please upload an image file.")
    image_bytes = await file.read()
    if len(image_bytes) > 12 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Image must be smaller than 12 MB.")

    # ONE Gemini Vision request extracts the full ingredient list from the photo.
    try:
        ocr = extract_label_from_image(image_bytes, file.content_type)
    except LLMUnavailableError as exc:
        raise HTTPException(status_code=503, detail=f"Gemini Vision OCR is unavailable: {exc}")
    except ValueError as exc:
        raise HTTPException(status_code=415, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"OCR failed: {exc}")

    ingredients = normalize_ingredients(ocr["ingredients"])
    if not ingredients:
        detail = "Could not read an ingredient list from this image. Try a clearer, closer photo."
        if ocr["warnings"]:
            detail = f"{detail} ({'; '.join(ocr['warnings'])})"
        raise HTTPException(status_code=422, detail=detail)

    # Prefer a user-supplied product name; otherwise use what OCR read from the label.
    resolved_name = product_name or (ocr["product_name"] or None)
    job_id = submit_analysis(ingredients, resolved_name, product_type)
    return JobCreated(
        job_id=job_id,
        status="queued",
        message="Image processed; analysis started.",
        ocr=OcrResult(
            product_name=resolved_name,
            ingredients_text=ocr["ingredients_text"],
            ingredients=ingredients,
            other_detected_text=ocr["other_detected_text"],
            ocr_confidence=ocr["ocr_confidence"],
            warnings=ocr["warnings"],
        ),
    )


@router.get("/jobs/{job_id}", response_model=JobStatus)
def job_status(job_id: str):
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found. Jobs are in-memory and may disappear after restart.")
    return JobStatus(
        job_id=job_id,
        status=job["status"],
        progress=job.get("progress", 0),
        message=job.get("message", ""),
        error=job.get("error"),
    )


@router.get("/jobs/{job_id}/report", response_model=AnalysisReport)
def job_report(job_id: str):
    job = get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    report = get_job_report(job_id)
    if job["status"] != "completed":
        return AnalysisReport(job_id=job_id, status=job["status"], report=None, error=job.get("error"))
    return AnalysisReport(job_id=job_id, status="completed", report=report)

from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from uuid import uuid4
from graph.product_graph import run_product_analysis

# In-memory job registry. No database; jobs/results are lost on server restart.
executor = ThreadPoolExecutor(max_workers=3, thread_name_prefix="ingredient-analysis")
jobs: dict[str, dict] = {}
jobs_lock = Lock()


def submit_analysis(ingredients: list[str], product_name: str | None = None, product_type: str | None = None) -> str:
    job_id = str(uuid4())
    with jobs_lock:
        jobs[job_id] = {
            "status": "queued",
            "progress": 0,
            "message": "Waiting for worker",
            "report": None,
            "error": None,
        }
    executor.submit(_run_job, job_id, ingredients, product_name, product_type)
    return job_id


def _run_job(job_id: str, ingredients: list[str], product_name: str | None, product_type: str | None):
    with jobs_lock:
        jobs[job_id].update(status="running", progress=10, message="Research and analysis started")
    try:
        result = run_product_analysis(ingredients, product_name, product_type)
        with jobs_lock:
            jobs[job_id].update(status="completed", progress=100, message="Report ready", report=result.get("report"))
    except Exception as exc:
        with jobs_lock:
            jobs[job_id].update(status="failed", progress=100, message="Analysis failed", error=str(exc))


def get_job(job_id: str) -> dict | None:
    with jobs_lock:
        job = jobs.get(job_id)
        return dict(job) if job else None


def get_job_report(job_id: str) -> dict | None:
    with jobs_lock:
        job = jobs.get(job_id)
        return job.get("report") if job else None

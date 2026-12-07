from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from api.routes import router
from core.config import settings

app = FastAPI(
    title="IngredientSight AI",
    description="Evidence-informed ingredient research and product analysis",
    version="1.0.0",
)

# CORS origins come from CORS_ORIGINS (comma-separated) or "*" for any origin.
# Wildcard origins cannot be combined with credentials, so credentials are only
# enabled when a concrete origin list is configured.
_origins = [origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()]
_allow_all = not _origins or _origins == ["*"]

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if _allow_all else _origins,
    allow_credentials=not _allow_all,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router, prefix="/api")


@app.get("/")
def health_check():
    return {"app": "IngredientSight AI", "status": "running"}

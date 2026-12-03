from pathlib import Path
import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse

from app.api.routes import router


ROOT_DIR = Path(__file__).resolve().parents[2]
FRONTEND_DIR = ROOT_DIR / "frontend"

app = FastAPI(
    title="Drivee AI",
    description="ИИ-помощник водителя такси",
    version="1.2.0"
)

origins = [
    value.strip()
    for value in os.getenv("DRIVEE_CORS_ORIGINS", "").split(",")
    if value.strip()
]

if origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization"]
    )

app.include_router(router, prefix="/api", tags=["Помощник"])


@app.get("/")
def home():
    index = FRONTEND_DIR / "index.html"
    if index.is_file():
        return FileResponse(index)
    return JSONResponse({
        "message": "Drivee AI API работает",
        "status": "success",
        "version": app.version
    })


@app.get("/health")
def health():
    from app.analytics import engine
    return {
        "status": "ok",
        "analytics_ready": not engine.stats.empty,
        "frontend_ready": FRONTEND_DIR.is_dir()
    }


if FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")

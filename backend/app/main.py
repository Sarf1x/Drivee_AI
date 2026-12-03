import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router


app = FastAPI(
    title="Drivee AI",
    description="ИИ-помощник водителя такси",
    version="1.1.0"
)

origins = [
    value.strip()
    for value in os.getenv("DRIVEE_CORS_ORIGINS", "*").split(",")
    if value.strip()
]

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
    return {
        "message": "Drivee AI API работает",
        "status": "success",
        "version": app.version
    }


@app.get("/health")
def health():
    return {
        "status": "ok",
        "analytics_ready": not __import__("app.analytics", fromlist=["engine"]).engine.stats.empty
    }

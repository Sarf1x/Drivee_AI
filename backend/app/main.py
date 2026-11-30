from fastapi import FastAPI
from app.api.routes import router

app = FastAPI(
    title="Drivee AI",
    description="ИИ-помощник водителя такси",
    version="1.0.0"
)

app.include_router(
    router,
    prefix="/api",
    tags=["Помощник"]
)


@app.get("/")
def home():
    return {
        "message": "Drivee AI API работает",
        "status": "success"
    }

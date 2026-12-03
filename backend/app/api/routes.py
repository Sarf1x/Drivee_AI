from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.ai_client import ask_ai
from app.analytics import engine


router = APIRouter()


class AssistantRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


class OrderScoreRequest(BaseModel):
    passenger_price: float
    trip_distance_m: float
    trip_duration_s: float
    pickup_m: float
    pickup_s: float


class ZoneRecommendationRequest(BaseModel):
    current_zone: int
    hour: int = Field(ge=0, le=23)
    top_n: int = Field(default=5, ge=1, le=20)


@router.post("/assistant/message")
def send_message(request: AssistantRequest):
    try:
        answer = ask_ai(request.message.strip())
        return {"answer": answer, "status": "success"}
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error))
    except Exception:
        raise HTTPException(status_code=502, detail="Не удалось получить ответ от ИИ-помощника")


@router.post("/assistant/score-order")
def score_order(request: OrderScoreRequest):
    try:
        result = engine.score_order(
            passenger_price=request.passenger_price,
            trip_distance_m=request.trip_distance_m,
            trip_duration_s=request.trip_duration_s,
            pickup_m=request.pickup_m,
            pickup_s=request.pickup_s
        )
        return {"status": "success", "result": result}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.post("/assistant/zone-recommendations")
def zone_recommendations(request: ZoneRecommendationRequest):
    try:
        result = engine.get_zone_recommendations(
            current_zone=request.current_zone,
            hour=request.hour,
            top_n=request.top_n
        )
        return {
            "status": "success",
            "recommendations": result.to_dict(orient="records"),
            "data_available": not engine.stats.empty
        }
    except (TypeError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error))

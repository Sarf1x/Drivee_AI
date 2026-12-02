
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from app.ai_client import ask_ai
from app.analytics import engine

router = APIRouter()


class AssistantRequest(BaseModel):
    message: str


class AssistantResponse(BaseModel):
    answer: str
    status: str


@router.post("/assistant/message", response_model=AssistantResponse)
def send_message(request: AssistantRequest):
    try:
        answer = ask_ai(request.message)

        return AssistantResponse(
            answer=answer,
            status="success"
        )

    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Не удалось получить ответ от ИИ-помощника"
        )


class OrderScoreRequest(BaseModel):
    passenger_price: float
    trip_distance_m: float
    trip_duration_s: float
    pickup_m: float
    pickup_s: float


class ZoneRecommendationRequest(BaseModel):
    current_zone: int
    hour: int
    top_n: int = 5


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
        return {
            "status": "success",
            "result": result
        }
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.post("/assistant/zone-recommendations")
def zone_recommendations(request: ZoneRecommendationRequest):
    try:
        if not 0 <= request.hour <= 23:
            raise ValueError("Час должен быть от 0 до 23")

        if not 1 <= request.top_n <= 20:
            raise ValueError("top_n должен быть от 1 до 20")

        result = engine.get_zone_recommendations(
            current_zone=request.current_zone,
            hour=request.hour,
            top_n=request.top_n
        )

        return {
            "status": "success",
            "recommendations": result.to_dict(orient="records")
        }
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

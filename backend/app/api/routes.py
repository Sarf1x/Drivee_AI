from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.ai_client import ask_ai
from app.analytics import engine
from app.dataset_loader import DatasetLoader
from app.simulator import ShiftSimulator

router = APIRouter()
simulator = ShiftSimulator()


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


class ShiftLoadRequest(BaseModel):
    shift_id: str = Field(min_length=1, max_length=100)
    start_ts: str | None = None


class AdvanceRequest(BaseModel):
    seconds: int = Field(ge=0, le=3600)


class CommandRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    real_ts: str | None = None


@router.get("/dataset/diagnostics")
def dataset_diagnostics():
    try:
        return {"status": "success", **DatasetLoader().diagnostics()}
    except (OSError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.get("/simulator/diagnostics")
def simulator_diagnostics():
    try:
        return {"status": "success", **simulator.diagnostics()}
    except (OSError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.get("/simulator/shifts")
def simulator_shifts():
    try:
        return {"status": "success", "shifts": simulator.available_shifts()}
    except (OSError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.post("/simulator/load")
def simulator_load(request: ShiftLoadRequest):
    try:
        return {"status": "success", "state": simulator.load_shift(request.shift_id, request.start_ts)}
    except (OSError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.get("/simulator/recommendations")
def simulator_recommendations():
    try:
        return {"status": "success", **simulator.recommendations(record_events=False)}
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error))


class DriverEventRequest(BaseModel):
    action: str = Field(pattern="^(accept|skip|bid)$")
    text: str = Field(min_length=1, max_length=500)
    order_id: str | None = None
    bid: float | None = Field(default=None, ge=0)
    real_ts: str | None = None


@router.post("/simulator/driver-event")
def simulator_driver_event(request: DriverEventRequest):
    try:
        simulator.record_driver_event(request.action, request.text, request.order_id, request.bid, request.real_ts)
        return {"status": "success"}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


class SimulatorEventRequest(BaseModel):
    action: str = Field(pattern="^(announce|recommend|info)$")
    text: str = Field(min_length=1, max_length=500)
    order_id: str | None = None
    bid: float | None = Field(default=None, ge=0)
    real_ts: str | None = None


@router.post("/simulator/event")
def simulator_event(request: SimulatorEventRequest):
    try:
        simulator.record_event(request.action, request.text, request.order_id, request.bid, request.real_ts)
        return {"status": "success"}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.get("/simulator/state")
def simulator_state():
    try:
        return {"status": "success", "state": simulator.state()}
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error))


@router.post("/simulator/advance")
def simulator_advance(request: AdvanceRequest):
    try:
        return {"status": "success", "state": simulator.advance(request.seconds)}
    except (RuntimeError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.post("/simulator/command")
def simulator_command(request: CommandRequest):
    try:
        return {"status": "success", **simulator.command(request.text, request.real_ts)}
    except (RuntimeError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.get("/simulator/logs")
def simulator_logs():
    return Response(
        content=simulator.export_logs(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": "attachment; filename=log.csv"}
    )


@router.post("/simulator/logs/save")
def simulator_save_logs():
    try:
        return {"status": "success", "path": simulator.save_logs()}
    except OSError as error:
        raise HTTPException(status_code=500, detail="Не удалось сохранить log.csv") from error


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

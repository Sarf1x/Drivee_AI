import asyncio
import hmac
import logging
import os
import shutil
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
from collections import defaultdict, deque

from fastapi import APIRouter, File, Header, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.ai_client import ai_status, ask_ai, interpret_driver_command
from app.analytics import engine, load_engine
from app.dataset_loader import DATASET_FILES, DatasetLoader
from app.csv_runtime import get_data_dir
from app.simulator import ShiftSimulator

router = APIRouter()
logger = logging.getLogger(__name__)
simulator = ShiftSimulator()

_AI_RATE_WINDOW = 60.0
try:
    _AI_RATE_LIMIT = max(1, min(30, int(os.getenv("DRIVEE_AI_RATE_LIMIT", "12"))))
except ValueError:
    _AI_RATE_LIMIT = 12
_AI_REQUESTS: dict[str, deque[float]] = defaultdict(deque)
_AI_REQUESTS_LOCK = threading.Lock()


def _consume_ai_rate_limit(client_host: str) -> None:
    now = time.monotonic()
    with _AI_REQUESTS_LOCK:
        bucket = _AI_REQUESTS[client_host]
        while bucket and now - bucket[0] >= _AI_RATE_WINDOW:
            bucket.popleft()
        if len(bucket) >= _AI_RATE_LIMIT:
            raise HTTPException(status_code=429, detail="Слишком много запросов к ИИ. Попробуйте позже.")
        bucket.append(now)
        stale_hosts = [
            host for host, requests in _AI_REQUESTS.items()
            if not requests or now - requests[-1] >= _AI_RATE_WINDOW
        ]
        for host in stale_hosts:
            _AI_REQUESTS.pop(host, None)


def _check_ai_rate_limit(request: Request) -> None:
    client_host = request.client.host if request.client else "unknown"
    _consume_ai_rate_limit(client_host)


def _build_driver_ai_input(message: str) -> str:
    context = ["Режим: Drivee AI, помощник водителя такси."]
    try:
        dataset = DatasetLoader().diagnostics()
        available = [
            f"{item['file']} ({item['size_bytes']} байт)"
            for item in dataset["files"] if item.get("exists")
        ]
        context.append("Подключённые CSV: " + (", ".join(available) or "не найдены") + ".")
        context.append(
            "Симуляция готова: "
            + ("да" if dataset.get("ready_for_simulator") else "нет")
            + "."
        )
    except (OSError, ValueError):
        context.append("Диагностику CSV получить не удалось.")

    if simulator.clock is None:
        context.append("Активная смена не загружена.")
    else:
        state = simulator.state()
        context.append(f"Смена: {state.get('shiftId') or 'неизвестна'}.")
        context.append(f"Время симуляции: {state.get('clock') or 'неизвестно'}.")
        context.append(f"Текущая зона водителя: {state.get('driverZone') or 'неизвестна'}.")
        orders = state.get("orders") or []
        context.append(f"Заказов в текущем снимке: {len(orders)}.")
        for order in orders[:20]:
            context.append(
                "Заказ: "
                f"id={str(order.get('id', ''))[:40]}, "
                f"цена={order.get('passengerPrice')}, "
                f"подача_м={order.get('pickupM')}, "
                f"расстояние_поездки_м={order.get('tripDistanceM')}, "
                f"время_поездки_с={order.get('tripDurationS')}, "
                f"маршрут={order.get('fromZone')}->{order.get('toZone')}."
            )
        notification = state.get("notification")
        if notification:
            context.append(
                "Активное смарт-уведомление: "
                f"id={notification.get('id')}, "
                f"цена={notification.get('passengerPrice')}, "
                f"подача_м={notification.get('pickupM')}."
            )
        context.append(f"Фильтры водителя: {state.get('preferences') or 'не заданы'}.")

        try:
            recommendations = simulator.recommendations(record_events=False)
            best = recommendations.get("best")
            if best:
                context.append(
                    "Лучший расчётный вариант: "
                    f"id={best.get('id')}, Drivee Score={best.get('score')}, "
                    f"категория={best.get('category')}."
                )
            context.append(f"Оценено заказов: {len(recommendations.get('orders') or [])}.")
            bid_reference = simulator._historical_bid_reference()
            if bid_reference:
                context.append(
                    "Историческая медиана прошлых ставок до начала выбранной смены: "
                    f"{bid_reference['median']} рублей по {bid_reference['count']} записям. "
                    "Это ориентир, а не прогноз результата."
                )
        except (RuntimeError, ValueError, TypeError):
            context.append("Рекомендации по текущим заказам недоступны.")

    if not engine.stats.empty and "zone" in engine.stats.columns:
        stats = engine.stats.copy()
        value_column = "score" if "score" in stats.columns else (
            "demand_per_driver" if "demand_per_driver" in stats.columns else "orders"
        )
        if value_column in stats.columns:
            stats[value_column] = pd.to_numeric(stats[value_column], errors="coerce")
            if "slot_start" in stats.columns:
                slots = pd.to_datetime(stats["slot_start"], errors="coerce")
                if simulator.clock is not None:
                    completed_slot = pd.Timestamp(simulator.clock).floor("15min") - pd.Timedelta(minutes=15)
                    eligible = stats[slots <= completed_slot]
                    if eligible.empty:
                        stats = eligible
                    else:
                        eligible_slots = pd.to_datetime(eligible["slot_start"], errors="coerce")
                        stats = eligible[eligible_slots == eligible_slots.max()]
                else:
                    latest_slot = slots.max()
                    stats = stats[slots == latest_slot] if pd.notna(latest_slot) else stats.iloc[0:0]
            elif "hour" in stats.columns:
                hour = simulator.clock.hour if simulator.clock else datetime.now().hour
                stats["hour"] = pd.to_numeric(stats["hour"], errors="coerce")
                hourly = stats[stats["hour"].isna() | (stats["hour"] == hour)]
                if not hourly.empty:
                    stats = hourly
            stats = stats.dropna(subset=[value_column]).sort_values(value_column, ascending=False)
            zones = [
                f"зона {row.get('zone')}: {row.get(value_column)}"
                for _, row in stats.drop_duplicates("zone").head(5).iterrows()
            ]
            if zones:
                context.append("Исторический спрос по зонам: " + "; ".join(zones) + ".")
    else:
        context.append("Историческая статистика зон недоступна.")

    context_text = "\n".join(context)[:12000]
    return (
        "Ты — помощник водителя Drivee AI. Отвечай кратко, естественно и по-русски. "
        "Сначала используй факты из контекста. Не выдумывай цены, расстояния, спрос, доход "
        "или состояние заказов. Если нужного поля нет, прямо скажи об этом. "
        "Не утверждай, что заказ принят, пропущен или ставка размещена: действия выполняет "
        "симулятор. Исторический спрос не называй онлайн-данными.\n\n"
        f"Контекст приложения:\n{context_text}\n\n"
        f"Сообщение водителя:\n{message.strip()}"
    )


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
    start_ts: str | None = Field(default=None, max_length=40)


class AdvanceRequest(BaseModel):
    seconds: int = Field(ge=0, le=3600)


class CommandRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    real_ts: str | None = Field(default=None, max_length=64)


@router.post("/dataset/upload")
async def upload_dataset(
    files: list[UploadFile] = File(...),
    x_upload_token: str | None = Header(default=None, alias="X-Upload-Token"),
):
    global simulator
    configured_token = os.getenv("DRIVEE_UPLOAD_TOKEN", "").strip()
    if not configured_token:
        raise HTTPException(status_code=503, detail="Загрузка CSV отключена: задайте DRIVEE_UPLOAD_TOKEN в backend/.env.")
    if not x_upload_token or not hmac.compare_digest(x_upload_token, configured_token):
        raise HTTPException(status_code=401, detail="Неверный токен загрузки.")

    allowed_names = set(DATASET_FILES)
    if not files:
        raise HTTPException(status_code=400, detail="Выберите хотя бы один CSV-файл.")
    names = [Path(item.filename or "").name for item in files]
    if any(name not in allowed_names for name in names):
        raise HTTPException(
            status_code=400,
            detail="Разрешены только известные файлы: " + ", ".join(sorted(allowed_names)),
        )
    if len(names) != len(set(names)):
        raise HTTPException(status_code=400, detail="В одной загрузке обнаружены файлы с повторяющимися именами.")

    data_dir = get_data_dir()
    data_dir.mkdir(parents=True, exist_ok=True)
    uploaded_names: list[str] = []
    # The organizer feed can exceed 3 GB. Keep staging on the data volume
    # and hard-link unchanged files to avoid copying multi-gigabyte CSVs.
    max_file_bytes = 8 * 1024 * 1024 * 1024
    max_total_bytes = 12 * 1024 * 1024 * 1024

    with tempfile.TemporaryDirectory(prefix=".drivee-upload-", dir=data_dir) as temporary:
        staging = Path(temporary) / "dataset"
        staging.mkdir()
        # Keep unchanged files available in staging via hard links, but never
        # hard-link a file that will be overwritten: opening that staged path
        # with "wb" would truncate the active file through the shared inode.
        upload_names = {Path(item.filename or "").name for item in files}
        for filename in allowed_names - upload_names:
            current = data_dir / filename
            if current.is_file():
                os.link(current, staging / filename)

        total_bytes = 0
        for upload in files:
            filename = Path(upload.filename or "").name
            destination = staging / filename
            size = 0
            try:
                with destination.open("wb") as target:
                    while chunk := await upload.read(1024 * 1024):
                        size += len(chunk)
                        total_bytes += len(chunk)
                        if size > max_file_bytes or total_bytes > max_total_bytes:
                            raise HTTPException(status_code=413, detail="Размер CSV превышает допустимый лимит загрузки.")
                        target.write(chunk)
            finally:
                await upload.close()
            if size == 0:
                raise HTTPException(status_code=400, detail=f"Файл {filename} пуст.")
            uploaded_names.append(filename)

        validation = ShiftSimulator(data_dir=staging).diagnostics()
        if not validation["ready"]:
            raise HTTPException(
                status_code=422,
                detail={
                    "message": "Набор CSV не прошёл проверку. Текущие данные не изменены.",
                    "errors": validation["errors"],
                    "warnings": validation["warnings"],
                    "checks": validation["checks"],
                },
            )

        # Parse every supplied CSV fully before touching the active dataset.
        for filename in uploaded_names:
            try:
                for _ in pd.read_csv(
                    staging / filename,
                    encoding=DatasetLoader(staging).inspect_file(filename).get("encoding") or "utf-8",
                    chunksize=100_000,
                    low_memory=False,
                ):
                    pass
            except Exception as error:
                raise HTTPException(
                    status_code=422,
                    detail=f"Файл {filename} повреждён или имеет неверный формат: {error}",
                ) from error

        backup = Path(temporary) / "backup"
        backup.mkdir()
        replaced: list[str] = []
        for filename in uploaded_names:
            active = data_dir / filename
            if active.exists():
                os.link(active, backup / filename)

        previous_simulator = simulator
        previous_stats = engine.stats
        previous_distances = engine.distances
        try:
            for filename in uploaded_names:
                active = data_dir / filename
                os.replace(staging / filename, active)
                replaced.append(filename)

            # Rebuild every runtime consumer before committing the new dataset.
            # If analytics or simulator initialization fails, restore the old files.
            candidate_simulator = ShiftSimulator(data_dir=data_dir)
            refreshed_engine = load_engine()
            simulator = candidate_simulator
            engine.stats = refreshed_engine.stats
            engine.distances = refreshed_engine.distances
        except Exception as error:
            simulator = previous_simulator
            engine.stats = previous_stats
            engine.distances = previous_distances
            for filename in reversed(replaced):
                active = data_dir / filename
                previous = backup / filename
                if previous.exists():
                    os.replace(previous, active)
                else:
                    active.unlink(missing_ok=True)
            raise HTTPException(
                status_code=422,
                detail=f"Новые CSV не удалось подключить к приложению; прежние данные восстановлены: {error}",
            ) from error

    cache_dir = Path(os.getenv("DRIVEE_CACHE_DIR", str(data_dir / ".drivee_cache"))).expanduser()
    if cache_dir.is_dir():
        shutil.rmtree(cache_dir, ignore_errors=True)

    return {
        "status": "success",
        "uploaded": uploaded_names,
        "data_dir": str(data_dir),
        "diagnostics": simulator.diagnostics(),
        "message": "CSV проверены и подключены. Кэш обновлён; выберите смену заново.",
    }


@router.get("/dataset/diagnostics")
def dataset_diagnostics():
    try:
        return {
            "status": "success",
            "upload_enabled": bool(os.getenv("DRIVEE_UPLOAD_TOKEN", "").strip()),
            **DatasetLoader().diagnostics(),
        }
    except (OSError, ValueError) as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.get("/simulator/diagnostics")
def simulator_diagnostics():
    try:
        return {
            "status": "success",
            "upload_enabled": bool(os.getenv("DRIVEE_UPLOAD_TOKEN", "").strip()),
            **simulator.diagnostics(),
        }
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


class TripCompleteRequest(BaseModel):
    order_id: str = Field(min_length=1, max_length=100)
    amount: float = Field(ge=0, le=1_000_000)
    real_ts: str | None = Field(default=None, max_length=64)


@router.post("/simulator/trip/complete")
def simulator_trip_complete(request: TripCompleteRequest):
    try:
        summary = simulator.record_trip_completion(
            request.order_id, request.amount, request.real_ts
        )
        return {"status": "success", "summary": summary}
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error))
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))


@router.get("/simulator/summary")
def simulator_summary():
    try:
        return {"status": "success", **simulator.shift_summary()}
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error))


class DriverEventRequest(BaseModel):
    action: str = Field(pattern="^(accept|skip|bid)$")
    text: str = Field(min_length=1, max_length=500)
    order_id: str | None = Field(default=None, max_length=100)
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



def _canonical_driver_command(parsed: dict | None) -> str | None:
    if not parsed:
        return None
    intent = parsed.get("intent")
    value = parsed.get("value")
    amount = format(float(value), "g") if value is not None else None
    if intent == "accept":
        return f"бери за {amount}" if amount else "бери"
    if intent == "skip":
        return "пропусти"
    if intent == "bid" and amount:
        return f"ставь {amount}"
    if intent == "min_price" and amount:
        return f"только от {amount} рублей"
    if intent == "max_pickup" and amount:
        unit = parsed.get("unit") or "km"
        return f"подача не более {amount} {'метров' if unit == 'm' else 'км'}"
    if intent == "exclude_region":
        return "в область не беру"
    if intent == "exclude_zone" and amount:
        return f"не в зону {amount}"
    if intent == "reset_filters":
        return "сбрось фильтры"
    return None


@router.post("/simulator/command")
def simulator_command(payload: CommandRequest, http_request: Request):
    try:
        result = simulator.command(payload.text, payload.real_ts)
        if result.pop("needs_ai", False):
            _check_ai_rate_limit(http_request)
            try:
                # Route conversational questions directly through the saved
                # Yandex AI Studio prompt, matching the successful notebook path.
                action_words = (
                    "прими", "принять", "бери", "возьми", "согласен",
                    "пропусти", "пропустить", "отклон", "не брать",
                    "ставк", "поставь", "минимальн", "не дешевле",
                    "подач", "расстояни", "исключи", "не ездить",
                    "сбрось фильтр", "убери фильтр", "в область"
                )
                looks_like_action = any(
                    word in payload.text.casefold() for word in action_words
                )
                if looks_like_action:
                    parsed = interpret_driver_command(payload.text)
                    canonical = _canonical_driver_command(parsed)
                    if canonical:
                        action = simulator.command(canonical, payload.real_ts, record_event=False)
                        if action.get("intent") != "info":
                            result.update(action)
                            result.pop("needs_ai", None)
                            result["aiPowered"] = True
                        else:
                            result["text"] = ask_ai(_build_driver_ai_input(payload.text))
                            result["aiPowered"] = True
                    else:
                        result["text"] = ask_ai(_build_driver_ai_input(payload.text))
                        result["aiPowered"] = True
                else:
                    result["text"] = ask_ai(_build_driver_ai_input(payload.text))
                    result["aiPowered"] = True
            except RuntimeError as error:
                logger.exception("Yandex AI is not configured or rejected the request")
                raise HTTPException(
                    status_code=503,
                    detail={
                        "message": "Yandex AI обязателен, но сейчас не настроен или недоступен.",
                        "error_type": type(error).__name__,
                    },
                ) from error
            except Exception as error:
                logger.exception("Yandex AI request failed while processing simulator command")
                provider_status = getattr(error, "status_code", None)
                result["text"] = (
                    "Не удалось получить ответ от обязательного ИИ-помощника Yandex AI. "
                    "Проверьте подключение, права сервисного аккаунта и настройки модели. "
                    "Подробности записаны в журнал сервера."
                )
                result["aiPowered"] = False
                raise HTTPException(
                    status_code=502,
                    detail={
                        "message": result["text"],
                        "provider_status": provider_status,
                        "error_type": type(error).__name__,
                    },
                ) from error
        # The browser UI expects a plain string, never a model/SDK object.
        if not isinstance(result.get("text"), str):
            result["text"] = _speechkit_text(result.get("text")) or json.dumps(
                result.get("text"), ensure_ascii=False, default=str
            )
        simulator.log_assistant("info", result.get("text", ""), result.get("orderId"), result.get("bid"))
        return {"status": "success", **result}
    except RuntimeError as error:
        raise HTTPException(status_code=409, detail=str(error))
    except ValueError as error:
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


@router.get("/assistant/status")
def assistant_status():
    return {"status": "success", **ai_status()}


class SpeechRecognitionRequest(BaseModel):
    audio: str = Field(min_length=1, max_length=12 * 1024 * 1024)


def _speechkit_client():
    api_key = os.getenv("YANDEX_API_KEY", "").strip()
    folder_id = os.getenv("YANDEX_FOLDER_ID", "").strip()
    if not api_key or not folder_id:
        raise HTTPException(status_code=503, detail="Для SpeechKit задайте YANDEX_API_KEY и YANDEX_FOLDER_ID в backend/.env.")
    try:
        from yandex_ai_studio_sdk import AIStudio
    except ImportError as error:
        raise HTTPException(status_code=503, detail="Не установлен yandex-ai-studio-sdk. Переустановите backend requirements.") from error
    return AIStudio(auth=api_key, folder_id=folder_id)


def _speechkit_text(result) -> str:
    """Extract final transcript from SpeechKit SDK v3 result containers."""
    def read(value):
        if value is None:
            return ""
        if isinstance(value, str):
            return value.strip()
        if isinstance(value, dict):
            direct = value.get("text") or value.get("transcript")
            if isinstance(direct, str) and direct.strip():
                return direct.strip()
            return " ".join(filter(None, (read(item) for item in value.values())))
        if isinstance(value, (list, tuple)):
            return " ".join(filter(None, (read(item) for item in value)))
        direct = getattr(value, "text", None)
        if isinstance(direct, str) and direct.strip():
            return direct.strip()
        utterances = getattr(value, "utterances", None)
        if utterances:
            return " ".join(filter(None, (read(item) for item in utterances)))
        channels = getattr(value, "channels", None)
        if channels:
            return read(list(channels.values()) if isinstance(channels, dict) else channels)
        alternatives = getattr(value, "alternatives", None)
        if alternatives:
            return read(alternatives)
        chunks = getattr(value, "chunks", None)
        if chunks:
            return read(chunks)
        # SpeechKit API v3 returns an iterable of channels; each channel
        # contains utterances with the recognized phrase in .text.
        if not isinstance(value, (str, bytes, dict)):
            try:
                items = list(iter(value))
            except (TypeError, RuntimeError):
                items = []
            if items:
                return " ".join(filter(None, (read(item) for item in items)))
        return ""
    return read(result)


@router.post("/speech/recognize")
async def speech_recognize(request: Request):
    content_type = request.headers.get("content-type", "")
    if not content_type.startswith("audio/wav"):
        raise HTTPException(status_code=415, detail="Ожидается аудио в формате WAV.")
    audio = await request.body()
    if len(audio) < 1000:
        raise HTTPException(status_code=400, detail="Запись слишком короткая. Скажите команду ещё раз.")
    if len(audio) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Запись слишком длинная.")
    sdk = _speechkit_client()
    try:
        stt = sdk.speechkit.speech_to_text(
            audio_format="wav",
            model="general",
            language_codes="ru-RU",
        )
        operation = await asyncio.to_thread(stt.run_deferred, audio, timeout=60)
        result = await asyncio.to_thread(operation.wait)
        text = _speechkit_text(result)
    except HTTPException:
        raise
    except Exception as error:
        logger.exception("Yandex SpeechKit recognition failed")
        raise HTTPException(status_code=502, detail="SpeechKit не смог распознать запись. Проверьте доступ к SpeechKit STT и повторите попытку.") from error
    if not text:
        raise HTTPException(status_code=422, detail="Не удалось разобрать речь. Попробуйте сказать команду ещё раз.")
    return {"status": "success", "text": text}


class SpeechSynthesisRequest(BaseModel):
    text: str = Field(min_length=1, max_length=1500)


@router.post("/speech/synthesize")
async def speech_synthesize(payload: SpeechSynthesisRequest):
    sdk = _speechkit_client()
    try:
        voice = os.getenv("YANDEX_TTS_VOICE", "ermil").strip().lower()
        role = os.getenv("YANDEX_TTS_ROLE", "neutral").strip().lower()
        # The installed AI Studio SDK text_to_speech helper targets the general
        # model. LiveTTS-only voices (including vasily) are not compatible with it.
        # Fall back to a supported Russian general voice instead of returning 502.
        livetts_voices = {"vasily", "sergey", "denis", "irina", "sofia", "vera"}
        if voice in livetts_voices:
            logger.warning("Configured LiveTTS voice %s is incompatible with SDK general TTS; using er mil", voice)
            voice, role = "ermil", "neutral"
        tts = sdk.speechkit.text_to_speech(
            voice=voice,
            role=role,
            audio_format=sdk.speechkit.AudioFormat.MP3,
            loudness_normalization="LUFS",
        )
        result = await asyncio.to_thread(tts.run, payload.text, timeout=45)
        if not getattr(result, "data", None):
            raise RuntimeError("SpeechKit вернул пустой аудиофайл")
    except HTTPException:
        raise
    except Exception as error:
        logger.exception("Yandex SpeechKit synthesis failed")
        raise HTTPException(status_code=502, detail=f"SpeechKit TTS: {type(error).__name__}. Подробности есть в журнале backend.") from error
    return Response(content=result.data, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


@router.post("/assistant/message")
def send_message(payload: AssistantRequest, http_request: Request):
    message = payload.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Сообщение не должно быть пустым")
    _check_ai_rate_limit(http_request)
    try:
        answer = ask_ai(message)
        return {"answer": answer, "status": "success"}
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error))
    except Exception as error:
        raise HTTPException(status_code=502, detail="Не удалось получить ответ от ИИ-помощника") from error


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

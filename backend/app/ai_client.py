import json
import logging
import os
import re
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI


logger = logging.getLogger(__name__)

BACKEND_DIR = Path(__file__).resolve().parents[1]
ROOT_DIR = BACKEND_DIR.parent
# Local development: backend/.env. Root .env is also accepted as a convenience.
load_dotenv(dotenv_path=BACKEND_DIR / ".env", override=False)
load_dotenv(dotenv_path=ROOT_DIR / ".env", override=False)


def ai_status() -> dict[str, Any]:
    api_key = os.getenv("YANDEX_API_KEY", "").strip()
    folder_id = os.getenv("YANDEX_FOLDER_ID", "").strip()
    prompt_id = os.getenv("YANDEX_PROMPT_ID", "").strip()
    model_uri = os.getenv("YANDEX_MODEL_URI", "").strip()
    configured = bool(api_key and folder_id)
    return {
        "configured": configured,
        "mode": "prompt" if prompt_id else "model",
        "model_configured": bool(model_uri or folder_id),
        "missing": [
            name for name, value in (
                ("YANDEX_API_KEY", api_key),
                ("YANDEX_FOLDER_ID", folder_id),
            ) if not value
        ],
    }



def interpret_driver_command(message: str) -> dict[str, Any] | None:
    """Map a free-form driver utterance to a small, validated action vocabulary."""
    api_key = os.getenv("YANDEX_API_KEY", "").strip()
    folder_id = os.getenv("YANDEX_FOLDER_ID", "").strip()
    model_uri = os.getenv("YANDEX_MODEL_URI", "").strip()
    if not api_key or not folder_id:
        raise RuntimeError("Не настроены YANDEX_API_KEY и YANDEX_FOLDER_ID в backend/.env.")

    client = OpenAI(
        api_key=api_key,
        base_url="https://ai.api.cloud.yandex.net/v1",
        project=folder_id,
        timeout=15.0,
        max_retries=0,
    )
    instructions = (
        "Ты классификатор коротких голосовых команд водителя такси. "
        "Определи только явно выраженное намерение. Не выполняй расчёты и не придумывай значения. "
        "Верни только один JSON-объект без Markdown с полями intent, value, unit. "
        "Допустимые intent: accept, skip, bid, min_price, max_pickup, exclude_region, "
        "exclude_zone, reset_filters, question, unknown. "
        "value — число или null. unit — km, m или null. "
        "accept означает принять лучший подходящий заказ; skip — пропустить; "
        "bid — предложить названную сумму; min_price — минимальная цена заказа; "
        "max_pickup — максимальное расстояние подачи; exclude_region — не ездить за город; "
        "exclude_zone — исключить указанную зону; reset_filters — снять все фильтры. "
        "Вопросы и просьбы объяснить ситуацию классифицируй как question. "
        "Если намерение неясно или сумма/расстояние отсутствует, используй unknown."
    )
    response = client.responses.create(
        model=model_uri or f"gpt://{folder_id}/yandexgpt-5.1",
        input=f"{instructions}\n\nФраза водителя: {str(message).strip()}",
        temperature=0.0,
        max_output_tokens=120,
    )
    raw = getattr(response, "output_text", None) or ""
    if not raw:
        parts = []
        for item in getattr(response, "output", []) or []:
            for block in getattr(item, "content", []) or []:
                value = getattr(block, "text", None)
                if value:
                    parts.append(value)
        raw = "\n".join(parts)
    match = re.search(r"\{.*\}", str(raw), flags=re.DOTALL)
    if not match:
        return None
    try:
        parsed = json.loads(match.group(0))
    except (TypeError, ValueError):
        return None
    if not isinstance(parsed, dict):
        return None
    allowed = {
        "accept", "skip", "bid", "min_price", "max_pickup",
        "exclude_region", "exclude_zone", "reset_filters", "question", "unknown"
    }
    intent = str(parsed.get("intent", "unknown")).strip().lower()
    if intent not in allowed:
        return None
    value = parsed.get("value")
    if value is not None:
        try:
            value = float(value)
        except (TypeError, ValueError):
            return None
        if not (value > 0):
            return None
    unit = str(parsed.get("unit") or "").strip().lower()
    if unit not in {"km", "m"}:
        unit = None
    if intent in {"bid", "min_price", "max_pickup", "exclude_zone"} and value is None:
        return None
    return {"intent": intent, "value": value, "unit": unit}

def _extract_response_text(value) -> str:
    """Extract plain assistant text from OpenAI-compatible Yandex response objects."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, (int, float, bool)):
        return str(value)
    if isinstance(value, dict):
        for key in ("output_text", "text", "answer", "message", "content"):
            if key in value:
                extracted = _extract_response_text(value[key])
                if extracted:
                    return extracted
        for key in ("output", "choices", "content", "parts"):
            if key in value:
                extracted = _extract_response_text(value[key])
                if extracted:
                    return extracted
        return ""
    if isinstance(value, (list, tuple)):
        return "\\n".join(filter(None, (_extract_response_text(item) for item in value)))
    for key in ("output_text", "text", "answer", "message", "content", "output", "choices"):
        nested = getattr(value, key, None)
        if nested is not None and nested is not value:
            extracted = _extract_response_text(nested)
            if extracted:
                return extracted
    dump = getattr(value, "model_dump", None)
    if callable(dump):
        try:
            return _extract_response_text(dump())
        except Exception:
            pass
    return ""


def ask_ai(message: str) -> str:
    api_key = os.getenv("YANDEX_API_KEY", "").strip()
    folder_id = os.getenv("YANDEX_FOLDER_ID", "").strip()
    prompt_id = os.getenv("YANDEX_PROMPT_ID", "").strip()
    model_uri = os.getenv("YANDEX_MODEL_URI", "").strip()

    if not api_key or not folder_id:
        raise RuntimeError(
            "Не настроены YANDEX_API_KEY и YANDEX_FOLDER_ID. "
            "Создайте backend/.env на основе backend/.env.example."
        )

    client = OpenAI(
        api_key=api_key,
        base_url="https://ai.api.cloud.yandex.net/v1",
        project=folder_id,
        timeout=20.0,
        max_retries=0,
    )
    model = model_uri or f"gpt://{folder_id}/yandexgpt-5.1"
    user_input = str(message).strip()
    if prompt_id:
        # Match the exact request shape that was verified in Drivee_AI_Backend_Test.ipynb.
        # In particular, do not override Prompt settings with temperature or token limits.
        response = client.responses.create(
            prompt={"id": prompt_id},
            input=user_input,
        )
    else:
        response = client.responses.create(
            model=model,
            input=user_input,
            temperature=0.3,
            max_output_tokens=900,
        )

    # As in the verified notebook, consume response.output_text rather than
    # passing the full SDK Response object to the frontend.
    answer = _extract_response_text(getattr(response, "output_text", None))
    if not answer:
        answer = _extract_response_text(response)

    if not answer:
        raise RuntimeError("Yandex AI вернул ответ без текстового содержимого (output_text пуст)")
    return answer

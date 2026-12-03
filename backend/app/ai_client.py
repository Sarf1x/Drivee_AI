import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from openai import OpenAI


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
    request: dict[str, Any] = {
        "input": str(message).strip(),
        "temperature": 0.3,
        "max_output_tokens": 900,
    }
    if prompt_id:
        request["prompt"] = {"id": prompt_id}
    else:
        request["model"] = model_uri or f"gpt://{folder_id}/yandexgpt-5.1"

    response = client.responses.create(**request)
    answer = getattr(response, "output_text", None)

    if not answer:
        parts = []
        for item in getattr(response, "output", []) or []:
            for block in getattr(item, "content", []) or []:
                value = getattr(block, "text", None)
                if value:
                    parts.append(value)
        answer = "\n".join(parts)

    if not answer or not str(answer).strip():
        raise RuntimeError("Yandex AI вернул пустой ответ")
    return str(answer).strip()

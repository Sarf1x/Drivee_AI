import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI


ENV_FILE = Path(__file__).resolve().parents[1] / ".env"
load_dotenv(dotenv_path=ENV_FILE, override=False)


def ask_ai(message: str) -> str:
    api_key = os.getenv("YANDEX_API_KEY", "").strip()
    folder_id = os.getenv("YANDEX_FOLDER_ID", "").strip()
    prompt_id = os.getenv("YANDEX_PROMPT_ID", "").strip()

    if not all((api_key, folder_id, prompt_id)):
        raise RuntimeError(
            "Не настроены YANDEX_API_KEY, YANDEX_FOLDER_ID и YANDEX_PROMPT_ID. "
            "Проверьте файл backend/.env."
        )

    client = OpenAI(
        api_key=api_key,
        base_url="https://ai.api.cloud.yandex.net/v1",
        project=folder_id,
        timeout=30.0,
        max_retries=1
    )
    response = client.responses.create(
        prompt={"id": prompt_id},
        input=str(message).strip()
    )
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

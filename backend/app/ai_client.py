import os

from dotenv import load_dotenv
from openai import OpenAI


load_dotenv()


def ask_ai(message: str) -> str:
    api_key = os.getenv("YANDEX_API_KEY")
    folder_id = os.getenv("YANDEX_FOLDER_ID")
    prompt_id = os.getenv("YANDEX_PROMPT_ID")

    if not all((api_key, folder_id, prompt_id)):
        raise RuntimeError("Не настроены переменные YANDEX_API_KEY, YANDEX_FOLDER_ID и YANDEX_PROMPT_ID")

    client = OpenAI(
        api_key=api_key,
        base_url="https://ai.api.cloud.yandex.net/v1",
        project=folder_id,
        timeout=20.0,
        max_retries=1
    )
    response = client.responses.create(
        prompt={"id": prompt_id},
        input=message
    )
    answer = getattr(response, "output_text", None)
    if not answer:
        raise RuntimeError("Yandex AI вернул пустой ответ")
    return answer.strip()

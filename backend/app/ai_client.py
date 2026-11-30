import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

YANDEX_API_KEY = os.getenv("YANDEX_API_KEY")
YANDEX_FOLDER_ID = os.getenv("YANDEX_FOLDER_ID")
YANDEX_PROMPT_ID = os.getenv("YANDEX_PROMPT_ID")

if not all([YANDEX_API_KEY, YANDEX_FOLDER_ID, YANDEX_PROMPT_ID]):
    raise ValueError("Не заданы настройки Yandex AI")

client = OpenAI(
    api_key=YANDEX_API_KEY,
    base_url="https://ai.api.cloud.yandex.net/v1",
    project=YANDEX_FOLDER_ID,
)


def ask_ai(message: str) -> str:
    response = client.responses.create(
        prompt={
            "id": YANDEX_PROMPT_ID,
        },
        input=message,
    )

    return response.output_text

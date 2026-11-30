import os
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()

YANDEX_API_KEY = os.getenv("YANDEX_API_KEY")
YANDEX_FOLDER_ID = os.getenv("YANDEX_FOLDER_ID")

if not YANDEX_API_KEY or not YANDEX_FOLDER_ID:
    raise ValueError("Не заданы настройки Yandex AI")

client = OpenAI(
    api_key=YANDEX_API_KEY,
    base_url="https://ai.api.cloud.yandex.net/v1",
    project=YANDEX_FOLDER_ID,
)

MODEL_URI = f"gpt://{YANDEX_FOLDER_ID}/aliceai-llm/latest"

def ask_ai(message: str) -> str:
    response = client.responses.create(
        model=MODEL_URI,
        input=message,
        temperature=0.3,
        max_output_tokens=1000,
    )
    return response.output_text

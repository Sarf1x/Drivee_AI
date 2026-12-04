from types import SimpleNamespace

import pytest

from app import ai_client


class FakeResponses:
    def __init__(self):
        self.kwargs = None

    def create(self, **kwargs):
        self.kwargs = kwargs
        return SimpleNamespace(output_text="Ответ YandexGPT")


class FakeClient:
    last_instance = None

    def __init__(self, **kwargs):
        self.options = kwargs
        self.responses = FakeResponses()
        FakeClient.last_instance = self


def test_ask_ai_uses_model_uri_without_prompt_id(monkeypatch):
    monkeypatch.setattr(ai_client, "OpenAI", FakeClient)
    monkeypatch.setenv("YANDEX_API_KEY", "test-key")
    monkeypatch.setenv("YANDEX_FOLDER_ID", "folder-test")
    monkeypatch.delenv("YANDEX_PROMPT_ID", raising=False)
    monkeypatch.delenv("YANDEX_MODEL_URI", raising=False)

    assert ai_client.ask_ai("Привет") == "Ответ YandexGPT"
    kwargs = FakeClient.last_instance.responses.kwargs
    assert kwargs["input"] == "Привет"
    assert kwargs["model"] == "gpt://folder-test/yandexgpt-5.1"
    assert kwargs["temperature"] == 0.3
    assert kwargs["max_output_tokens"] == 900
    assert FakeClient.last_instance.options["project"] == "folder-test"


def test_ask_ai_prefers_configured_prompt(monkeypatch):
    monkeypatch.setattr(ai_client, "OpenAI", FakeClient)
    monkeypatch.setenv("YANDEX_API_KEY", "test-key")
    monkeypatch.setenv("YANDEX_FOLDER_ID", "folder-test")
    monkeypatch.setenv("YANDEX_PROMPT_ID", "prompt-test")

    assert ai_client.ask_ai("Тест") == "Ответ YandexGPT"
    kwargs = FakeClient.last_instance.responses.kwargs
    assert kwargs["input"] == "Тест"
    assert kwargs["prompt"] == {"id": "prompt-test"}
    assert set(kwargs) == {"input", "prompt"}


def test_ask_ai_requires_api_key_and_folder(monkeypatch):
    monkeypatch.delenv("YANDEX_API_KEY", raising=False)
    monkeypatch.delenv("YANDEX_FOLDER_ID", raising=False)

    with pytest.raises(RuntimeError, match="YANDEX_API_KEY"):
        ai_client.ask_ai("Тест")


class FakeCommandResponses:
    def __init__(self, output):
        self.output = output
        self.kwargs = None

    def create(self, **kwargs):
        self.kwargs = kwargs
        return SimpleNamespace(output_text=self.output)


class FakeCommandClient:
    last_instance = None
    output = ""

    def __init__(self, **kwargs):
        self.options = kwargs
        self.responses = FakeCommandResponses(self.output)
        FakeCommandClient.last_instance = self


def test_interpret_driver_command_returns_validated_filter(monkeypatch):
    FakeCommandClient.output = '{"intent":"min_price","value":350,"unit":null}'
    monkeypatch.setattr(ai_client, "OpenAI", FakeCommandClient)
    monkeypatch.setenv("YANDEX_API_KEY", "test-key")
    monkeypatch.setenv("YANDEX_FOLDER_ID", "folder-test")
    monkeypatch.delenv("YANDEX_MODEL_URI", raising=False)

    parsed = ai_client.interpret_driver_command("Не предлагай заказы дешевле 350 рублей")

    assert parsed == {"intent": "min_price", "value": 350.0, "unit": None}
    assert FakeCommandClient.last_instance.responses.kwargs["model"] == "gpt://folder-test/yandexgpt-5.1"


def test_interpret_driver_command_rejects_invalid_json(monkeypatch):
    FakeCommandClient.output = "Не могу определить команду."
    monkeypatch.setattr(ai_client, "OpenAI", FakeCommandClient)
    monkeypatch.setenv("YANDEX_API_KEY", "test-key")
    monkeypatch.setenv("YANDEX_FOLDER_ID", "folder-test")

    assert ai_client.interpret_driver_command("Сделай что-нибудь") is None



def test_extract_response_text_from_nested_sdk_object():
    result = SimpleNamespace(
        output=[
            SimpleNamespace(
                content=[SimpleNamespace(type="output_text", text="Текст от YandexGPT")]
            )
        ]
    )

    assert ai_client._extract_response_text(result) == "Текст от YandexGPT"


def test_extract_response_text_from_structured_output_text():
    result = {"output_text": {"text": "Ответ в объекте"}}

    assert ai_client._extract_response_text(result) == "Ответ в объекте"

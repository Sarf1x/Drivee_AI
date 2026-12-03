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
    assert FakeClient.last_instance.responses.kwargs == {
        "input": "Привет",
        "model": "gpt://folder-test/yandexgpt/latest",
    }
    assert FakeClient.last_instance.options["project"] == "folder-test"


def test_ask_ai_prefers_configured_prompt(monkeypatch):
    monkeypatch.setattr(ai_client, "OpenAI", FakeClient)
    monkeypatch.setenv("YANDEX_API_KEY", "test-key")
    monkeypatch.setenv("YANDEX_FOLDER_ID", "folder-test")
    monkeypatch.setenv("YANDEX_PROMPT_ID", "prompt-test")

    assert ai_client.ask_ai("Тест") == "Ответ YandexGPT"
    assert FakeClient.last_instance.responses.kwargs == {
        "input": "Тест",
        "prompt": {"id": "prompt-test"},
    }


def test_ask_ai_requires_api_key_and_folder(monkeypatch):
    monkeypatch.delenv("YANDEX_API_KEY", raising=False)
    monkeypatch.delenv("YANDEX_FOLDER_ID", raising=False)

    with pytest.raises(RuntimeError, match="YANDEX_API_KEY"):
        ai_client.ask_ai("Тест")

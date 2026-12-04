from types import SimpleNamespace

from app.api.routes import _speechkit_text


def test_speechkit_text_reads_api_v3_channel_utterances():
    result = [
        SimpleNamespace(
            tag="0",
            utterances=[
                SimpleNamespace(text="Где больше заказов?"),
                SimpleNamespace(text="Посоветуй зону."),
            ],
        )
    ]

    assert _speechkit_text(result) == "Где больше заказов? Посоветуй зону."


def test_speechkit_text_reads_direct_result_text():
    result = SimpleNamespace(text="Привет, Drivee!")

    assert _speechkit_text(result) == "Привет, Drivee!"


def test_speechkit_text_reads_dict_result():
    result = {"chunks": [{"alternatives": [{"text": "Прими заказ"}]}]}

    assert _speechkit_text(result) == "Прими заказ"

import json

import pytest
import requests

from meetingnotes.engines import GeminiEngine, NvidiaEngine
from meetingnotes.errors import ApiError, MissingKeyError, OfflineError, RateLimitError


class Resp:
    def __init__(self, status=200, payload=None, text=""):
        self.status_code, self._payload, self.text = status, payload or {}, text or json.dumps(payload or {})

    def json(self):
        return self._payload


def gemini_ok(text):
    return Resp(200, {"candidates": [{"content": {"parts": [{"text": text}]}}]})


def engine(settings, responses, sleeps=None):
    seq = list(responses)

    def post(url, headers=None, json=None, timeout=None):
        item = seq.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    return GeminiEngine(settings, post=post, sleep=(sleeps.append if sleeps is not None else lambda s: None))


def test_success(settings):
    assert engine(settings, [gemini_ok('{"a":1}')]).generate_json("p") == '{"a":1}'


def test_missing_key_never_calls_the_service(settings):
    settings.gemini_api_key = ""
    with pytest.raises(MissingKeyError):
        engine(settings, []).generate_json("p")


@pytest.mark.parametrize("status", [401, 403])
def test_bad_key_is_a_key_error(settings, status):
    with pytest.raises(MissingKeyError):
        engine(settings, [Resp(status)]).generate_json("p")


def test_invalid_key_400_is_a_key_error(settings):
    with pytest.raises(MissingKeyError):
        engine(settings, [Resp(400, text="API key not valid")]).generate_json("p")


def test_rate_limit_waits_then_succeeds(settings):
    waits = []
    out = engine(settings, [Resp(429), gemini_ok("ok")], waits).generate_json("p")
    assert out == "ok" and waits == [4]


def test_rate_limit_keeps_failing(settings):
    with pytest.raises(RateLimitError):
        engine(settings, [Resp(429)] * 3).generate_json("p")


def test_server_error_is_an_api_error(settings):
    with pytest.raises(ApiError):
        engine(settings, [Resp(500)] * 3).generate_json("p")


def test_offline_is_reported(settings):
    with pytest.raises(OfflineError):
        engine(settings, [requests.exceptions.ConnectionError("down")]).generate_json("p")


def test_empty_answer_is_an_api_error(settings):
    with pytest.raises(ApiError):
        engine(settings, [Resp(200, {"candidates": []})]).generate_json("p")


def test_silence_word_gives_empty_transcript(settings, tmp_path):
    audio = tmp_path / "a.mp3"
    audio.write_bytes(b"abc")
    assert engine(settings, [gemini_ok("SILENCE")]).transcribe(audio) == ""


def test_key_is_sent_in_a_header_not_the_url(settings):
    seen = {}

    def post(url, headers=None, json=None, timeout=None):
        seen.update(url=url, headers=headers)
        return gemini_ok("x")

    GeminiEngine(settings, post=post).generate_json("p")
    assert "test-key" not in seen["url"] and seen["headers"]["x-goog-api-key"] == "test-key"


def test_nvidia_without_key_is_unavailable(settings):
    assert NvidiaEngine(settings).available is False
    with pytest.raises(MissingKeyError):
        NvidiaEngine(settings).generate_json("p")


def test_nvidia_reads_chat_answer(settings):
    settings.nvidia_api_key = "nv-key"
    post = lambda url, headers=None, json=None, timeout=None: Resp(200, {"choices": [{"message": {"content": " hi "}}]})
    assert NvidiaEngine(settings, post=post).generate_json("p") == "hi"

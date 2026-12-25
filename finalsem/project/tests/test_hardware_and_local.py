import json

import pytest
import requests

from meetingnotes.errors import ApiError, OfflineError
from meetingnotes.hardware import Machine, choose_models, detect_machine
from meetingnotes.local_engines import FasterWhisperEngine, LocalModelError, OllamaEngine


# ---- choosing model sizes ----

def test_six_gb_card_with_16_gb_ram_gets_small_speech_and_8b_notes():
    c = choose_models(Machine(16, "NVIDIA GeForce RTX 3050 6GB Laptop GPU", 6.0))
    assert (c.whisper_model, c.whisper_device, c.ollama_model) == ("small", "cuda", "llama3.1:8b")
    assert "RTX 3050" in c.note


def test_big_card_gets_medium_speech():
    assert choose_models(Machine(32, "RTX 4090", 24.0)).whisper_model == "medium"


def test_small_card_gets_the_3b_notes_model():
    c = choose_models(Machine(16, "GTX 1650", 4.0))
    assert c.ollama_model == "llama3.2:3b" and c.whisper_device == "cuda"


def test_no_card_uses_the_processor_and_says_so():
    c = choose_models(Machine(16, None, 0.0))
    assert c.whisper_device == "cpu" and "processor" in c.note


def test_very_little_memory_gets_the_smallest_models():
    c = choose_models(Machine(6, None, 0.0))
    assert (c.whisper_model, c.ollama_model) == ("tiny", "llama3.2:1b")


def test_force_cpu_ignores_the_card():
    assert choose_models(Machine(16, "RTX 3050", 6.0), force_cpu=True).whisper_device == "cpu"


def test_detect_machine_returns_sane_numbers():
    m = detect_machine()
    assert m.ram_gb > 1 and m.vram_gb >= 0


# ---- Ollama ----

class Resp:
    def __init__(self, status=200, payload=None, text=""):
        self.status_code, self._p, self.text = status, payload or {}, text or json.dumps(payload or {})

    def json(self):
        return self._p


CHOICE = choose_models(Machine(16, "RTX 3050", 6.0))


def ollama(settings, post=None, get=None):
    return OllamaEngine(settings, CHOICE, post=post or (lambda *a, **k: Resp()), get=get or (lambda *a, **k: Resp()))


def test_answer_is_read_from_the_chat_reply(settings):
    post = lambda url, json=None, timeout=None: Resp(200, {"message": {"content": ' {"a": 1} '}})
    assert ollama(settings, post=post).generate_json("p") == '{"a": 1}'


def test_request_asks_for_json_and_uses_the_chosen_model(settings):
    seen = {}

    def post(url, json=None, timeout=None):
        seen.update(url=url, body=json)
        return Resp(200, {"message": {"content": "{}"}})

    ollama(settings, post=post).generate_json("p")
    assert seen["url"].endswith("/api/chat") and seen["body"]["format"] == "json" and seen["body"]["model"] == "llama3.1:8b"


def test_ollama_not_running_is_a_plain_message(settings):
    def post(*a, **k):
        raise requests.exceptions.ConnectionError("refused")

    with pytest.raises(OfflineError) as e:
        ollama(settings, post=post).generate_json("p")
    assert "Start Ollama" in e.value.user_message


def test_missing_model_says_to_run_setup(settings):
    with pytest.raises(LocalModelError) as e:
        ollama(settings, post=lambda *a, **k: Resp(404)).generate_json("p")
    assert "setup.bat" in e.value.user_message


def test_timeout_and_empty_answer_are_api_errors(settings):
    def slow(*a, **k):
        raise requests.exceptions.Timeout("slow")

    with pytest.raises(ApiError):
        ollama(settings, post=slow).generate_json("p")
    with pytest.raises(ApiError):
        ollama(settings, post=lambda *a, **k: Resp(200, {})).generate_json("p")


def test_health_reports_running_and_model(settings):
    tags = Resp(200, {"models": [{"name": "llama3.1:8b"}]})
    assert ollama(settings, get=lambda *a, **k: tags).health() == {"running": True, "model_ready": True, "model": "llama3.1:8b"}
    other = Resp(200, {"models": [{"name": "llama3.2:3b"}]})
    assert ollama(settings, get=lambda *a, **k: other).health()["model_ready"] is False


def test_health_when_ollama_is_off(settings):
    def get(*a, **k):
        raise requests.exceptions.ConnectionError("refused")

    assert ollama(settings, get=get).health()["running"] is False


# ---- faster-whisper ----

class Seg:
    def __init__(self, text):
        self.text = text


class FakeModel:
    def transcribe(self, path, **kw):
        return [Seg(" Hello team. "), Seg("Priya will send it.")], None


def test_transcript_joins_the_segments(settings, tmp_path):
    eng = FasterWhisperEngine(settings, CHOICE, model_factory=lambda size, device, compute_type: FakeModel())
    assert eng.transcribe(tmp_path / "a.mp3") == "Hello team. Priya will send it."
    assert eng.device_used == "cuda"


def test_falls_back_to_the_processor_when_the_card_fails(settings, tmp_path):
    calls = []

    def factory(size, device, compute_type):
        calls.append(device)
        if device == "cuda":
            raise RuntimeError("cublas64_12.dll not found")
        return FakeModel()

    eng = FasterWhisperEngine(settings, CHOICE, model_factory=factory)
    eng.transcribe(tmp_path / "a.mp3")
    assert calls == ["cuda", "cpu"] and eng.device_used == "cpu"


def test_model_that_cannot_load_gives_a_plain_message(settings, tmp_path):
    def factory(size, device, compute_type):
        raise RuntimeError("no network")

    eng = FasterWhisperEngine(settings, CHOICE, model_factory=factory)
    with pytest.raises(LocalModelError):
        eng.transcribe(tmp_path / "a.mp3")


def test_model_loads_once(settings, tmp_path):
    n = []
    eng = FasterWhisperEngine(settings, CHOICE, model_factory=lambda size, device, compute_type: n.append(1) or FakeModel())
    eng.transcribe(tmp_path / "a.mp3")
    eng.transcribe(tmp_path / "b.mp3")
    assert len(n) == 1

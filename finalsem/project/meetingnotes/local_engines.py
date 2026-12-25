"""Engines that run on this computer: faster-whisper for speech, Ollama for the notes."""
from __future__ import annotations

import logging
import os
import site
from pathlib import Path

import requests

from .config import Settings
from .errors import ApiError, AppError, OfflineError
from .hardware import ModelChoice

log = logging.getLogger("meetingnotes.local")


def _add_cuda_dll_paths() -> None:
    """Let Windows find the CUDA libraries that setup.bat installed with pip (nvidia-cublas, nvidia-cudnn)."""
    if not hasattr(os, "add_dll_directory"):
        return
    for base in site.getsitepackages():
        for sub in ("cublas", "cudnn"):
            bin_dir = Path(base) / "nvidia" / sub / "bin"
            if bin_dir.is_dir():
                os.add_dll_directory(str(bin_dir))
                os.environ["PATH"] = str(bin_dir) + os.pathsep + os.environ.get("PATH", "")


class LocalModelError(AppError):
    user_message = "The local AI model is not ready. Start Ollama, run setup.bat again, then press Retry."


class FasterWhisperEngine:
    """Speech to text with faster-whisper. The model loads on first use and stays in memory."""

    name = "faster-whisper"

    def __init__(self, settings: Settings, choice: ModelChoice, model_factory=None):
        self.settings = settings
        self.choice = choice
        self._factory = model_factory
        self._model = None
        self.device_used: str | None = None

    def _load(self):
        if self._model is not None:
            return self._model
        factory = self._factory
        if factory is None:
            _add_cuda_dll_paths()
            try:
                from faster_whisper import WhisperModel as factory  # imported late: it is a heavy import
            except ImportError as exc:
                raise LocalModelError("The speech package is not installed. Run setup.bat again.", detail=str(exc)) from exc
        size = self.settings.whisper_model or self.choice.whisper_model
        attempts = [(self.choice.whisper_device, self.choice.whisper_compute)]
        if self.choice.whisper_device != "cpu":
            attempts.append(("cpu", "int8"))  # the card could not be used: fall back to the processor
        last: Exception | None = None
        for device, compute in attempts:
            try:
                self._model = factory(size, device=device, compute_type=compute)
                self.device_used = device
                log.info("speech model %s loaded on %s (%s)", size, device, compute)
                return self._model
            except Exception as exc:  # download problems, missing CUDA libraries, out of memory
                last = exc
                log.warning("could not load %s on %s: %s", size, device, exc)
        raise LocalModelError("The speech model could not be loaded. Run setup.bat again, then press Retry.", detail=str(last))

    def transcribe(self, audio_path: Path) -> str:
        model = self._load()
        try:
            segments, _info = model.transcribe(str(audio_path), language="en", vad_filter=True, beam_size=1)
            return " ".join(s.text.strip() for s in segments).strip()
        except Exception as exc:
            raise ApiError("The speech model failed on this audio. Press Retry.", detail=str(exc)) from exc


class OllamaEngine:
    """Writes the notes with a model served by Ollama on this computer."""

    name = "ollama"

    def __init__(self, settings: Settings, choice: ModelChoice, post=requests.post, get=requests.get):
        self.settings = settings
        self.choice = choice
        self._post, self._get = post, get

    @property
    def model(self) -> str:
        return self.settings.ollama_model or self.choice.ollama_model

    def health(self) -> dict:
        """Is Ollama running, and is the chosen model downloaded? Never raises."""
        try:
            resp = self._get(f"{self.settings.ollama_url}/api/tags", timeout=5)
            names = [m.get("name", "") for m in resp.json().get("models", [])]
        except Exception:
            return {"running": False, "model_ready": False, "model": self.model}
        ready = any(n == self.model or n.split(":")[0] == self.model for n in names)
        return {"running": True, "model_ready": ready, "model": self.model}

    def generate_json(self, prompt: str) -> str:
        payload = {"model": self.model, "stream": False, "format": "json",
                   "messages": [{"role": "user", "content": prompt}],
                   "options": {"temperature": 0.1, "num_ctx": 8192}}
        try:
            resp = self._post(f"{self.settings.ollama_url}/api/chat", json=payload, timeout=self.settings.request_timeout)
        except requests.exceptions.ConnectionError as exc:
            raise OfflineError("Ollama is not running. Start Ollama from the Start menu, then press Retry.", detail=str(exc)) from exc
        except requests.exceptions.Timeout as exc:
            raise ApiError("The local model took too long. Try a smaller model in the .env file, then press Retry.", detail=str(exc)) from exc
        if resp.status_code == 404:
            raise LocalModelError(f"The model {self.model} is not downloaded. Run setup.bat again, then press Retry.", detail=resp.text[:200])
        if resp.status_code >= 400:
            raise ApiError(detail=f"HTTP {resp.status_code}: {resp.text[:200]}")
        try:
            return resp.json()["message"]["content"].strip()
        except (KeyError, TypeError, ValueError) as exc:
            raise ApiError("The local model returned an empty answer. Press Retry.", detail=resp.text[:300]) from exc

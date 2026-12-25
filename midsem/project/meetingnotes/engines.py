"""Model engines for the two AI steps: speech to text, and writing the notes.

Each engine has one small method, so the rest of the app does not care which
model sits behind it. The cloud engines call Gemini (both steps) and NVIDIA NIM
(notes only, as a fallback). Keys are sent in headers and never logged.
"""
from __future__ import annotations

import base64
import logging
import time
from pathlib import Path

import requests

from .config import Settings
from .errors import ApiError, MissingKeyError, OfflineError, RateLimitError

log = logging.getLogger("meetingnotes.engines")

GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
NVIDIA_URL = "https://integrate.api.nvidia.com/v1/chat/completions"

TRANSCRIBE_PROMPT = (
    "Transcribe this meeting audio exactly as spoken, in English. "
    "Write plain text only, one paragraph per speaker turn. Do not add a summary, "
    "timestamps or speaker names. If there is no speech, answer with the single word SILENCE."
)


def _classify_http(status: int, body: str) -> Exception | None:
    """Map an HTTP status to one of our plain-English errors (None when the call worked)."""
    if status < 400:
        return None
    if status in (401, 403) or (status == 400 and "API key" in body):
        return MissingKeyError(detail=f"HTTP {status}")
    if status == 429:
        return RateLimitError(detail=f"HTTP {status}")
    return ApiError(detail=f"HTTP {status}: {body[:200]}")


def _post_with_retry(post, url: str, headers: dict, payload: dict, timeout: int, sleep=time.sleep, tries: int = 3) -> dict:
    """POST with a short back-off on rate limits and server errors. Raises our errors."""
    last: Exception | None = None
    for attempt in range(tries):
        try:
            resp = post(url, headers=headers, json=payload, timeout=timeout)
        except requests.exceptions.ConnectionError as exc:
            raise OfflineError(detail=str(exc)) from exc
        except requests.exceptions.Timeout as exc:
            raise ApiError("The AI service took too long to answer. Press Retry.", detail=str(exc)) from exc
        err = _classify_http(resp.status_code, resp.text)
        if err is None:
            return resp.json()
        last = err
        if isinstance(err, (RateLimitError, ApiError)) and attempt < tries - 1:
            wait = 4 * (attempt + 1)
            log.warning("service returned %s, waiting %ss (attempt %d)", resp.status_code, wait, attempt + 1)
            sleep(wait)
            continue
        raise err
    raise last  # pragma: no cover


class GeminiEngine:
    """Speech to text and notes generation through the Gemini API."""

    name = "gemini"

    def __init__(self, settings: Settings, post=requests.post, sleep=time.sleep):
        self.settings = settings
        self._post = post
        self._sleep = sleep

    def _call(self, parts: list[dict], json_mode: bool) -> str:
        if not self.settings.gemini_api_key:
            raise MissingKeyError(detail="GEMINI_API_KEY is empty")
        payload: dict = {"contents": [{"parts": parts}], "generationConfig": {"temperature": 0.1}}
        if json_mode:
            payload["generationConfig"]["responseMimeType"] = "application/json"
        url = GEMINI_URL.format(model=self.settings.gemini_model)
        headers = {"x-goog-api-key": self.settings.gemini_api_key, "Content-Type": "application/json"}
        data = _post_with_retry(self._post, url, headers, payload, self.settings.request_timeout, self._sleep)
        try:
            return "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"]).strip()
        except (KeyError, IndexError, TypeError) as exc:
            raise ApiError("The AI service returned an empty answer. Press Retry.", detail=str(data)[:300]) from exc

    def transcribe(self, audio_path: Path) -> str:
        audio = base64.b64encode(Path(audio_path).read_bytes()).decode("ascii")
        text = self._call([{"text": TRANSCRIBE_PROMPT}, {"inline_data": {"mime_type": "audio/mp3", "data": audio}}], False)
        return "" if text.strip().upper() == "SILENCE" else text

    def generate_json(self, prompt: str) -> str:
        return self._call([{"text": prompt}], True)


class NvidiaEngine:
    """Notes generation through NVIDIA NIM (OpenAI-compatible endpoint), used as a fallback."""

    name = "nvidia"

    def __init__(self, settings: Settings, post=requests.post, sleep=time.sleep):
        self.settings = settings
        self._post = post
        self._sleep = sleep

    @property
    def available(self) -> bool:
        return bool(self.settings.nvidia_api_key)

    def generate_json(self, prompt: str) -> str:
        if not self.available:
            raise MissingKeyError(detail="NVIDIA_API_KEY is empty")
        payload = {
            "model": self.settings.nvidia_model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.1,
            "max_tokens": 3000,
        }
        headers = {"Authorization": f"Bearer {self.settings.nvidia_api_key}", "Content-Type": "application/json"}
        data = _post_with_retry(self._post, NVIDIA_URL, headers, payload, self.settings.request_timeout, self._sleep)
        try:
            return data["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, TypeError) as exc:
            raise ApiError("The fallback service returned an empty answer. Press Retry.", detail=str(data)[:300]) from exc

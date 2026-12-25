"""Settings read from the environment (and a .env file next to the app).

Nothing here needs a key or the internet: the models run on this computer.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

ALLOWED_MEDIA = {"mp4", "mkv", "webm", "mov", "mp3", "wav", "m4a", "ogg", "flac"}
ALLOWED_TRANSCRIPT = {"vtt", "srt", "txt"}


@dataclass
class Settings:
    """All tunable values in one place. Built fresh so tests can override them."""

    data_dir: Path = field(default_factory=lambda: Path(os.getenv("DATA_DIR", BASE_DIR / "data")))
    # Model names. Empty means "choose from this laptop's memory and graphics card" (see hardware.py).
    whisper_model: str = field(default_factory=lambda: os.getenv("WHISPER_MODEL", "").strip())
    ollama_model: str = field(default_factory=lambda: os.getenv("OLLAMA_MODEL", "").strip())
    ollama_url: str = field(default_factory=lambda: os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/"))
    force_cpu: bool = field(default_factory=lambda: os.getenv("FORCE_CPU", "0") == "1")
    max_upload_mb: int = field(default_factory=lambda: int(os.getenv("MAX_UPLOAD_MB", "500")))
    chunk_seconds: int = field(default_factory=lambda: int(os.getenv("CHUNK_SECONDS", "600")))
    # Long meetings: a transcript longer than this many words is summarized in parts and merged.
    long_threshold_words: int = field(default_factory=lambda: int(os.getenv("LONG_THRESHOLD_WORDS", "3000")))
    part_words: int = field(default_factory=lambda: int(os.getenv("PART_WORDS", "2500")))
    notes_retries: int = 4
    request_timeout: int = 1800  # a local model on a laptop can be slow

    @property
    def recordings_dir(self) -> Path:
        return self.data_dir / "recordings"

    @property
    def exports_dir(self) -> Path:
        return self.data_dir / "exports"

    @property
    def work_dir(self) -> Path:
        return self.data_dir / "work"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "meetings.db"

    def ensure_dirs(self) -> None:
        for d in (self.recordings_dir, self.exports_dir, self.work_dir):
            d.mkdir(parents=True, exist_ok=True)

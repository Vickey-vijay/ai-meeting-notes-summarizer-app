"""Settings read from the environment (and a .env file next to the app)."""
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
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", "").strip())
    gemini_model: str = field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite"))
    nvidia_api_key: str = field(default_factory=lambda: os.getenv("NVIDIA_API_KEY", "").strip())
    nvidia_model: str = field(default_factory=lambda: os.getenv("NVIDIA_MODEL", "meta/llama-3.3-70b-instruct"))
    max_upload_mb: int = field(default_factory=lambda: int(os.getenv("MAX_UPLOAD_MB", "500")))
    chunk_seconds: int = field(default_factory=lambda: int(os.getenv("CHUNK_SECONDS", "600")))
    notes_retries: int = 3
    request_timeout: int = 300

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

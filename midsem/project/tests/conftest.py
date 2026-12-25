"""Shared test helpers: fake engines and a temporary data folder."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from meetingnotes.config import Settings  # noqa: E402
from meetingnotes.errors import RateLimitError  # noqa: E402

GOOD_NOTES = {
    "title": "Launch planning",
    "summary": "The team agreed the launch date and split the work.",
    "key_points": ["Launch is on 12 December", "Budget is approved"],
    "decisions": ["Launch on 12 December"],
    "action_items": [
        {"task": "Send the invite", "owner": "Priya", "deadline": "Friday"},
        {"task": "Book the venue", "owner": "Ravi", "deadline": "Not mentioned"},
        {"task": "Prepare slides", "owner": "Not mentioned", "deadline": "Not mentioned"},
    ],
}


class FakeSpeech:
    def __init__(self, text="Priya will send the invite by Friday. Ravi will book the venue."):
        self.text, self.calls = text, 0

    def transcribe(self, path):
        self.calls += 1
        return self.text


class FakeNotesEngine:
    """Returns the queued answers one by one (strings or exceptions)."""

    def __init__(self, answers):
        self.answers, self.calls, self.prompts = list(answers), 0, []
        self.name = "fake"

    def generate_json(self, prompt):
        self.calls += 1
        self.prompts.append(prompt)
        item = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(item, Exception):
            raise item
        return item if isinstance(item, str) else json.dumps(item)


@pytest.fixture
def settings(tmp_path):
    s = Settings(data_dir=tmp_path / "data", gemini_api_key="test-key", nvidia_api_key="", max_upload_mb=5, chunk_seconds=10)
    s.ensure_dirs()
    return s


def make_tone(path: Path, seconds: int = 25, volume: float = 0.5, silent: bool = False) -> Path:
    """Create a test audio file with ffmpeg (a tone, or silence)."""
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg not installed")
    src = "anullsrc=r=16000:cl=mono" if silent else f"sine=frequency=440:sample_rate=16000"
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", src, "-t", str(seconds)]
    if not silent:
        cmd += ["-af", f"volume={volume}"]
    subprocess.run(cmd + [str(path)], check=True)
    return path

"""Audio preparation with ffmpeg: extract, convert to 16 kHz mono, split into chunks."""
from __future__ import annotations

import logging
import re
import shutil
import subprocess
from pathlib import Path

from .errors import BadFileError, SilentAudioError

log = logging.getLogger("meetingnotes.media")

FFMPEG_MISSING = "ffmpeg is not installed or not on PATH. Install ffmpeg, then press Retry."


def _ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise BadFileError(FFMPEG_MISSING, detail="ffmpeg not found")
    return exe


def _run(cmd: list[str], timeout: int = 3600) -> subprocess.CompletedProcess:
    log.debug("running: %s", " ".join(cmd))
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, encoding="utf-8", errors="replace")
    except subprocess.TimeoutExpired as exc:
        raise BadFileError("Preparing the audio took too long. Try a shorter file.", detail=str(exc)) from exc


def check_has_sound(src: Path) -> None:
    """Raise SilentAudioError when the file has no audio or only silence."""
    proc = _run([_ffmpeg(), "-hide_banner", "-i", str(src), "-vn", "-af", "volumedetect", "-f", "null", "-"])
    out = proc.stderr
    if proc.returncode != 0 or "Audio:" not in out:
        raise BadFileError("This file has no audio track that could be read.", detail=out[-500:])
    match = re.search(r"max_volume:\s*(-?[\d.]+|-inf) dB", out)
    if not match or match.group(1) == "-inf" or float(match.group(1)) < -60.0:
        raise SilentAudioError(detail=out[-300:])


def prepare_audio(src: Path, work_dir: Path, chunk_seconds: int = 600, reuse: bool = False) -> list[Path]:
    """Return 16 kHz mono mp3 chunks of at most ``chunk_seconds`` each, in order.

    With ``reuse`` the chunks of an earlier, finished split are returned as they are, so Retry does not cut the audio again.
    """
    src = Path(src)
    ready = Path(work_dir) / ".ready"
    if reuse and ready.exists():
        return sorted(Path(work_dir).glob("part_*.mp3"))
    if not src.exists() or src.stat().st_size == 0:
        raise BadFileError("The file is empty or missing.", detail=str(src))
    check_has_sound(src)
    work_dir = Path(work_dir)
    if work_dir.exists():
        shutil.rmtree(work_dir)
    work_dir.mkdir(parents=True)
    pattern = str(work_dir / "part_%03d.mp3")
    cmd = [
        _ffmpeg(), "-hide_banner", "-y", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000",
        "-c:a", "libmp3lame", "-b:a", "48k", "-f", "segment", "-segment_time", str(chunk_seconds),
        "-reset_timestamps", "1", pattern,
    ]
    proc = _run(cmd)
    chunks = sorted(work_dir.glob("part_*.mp3"))
    if proc.returncode != 0 or not chunks:
        raise BadFileError(detail=proc.stderr[-500:])
    ready.write_text("ok")
    log.info("prepared %d chunk(s) from %s", len(chunks), src.name)
    return chunks

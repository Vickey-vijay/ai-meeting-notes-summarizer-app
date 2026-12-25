"""Read vtt, srt and txt transcript files into plain text."""
from __future__ import annotations

import re
from pathlib import Path

from .errors import BadFileError, EmptyInputError

_TIME = re.compile(r"\d{1,2}:\d{2}(:\d{2})?[.,]\d{3}\s*-->\s*\d{1,2}:\d{2}(:\d{2})?[.,]\d{3}")
_TAGS = re.compile(r"<[^>]+>")


def parse_transcript_text(raw: str, extension: str) -> str:
    """Strip timing lines, cue numbers and markup so only the spoken text is left."""
    ext = extension.lower().lstrip(".")
    if ext == "txt":
        text = raw.replace("\r\n", "\n")
    else:
        lines = []
        for line in raw.replace("\r\n", "\n").split("\n"):
            s = line.strip()
            if not s or s.upper().startswith(("WEBVTT", "NOTE", "STYLE", "REGION")):
                continue
            if s.isdigit() or _TIME.search(s):
                continue
            lines.append(_TAGS.sub("", s))
        text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        raise EmptyInputError()
    return text


def read_transcript_file(path: Path) -> str:
    """Load a transcript file from disk. UTF-8 first, then a lenient fallback."""
    try:
        data = Path(path).read_bytes()
    except OSError as exc:
        raise BadFileError(detail=str(exc)) from exc
    try:
        raw = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        raw = data.decode("cp1252", errors="replace")
    return parse_transcript_text(raw, Path(path).suffix)

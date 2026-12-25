"""The processing steps for one meeting, run in the background."""
from __future__ import annotations

import logging
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .config import ALLOWED_TRANSCRIPT, Settings
from .db import Database
from .errors import AppError, EmptyInputError
from .media import prepare_audio
from .transcripts import read_transcript_file

log = logging.getLogger("meetingnotes.pipeline")


class Pipeline:
    """Runs Transcribe then Notes for a meeting and keeps the status up to date.

    A failed step keeps everything finished before it, so Retry never repeats
    work that already succeeded (for example the transcript).
    """

    def __init__(self, settings: Settings, db: Database, speech, notes_writer):
        self.settings = settings
        self.db = db
        self.speech = speech
        self.notes_writer = notes_writer
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="pipeline")

    def start(self, meeting_id: int):
        """Queue the meeting. Returns a Future (tests wait on it)."""
        return self._pool.submit(self.run, meeting_id)

    def run(self, meeting_id: int) -> None:
        meeting = self.db.get(meeting_id)
        if meeting is None:
            return
        self.db.update(meeting_id, error=None)
        try:
            transcript = meeting.get("transcript") or ""
            if not transcript.strip():
                transcript = self._get_transcript(meeting)
                self.db.update(meeting_id, transcript=transcript)
            if not transcript.strip():
                raise EmptyInputError()
            self.db.update(meeting_id, status="summarizing")
            notes = self.notes_writer.write(transcript)
            self.db.update(meeting_id, title=notes["title"], notes_json=_dumps(notes), status="done")
            log.info("meeting %s done", meeting_id)
        except AppError as exc:
            log.error("meeting %s failed: %s (%s)", meeting_id, type(exc).__name__, exc.detail or exc)
            self.db.update(meeting_id, status="failed", error=exc.user_message)
        except Exception:  # last resort: never leave a meeting stuck
            log.exception("meeting %s crashed", meeting_id)
            self.db.update(meeting_id, status="failed", error="Something went wrong while processing. Press Retry.")

    def _get_transcript(self, meeting: dict) -> str:
        path = Path(meeting["file_path"]) if meeting.get("file_path") else None
        if meeting["source"] == "upload_transcript":
            return read_transcript_file(path)
        self.db.update(meeting["id"], status="transcribing")
        work = self.settings.work_dir / str(meeting["id"])
        chunks = prepare_audio(path, work, self.settings.chunk_seconds, reuse=True)
        texts = []
        for chunk in chunks:
            saved = chunk.with_suffix(".txt")  # the text of each part is kept, so Retry resumes at the part that failed
            if saved.exists():
                texts.append(saved.read_text(encoding="utf-8"))
                continue
            text = self.speech.transcribe(chunk).strip()
            saved.write_text(text, encoding="utf-8")
            texts.append(text)
        shutil.rmtree(work, ignore_errors=True)
        return "\n\n".join(t for t in texts if t)


def _dumps(notes: dict) -> str:
    import json

    return json.dumps(notes, ensure_ascii=False)


def source_for_extension(ext: str) -> str:
    return "upload_transcript" if ext.lower().lstrip(".") in ALLOWED_TRANSCRIPT else "upload_media"

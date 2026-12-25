"""One real end-to-end run with the live Gemini API. Not part of the automated tests.

Usage:  python scripts/e2e_real.py <audio-or-transcript file> [--expect-actions 3]
Prints timings per step and the notes, and appends a line to data/e2e_runs.jsonl for the results chapter.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from meetingnotes.config import Settings  # noqa: E402
from meetingnotes.db import Database  # noqa: E402
from meetingnotes.engines import GeminiEngine, NvidiaEngine  # noqa: E402
from meetingnotes.media import prepare_audio  # noqa: E402
from meetingnotes.pipeline import Pipeline, source_for_extension  # noqa: E402
from meetingnotes.summarizer import NotesWriter  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--expect-actions", type=int, default=None)
    ap.add_argument("--max-attempts", type=int, default=1, help="number of tries; each extra try is a Retry")
    args = ap.parse_args()
    src = Path(args.file).resolve()

    settings = Settings(data_dir=Path(__file__).resolve().parent.parent / "data" / "e2e")
    settings.ensure_dirs()
    gem = GeminiEngine(settings)
    timings: dict[str, float] = {}

    class TimedSpeech:
        def transcribe(self, path):
            t = time.perf_counter()
            out = gem.transcribe(path)
            timings["transcribe_s"] = timings.get("transcribe_s", 0) + time.perf_counter() - t
            return out

    class TimedNotes(NotesWriter):
        def write(self, transcript):
            t = time.perf_counter()
            out = super().write(transcript)
            timings["notes_s"] = time.perf_counter() - t
            return out

    db = Database(settings.db_path)
    pipe = Pipeline(settings, db, TimedSpeech(), TimedNotes(gem, NvidiaEngine(settings)))
    mid = db.create(src.stem, source_for_extension(src.suffix), str(src))
    start = time.perf_counter()
    attempts = 1
    pipe.run(mid)
    m = db.get(mid)
    while m["status"] == "failed" and attempts < args.max_attempts:  # the same as pressing Retry on the screen
        print(f"attempt {attempts} failed: {m['error']} Retrying in 20 s...")
        time.sleep(20)
        attempts += 1
        pipe.run(mid)
        m = db.get(mid)
    timings["total_s"] = time.perf_counter() - start

    print("status:", m["status"], "| error:", m["error"], "| attempts:", attempts)
    print("timings:", {k: round(v, 1) for k, v in timings.items()})
    if m["transcript"]:
        print("transcript:", m["transcript"][:600].replace("\n", " "))
    if m["notes"]:
        print(json.dumps(m["notes"], indent=2, ensure_ascii=False))
    row = {"file": src.name, "status": m["status"], "model": settings.gemini_model,
           "timings": {k: round(v, 1) for k, v in timings.items()},
           "attempts": attempts, "actions": len(m["notes"]["action_items"]) if m["notes"] else None, "when": time.strftime("%Y-%m-%d %H:%M")}
    with open(settings.data_dir.parent / "e2e_runs.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")
    if args.expect_actions is not None and (not m["notes"] or len(m["notes"]["action_items"]) != args.expect_actions):
        print(f"EXPECTED {args.expect_actions} action items")
        return 1
    return 0 if m["status"] == "done" else 1


if __name__ == "__main__":
    raise SystemExit(main())

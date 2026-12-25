"""One real end-to-end run with the models on this laptop. Not part of the automated tests.

Usage:  python scripts/e2e_local.py <audio-or-transcript file> [--expect-actions N] [--expected-json file]
Prints which models and device were used, timings per step, and the notes. Appends a line to data/e2e_runs.jsonl.
With --expected-json (a list of {"owner": ..., "keyword": ...}) it also reports how many expected action items were found.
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
from meetingnotes.hardware import choose_models, detect_machine  # noqa: E402
from meetingnotes.local_engines import FasterWhisperEngine, OllamaEngine  # noqa: E402
from meetingnotes.pipeline import Pipeline, source_for_extension  # noqa: E402
from meetingnotes.summarizer import NotesWriter  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("file")
    ap.add_argument("--expect-actions", type=int, default=None)
    ap.add_argument("--expected-json", default=None)
    ap.add_argument("--tag", default="")
    args = ap.parse_args()
    src = Path(args.file).resolve()

    base = Path(__file__).resolve().parent.parent / "data"
    settings = Settings(data_dir=base / "e2e")
    settings.ensure_dirs()
    machine = detect_machine()
    choice = choose_models(machine, settings.force_cpu)
    whisper = FasterWhisperEngine(settings, choice)
    ollama = OllamaEngine(settings, choice)
    print("machine:", machine, "| chosen:", choice)
    print("ollama:", ollama.health())
    timings: dict[str, float] = {}

    class TimedSpeech:
        def transcribe(self, path):
            t = time.perf_counter()
            out = whisper.transcribe(path)
            timings["transcribe_s"] = timings.get("transcribe_s", 0) + time.perf_counter() - t
            return out

    class TimedNotes(NotesWriter):
        def write(self, transcript):
            t = time.perf_counter()
            out = super().write(transcript)
            timings["notes_s"] = time.perf_counter() - t
            return out

    db = Database(settings.db_path)
    writer = TimedNotes(ollama, retries=settings.notes_retries, long_threshold_words=settings.long_threshold_words, part_words=settings.part_words)
    pipe = Pipeline(settings, db, TimedSpeech(), writer)
    mid = db.create(src.stem, source_for_extension(src.suffix), str(src))
    start = time.perf_counter()
    pipe.run(mid)
    timings["total_s"] = time.perf_counter() - start
    m = db.get(mid)

    print("status:", m["status"], "| error:", m["error"])
    print("device used for speech:", whisper.device_used)
    print("timings:", {k: round(v, 1) for k, v in timings.items()})
    words = len((m["transcript"] or "").split())
    print("transcript words:", words)
    found = None
    if m["notes"]:
        acts = m["notes"]["action_items"]
        print("action items:", len(acts))
        for a in acts[:40]:
            print("  -", a["task"], "|", a["owner"], "|", a["deadline"])
        if args.expected_json:
            expected = json.loads(Path(args.expected_json).read_text(encoding="utf8"))
            blob = [(a["task"] + " " + a["owner"]).lower() for a in acts]
            found = sum(1 for e in expected if any(e["keyword"].lower() in b and e["owner"].lower() in b for b in blob))
            print(f"expected action items found: {found} of {len(expected)}")
    row = {"file": src.name, "tag": args.tag, "status": m["status"], "speech": {"model": whisper.settings.whisper_model or choice.whisper_model, "device": whisper.device_used},
           "notes_model": ollama.model, "timings": {k: round(v, 1) for k, v in timings.items()}, "transcript_words": words,
           "actions": len(m["notes"]["action_items"]) if m["notes"] else None, "expected_found": found, "when": time.strftime("%Y-%m-%d %H:%M")}
    with open(base / "e2e_runs.jsonl", "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row) + "\n")
    if args.expect_actions is not None and (not m["notes"] or len(m["notes"]["action_items"]) != args.expect_actions):
        print(f"EXPECTED {args.expect_actions} action items")
        return 1
    return 0 if m["status"] == "done" else 1


if __name__ == "__main__":
    raise SystemExit(main())

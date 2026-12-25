"""Scores the action items of the latest run in data/e2e against a list of known ones.

Usage: python scripts/score_actions.py data/long_meeting_expected.json
A known item counts as found when a returned task contains the last word of its topic (first five letters).
The owner counts as exact when the names are equal, and as close when their spelling is at least 60 percent alike.
"""
from __future__ import annotations

import difflib
import json
import sqlite3
import sys
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "data" / "e2e" / "meetings.db"


def main() -> int:
    expected = json.loads(Path(sys.argv[1]).read_text(encoding="utf8"))
    db = sqlite3.connect(DB)
    db.row_factory = sqlite3.Row
    m = [r for r in db.execute("select * from meetings order by id")][-1]
    if not m["notes_json"]:
        print("no notes saved:", m["error"])
        return 1
    actions = json.loads(m["notes_json"])["action_items"]
    found = exact = close = 0
    for e in expected:
        stem = e["keyword"].split()[-1][:5].lower()
        hit = next((a for a in actions if stem in a["task"].lower()), None)
        if hit is None:
            continue
        found += 1
        exact += e["owner"].lower() == hit["owner"].lower()
        close += difflib.SequenceMatcher(None, e["owner"].lower(), hit["owner"].lower()).ratio() >= 0.6
    print(json.dumps({"expected": len(expected), "returned": len(actions), "topic_found": found, "owner_exact": exact, "owner_close": close,
                      "transcript_words": len((m["transcript"] or "").split())}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

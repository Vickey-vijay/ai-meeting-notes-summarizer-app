"""Turn a transcript into validated notes: prompt, parse, check, retry, and long-meeting parts."""
from __future__ import annotations

import difflib
import json
import logging
import re

from .errors import EmptyInputError, NotesInvalidError
from .schema import NOT_MENTIONED, NOTES_EXAMPLE, extract_json, parse_and_validate

log = logging.getLogger("meetingnotes.summarizer")

PROMPT = """You write minutes for a meeting from its transcript.

Rules:
- Use ONLY what the transcript says. Never invent facts, names, tasks or dates.
- "decisions" lists only things the people clearly agreed or decided.
- "action_items" lists every task someone agreed or was asked to do. Go through the transcript sentence by sentence:
  each sentence like "NAME will do something" or "NAME needs to do something" is one action item, even when it has no deadline.
  For each one give "task", "owner" and "deadline".
- "key_points" lists the three to six most important points of the discussion.
- If the owner or the deadline of a task is not stated in the transcript, write exactly "Not mentioned". Never guess.
- Keep each point short and plain. Write in English.
- Answer with one JSON object only, no other text, in exactly this shape:
{example}

{part_note}TRANSCRIPT:
{transcript}
"""

PART_NOTE = "This is part {i} of {n} of a longer meeting. Write notes for this part only.\n\n"

RETRY_HINT = "\n\nYour last answer could not be used ({problem}). Answer again with the JSON object only, in the shape above."

FINAL_PROMPT = """Below are the summaries of the consecutive parts of one meeting.
Write a short title (at most 10 words) and one summary paragraph (at most 120 words) for the whole meeting.
Use only what the part summaries say. Answer with one JSON object only: {{"title": "string", "summary": "string"}}

{parts}
"""


def build_prompt(transcript: str, problem: str | None = None, part: tuple[int, int] | None = None) -> str:
    note = PART_NOTE.format(i=part[0], n=part[1]) if part else ""
    prompt = PROMPT.format(example=json.dumps(NOTES_EXAMPLE, indent=2), transcript=transcript, part_note=note)
    return prompt + (RETRY_HINT.format(problem=problem) if problem else "")


def split_transcript(text: str, max_words: int) -> list[str]:
    """Cut a long transcript into parts of about ``max_words`` words, at sentence ends."""
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text.strip())
    parts, current, count = [], [], 0
    for s in sentences:
        n = len(s.split())
        if current and count + n > max_words:
            parts.append(" ".join(current))
            current, count = [], 0
        current.append(s)
        count += n
    if current:
        parts.append(" ".join(current))
    return parts


def _dedupe(items: list[str], threshold: float = 0.88) -> list[str]:
    out: list[str] = []
    for item in items:
        if not any(difflib.SequenceMatcher(None, item.lower(), seen.lower()).ratio() >= threshold for seen in out):
            out.append(item)
    return out


def merge_partial_notes(parts: list[dict]) -> dict:
    """Combine the notes of several parts into one set (pure function, no model needed).

    Points and decisions that are nearly the same are kept once. An action item that
    appears twice keeps the more complete owner and deadline.
    """
    if not parts:
        raise ValueError("nothing to merge")
    actions: list[dict] = []
    for p in parts:
        for a in p["action_items"]:
            twin = next((x for x in actions if difflib.SequenceMatcher(None, x["task"].lower(), a["task"].lower()).ratio() >= 0.85), None)
            if twin is None:
                actions.append(dict(a))
                continue
            for key in ("owner", "deadline"):
                if twin[key] == NOT_MENTIONED and a[key] != NOT_MENTIONED:
                    twin[key] = a[key]
    return {
        "title": parts[0]["title"],
        "summary": " ".join(p["summary"] for p in parts),
        "key_points": _dedupe([k for p in parts for k in p["key_points"]]),
        "decisions": _dedupe([d for p in parts for d in p["decisions"]]),
        "action_items": actions,
    }


class NotesWriter:
    """Calls the notes engine, retries on unusable output, and handles long meetings in parts."""

    def __init__(self, engine, retries: int = 4, long_threshold_words: int = 3000, part_words: int = 2500):
        self.engine = engine
        self.retries = retries
        self.long_threshold_words = long_threshold_words
        self.part_words = part_words

    def _ask_valid(self, transcript: str, part: tuple[int, int] | None = None) -> dict:
        problem = None
        for attempt in range(1, self.retries + 1):
            answer = self.engine.generate_json(build_prompt(transcript, problem, part))
            try:
                return parse_and_validate(answer)
            except (ValueError, TypeError) as exc:
                problem = str(exc)[:160]
                log.warning("notes attempt %d/%d unusable: %s", attempt, self.retries, problem)
        raise NotesInvalidError(detail=problem or "")

    def _final_title_summary(self, parts: list[dict]) -> tuple[str, str] | None:
        text = "\n".join(f"Part {i}: {p['summary']}" for i, p in enumerate(parts, 1))
        for _ in range(2):
            try:
                data = extract_json(self.engine.generate_json(FINAL_PROMPT.format(parts=text)))
                title, summary = str(data["title"]).strip(), str(data["summary"]).strip()
                if title and summary:
                    return title, summary
            except (ValueError, KeyError, TypeError):
                continue
        return None

    def write(self, transcript: str) -> dict:
        if not transcript or not transcript.strip():
            raise EmptyInputError()
        if len(transcript.split()) <= self.long_threshold_words:
            return self._ask_valid(transcript)
        pieces = split_transcript(transcript, self.part_words)
        log.info("long transcript: summarizing %d parts", len(pieces))
        partial = [self._ask_valid(piece, (i, len(pieces))) for i, piece in enumerate(pieces, 1)]
        merged = merge_partial_notes(partial)
        final = self._final_title_summary(partial)
        if final:
            merged["title"], merged["summary"] = final
        return merged

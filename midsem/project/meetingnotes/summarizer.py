"""Turn a transcript into validated notes: prompt, parse, check, retry, fall back."""
from __future__ import annotations

import json
import logging

from .errors import ApiError, EmptyInputError, MissingKeyError, NotesInvalidError, OfflineError, RateLimitError
from .schema import NOTES_EXAMPLE, parse_and_validate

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

TRANSCRIPT:
{transcript}
"""

RETRY_HINT = "\n\nYour last answer could not be used ({problem}). Answer again with the JSON object only, in the shape above."


def build_prompt(transcript: str, problem: str | None = None) -> str:
    prompt = PROMPT.format(example=json.dumps(NOTES_EXAMPLE, indent=2), transcript=transcript)
    return prompt + (RETRY_HINT.format(problem=problem) if problem else "")


class NotesWriter:
    """Calls the primary engine, falls back on service errors, retries on unusable output."""

    def __init__(self, primary, fallback=None, retries: int = 3):
        self.primary = primary
        self.fallback = fallback
        self.retries = retries

    def _ask(self, prompt: str) -> str:
        try:
            return self.primary.generate_json(prompt)
        except (MissingKeyError, RateLimitError, ApiError, OfflineError) as first:
            fb = self.fallback
            if fb is None or (hasattr(fb, "available") and not fb.available):
                raise first
            log.warning("primary engine failed (%s), using fallback %s", type(first).__name__, getattr(fb, "name", "?"))
            return fb.generate_json(prompt)

    def write(self, transcript: str) -> dict:
        if not transcript or not transcript.strip():
            raise EmptyInputError()
        problem = None
        for attempt in range(1, self.retries + 1):
            answer = self._ask(build_prompt(transcript, problem))
            try:
                return parse_and_validate(answer)
            except (ValueError, TypeError) as exc:
                problem = str(exc)[:160]
                log.warning("notes attempt %d/%d unusable: %s", attempt, self.retries, problem)
        raise NotesInvalidError(detail=problem or "")

"""The notes structure every model answer must match before it is saved."""
from __future__ import annotations

import json
import re

NOT_MENTIONED = "Not mentioned"

NOTES_EXAMPLE = {
    "title": "string",
    "summary": "string",
    "key_points": ["string"],
    "decisions": ["string"],
    "action_items": [{"task": "string", "owner": "string or Not mentioned", "deadline": "string or Not mentioned"}],
}

_VAGUE = {"", "none", "n/a", "na", "null", "unknown", "unspecified", "not specified", "not stated", "tbd", "-"}


def extract_json(text: str) -> dict:
    """Pull a JSON object out of a model answer, even if it is wrapped in a code fence."""
    if text is None:
        raise ValueError("empty answer")
    s = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*\})\s*```", s, re.S)
    if fence:
        s = fence.group(1)
    else:
        start, end = s.find("{"), s.rfind("}")
        if start == -1 or end <= start:
            raise ValueError("no JSON object found")
        s = s[start : end + 1]
    return json.loads(s)


def _clean_text(value, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"'{field}' must be a non-empty string")
    return value.strip()


def _clean_list(value, field: str) -> list[str]:
    if not isinstance(value, list):
        raise ValueError(f"'{field}' must be a list")
    out = []
    for item in value:
        if not isinstance(item, str):
            raise ValueError(f"'{field}' must hold strings")
        if item.strip():
            out.append(item.strip())
    return out


def _owner_or_deadline(value) -> str:
    if value is None:
        return NOT_MENTIONED
    if not isinstance(value, str):
        raise ValueError("owner and deadline must be strings")
    v = value.strip()
    return NOT_MENTIONED if v.lower() in _VAGUE else v


_KEY_VARIANTS = {
    "key_points": ("keyPoints", "key points", "keypoints", "points"),
    "action_items": ("actionItems", "action items", "actions", "tasks"),
    "decisions": ("decision",),
}


def _normalise_keys(data: dict) -> dict:
    """Small local models often rename keys. Accept the common variants, nothing more."""
    out = dict(data)
    for canonical, variants in _KEY_VARIANTS.items():
        if canonical not in out:
            for v in variants:
                if v in out:
                    out[canonical] = out.pop(v)
                    break
    return out


def validate_notes(data) -> dict:
    """Return clean notes or raise ValueError. Missing owners and deadlines become "Not mentioned"."""
    if not isinstance(data, dict):
        raise ValueError("notes must be a JSON object")
    data = _normalise_keys(data)
    items = data.get("action_items")
    if not isinstance(items, list):
        raise ValueError("'action_items' must be a list")
    actions = []
    for it in items:
        if not isinstance(it, dict):
            raise ValueError("each action item must be an object")
        actions.append({
            "task": _clean_text(it.get("task"), "task"),
            "owner": _owner_or_deadline(it.get("owner")),
            "deadline": _owner_or_deadline(it.get("deadline")),
        })
    return {
        "title": _clean_text(data.get("title"), "title"),
        "summary": _clean_text(data.get("summary"), "summary"),
        "key_points": _clean_list(data.get("key_points"), "key_points"),
        "decisions": _clean_list(data.get("decisions"), "decisions"),
        "action_items": actions,
    }


def parse_and_validate(answer: str) -> dict:
    """Parse a raw model answer and validate it. Raises ValueError (or JSON errors) when unusable."""
    return validate_notes(extract_json(answer))

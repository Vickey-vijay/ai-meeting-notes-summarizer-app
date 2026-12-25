import json

import pytest

from meetingnotes.schema import NOT_MENTIONED, extract_json, parse_and_validate, validate_notes

from conftest import GOOD_NOTES


def test_good_notes_pass_unchanged():
    assert validate_notes(GOOD_NOTES) == GOOD_NOTES


def test_missing_owner_and_deadline_become_not_mentioned():
    data = dict(GOOD_NOTES, action_items=[{"task": "Call the vendor"}, {"task": "Pay", "owner": " N/A ", "deadline": None}])
    out = validate_notes(data)
    assert out["action_items"][0]["owner"] == NOT_MENTIONED
    assert out["action_items"][0]["deadline"] == NOT_MENTIONED
    assert out["action_items"][1]["owner"] == NOT_MENTIONED


@pytest.mark.parametrize("bad", [
    {}, {**GOOD_NOTES, "title": ""}, {**GOOD_NOTES, "summary": 5}, {**GOOD_NOTES, "key_points": "x"},
    {**GOOD_NOTES, "decisions": [1]}, {**GOOD_NOTES, "action_items": "none"}, {**GOOD_NOTES, "action_items": [{"owner": "A"}]},
    [], "text",
])
def test_bad_shapes_are_rejected(bad):
    with pytest.raises(ValueError):
        validate_notes(bad)


def test_json_inside_a_code_fence_is_found():
    answer = "Here you go:\n```json\n" + json.dumps(GOOD_NOTES) + "\n```"
    assert parse_and_validate(answer)["title"] == "Launch planning"


def test_text_without_json_is_rejected():
    with pytest.raises(ValueError):
        extract_json("no braces here")

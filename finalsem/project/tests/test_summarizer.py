import json

import pytest

from meetingnotes.errors import ApiError, EmptyInputError, NotesInvalidError
from meetingnotes.summarizer import NotesWriter, build_prompt, merge_partial_notes, split_transcript

from conftest import GOOD_NOTES, FakeNotesEngine


def notes(title="T", summary="S", points=(), decisions=(), actions=()):
    return {"title": title, "summary": summary, "key_points": list(points), "decisions": list(decisions),
            "action_items": [dict(a) for a in actions]}


def test_prompt_forbids_guessing_and_holds_transcript():
    p = build_prompt("Priya sends the invite.")
    assert "Not mentioned" in p and "Never guess" in p and "Priya sends the invite." in p


def test_prompt_for_a_part_says_which_part():
    assert "part 2 of 5" in build_prompt("text", part=(2, 5))


def test_invalid_answer_is_retried_then_accepted():
    engine = FakeNotesEngine(["not json at all", GOOD_NOTES])
    result = NotesWriter(engine, retries=3).write("some transcript")
    assert result["title"] == "Launch planning" and engine.calls == 2
    assert "could not be used" in engine.prompts[1]


def test_renamed_keys_from_a_small_model_are_accepted():
    odd = {"title": "T", "summary": "S", "keyPoints": ["a"], "decisions": [], "actionItems": [{"task": "x"}]}
    result = NotesWriter(FakeNotesEngine([odd])).write("text")
    assert result["key_points"] == ["a"] and result["action_items"][0]["owner"] == "Not mentioned"


def test_gives_up_after_retries():
    engine = FakeNotesEngine(["nope"])
    with pytest.raises(NotesInvalidError):
        NotesWriter(engine, retries=3).write("text")
    assert engine.calls == 3


def test_service_errors_are_raised():
    with pytest.raises(ApiError):
        NotesWriter(FakeNotesEngine([ApiError()])).write("text")


def test_empty_transcript_is_rejected():
    with pytest.raises(EmptyInputError):
        NotesWriter(FakeNotesEngine([GOOD_NOTES])).write("   ")


# ---- long meetings ----

def test_split_keeps_every_word_and_respects_size():
    text = " ".join(f"Sentence number {i} is here." for i in range(200))
    parts = split_transcript(text, max_words=100)
    assert len(parts) > 5 and all(len(p.split()) <= 110 for p in parts)
    assert " ".join(parts).split() == text.split()


def test_merge_removes_repeats_and_fills_missing_owner():
    a = notes("First", "One.", ["Launch is 12 Dec"], ["Launch 12 Dec"], [{"task": "Send the invite", "owner": "Priya", "deadline": "Not mentioned"}])
    b = notes("Second", "Two.", ["Launch is on 12 Dec"], ["Launch on 12 Dec"],
              [{"task": "Send the invite", "owner": "Not mentioned", "deadline": "Friday"}, {"task": "Book the venue", "owner": "Ravi", "deadline": "Not mentioned"}])
    m = merge_partial_notes([a, b])
    assert m["title"] == "First" and m["summary"] == "One. Two."
    assert len(m["key_points"]) == 1 and len(m["decisions"]) == 1
    assert len(m["action_items"]) == 2
    invite = m["action_items"][0]
    assert invite["owner"] == "Priya" and invite["deadline"] == "Friday"


def test_merge_of_nothing_is_an_error():
    with pytest.raises(ValueError):
        merge_partial_notes([])


def long_text(words):
    return " ".join("Word." for _ in range(words))


def test_long_meeting_is_summarized_in_parts_then_merged():
    part_answer = notes("Part title", "Part summary.", ["p"], [], [{"task": "Do it", "owner": "A", "deadline": "Mon"}])
    final = {"title": "Whole meeting", "summary": "Whole summary."}
    engine = FakeNotesEngine([part_answer, part_answer, part_answer, final])
    writer = NotesWriter(engine, long_threshold_words=100, part_words=100)
    result = writer.write(long_text(250))
    assert result["title"] == "Whole meeting" and result["summary"] == "Whole summary."
    assert len(result["action_items"]) == 1  # the same task in three parts is kept once
    assert engine.calls == 4 and "part 1 of 3" in engine.prompts[0]


def test_failed_final_summary_falls_back_to_joined_summaries():
    part_answer = notes("Part title", "Part summary.", [], [], [])
    engine = FakeNotesEngine([part_answer, part_answer, part_answer, "not json"])
    result = NotesWriter(engine, long_threshold_words=100, part_words=100).write(long_text(250))
    assert result["title"] == "Part title" and result["summary"].count("Part summary.") == 3


def test_short_meeting_uses_one_call():
    engine = FakeNotesEngine([GOOD_NOTES])
    NotesWriter(engine, long_threshold_words=3000).write("short text")
    assert engine.calls == 1

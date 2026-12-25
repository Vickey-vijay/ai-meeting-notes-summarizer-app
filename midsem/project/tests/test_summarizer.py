import pytest

from meetingnotes.errors import ApiError, EmptyInputError, MissingKeyError, NotesInvalidError, RateLimitError
from meetingnotes.summarizer import NotesWriter, build_prompt

from conftest import GOOD_NOTES, FakeNotesEngine


def test_prompt_forbids_guessing_and_holds_transcript():
    p = build_prompt("Priya sends the invite.")
    assert "Not mentioned" in p and "Never guess" in p and "Priya sends the invite." in p


def test_invalid_answer_is_retried_then_accepted():
    engine = FakeNotesEngine(["not json at all", GOOD_NOTES])
    notes = NotesWriter(engine, retries=3).write("some transcript")
    assert notes["title"] == "Launch planning" and engine.calls == 2
    assert "could not be used" in engine.prompts[1]


def test_gives_up_after_retries():
    engine = FakeNotesEngine(["nope"])
    with pytest.raises(NotesInvalidError):
        NotesWriter(engine, retries=3).write("text")
    assert engine.calls == 3


def test_falls_back_when_primary_is_rate_limited():
    primary = FakeNotesEngine([RateLimitError()])
    fallback = FakeNotesEngine([GOOD_NOTES])
    fallback.available = True
    notes = NotesWriter(primary, fallback).write("text")
    assert notes["title"] == "Launch planning" and fallback.calls == 1


def test_no_fallback_key_raises_original_error():
    primary = FakeNotesEngine([MissingKeyError()])
    fallback = FakeNotesEngine([GOOD_NOTES])
    fallback.available = False
    with pytest.raises(MissingKeyError):
        NotesWriter(primary, fallback).write("text")
    assert fallback.calls == 0


def test_api_error_without_fallback_is_raised():
    with pytest.raises(ApiError):
        NotesWriter(FakeNotesEngine([ApiError()])).write("text")


def test_empty_transcript_is_rejected():
    with pytest.raises(EmptyInputError):
        NotesWriter(FakeNotesEngine([GOOD_NOTES])).write("   ")

"""The whole app through Flask's test client, with fake engines in place of the AI services."""
import io
import time

import pytest

from app import create_app
from meetingnotes.db import Database
from meetingnotes.errors import MissingKeyError
from meetingnotes.pipeline import Pipeline
from meetingnotes.summarizer import NotesWriter

from conftest import GOOD_NOTES, FakeNotesEngine, FakeSpeech, make_tone


def build(settings, notes_engine=None, speech=None):
    db = Database(settings.db_path)
    pipe = Pipeline(settings, db, speech or FakeSpeech(), NotesWriter(notes_engine or FakeNotesEngine([GOOD_NOTES])))
    app = create_app(settings, pipe)
    return app.test_client(), db, pipe


def wait_done(db, mid, timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        m = db.get(mid)
        if m["status"] in ("done", "failed"):
            return m
        time.sleep(0.1)
    raise AssertionError("meeting did not finish")


def post_file(client, name, data):
    return client.post("/api/upload", data={"file": (io.BytesIO(data), name)}, content_type="multipart/form-data")


def test_pages_load(settings):
    client, _, _ = build(settings)
    for url in ("/", "/record", "/upload", "/history"):
        assert client.get(url).status_code == 200


def test_unsupported_type_is_refused_with_a_plain_message(settings):
    client, _, _ = build(settings)
    r = post_file(client, "notes.exe", b"x")
    assert r.status_code == 400 and "not supported" in r.get_json()["error"]


def test_file_over_the_limit_is_refused(settings):
    settings.max_upload_mb = 1
    client, _, _ = build(settings)
    r = post_file(client, "big.txt", b"x" * (2 * 1024 * 1024))
    assert r.status_code == 413 and "MB limit" in r.get_json()["error"]


def test_transcript_upload_gives_notes_without_speech_step(settings):
    speech = FakeSpeech()
    client, db, _ = build(settings, speech=speech)
    r = post_file(client, "standup.vtt", b"WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nPriya sends the invite.\n")
    mid = r.get_json()["id"]
    m = wait_done(db, mid)
    assert m["status"] == "done" and m["notes"]["title"] == "Launch planning" and speech.calls == 0
    assert "Priya sends the invite." in m["transcript"]
    page = client.get(f"/meetings/{mid}").get_data(as_text=True)
    for tab in ("Summary", "Decisions", "Action items", "Transcript"):
        assert tab in page
    assert page.count("Not mentioned") >= 3


def test_audio_upload_runs_all_steps(settings, tmp_path):
    speech = FakeSpeech()
    client, db, _ = build(settings, speech=speech)
    audio = make_tone(tmp_path / "meeting.wav", seconds=25)
    r = post_file(client, "meeting.wav", audio.read_bytes())
    m = wait_done(db, r.get_json()["id"])
    assert m["status"] == "done" and speech.calls == 3  # 25 s with 10 s chunks


def test_failed_step_keeps_transcript_and_retry_skips_transcription(settings, tmp_path):
    speech = FakeSpeech()
    engine = FakeNotesEngine([MissingKeyError(), GOOD_NOTES])
    client, db, _ = build(settings, notes_engine=engine, speech=speech)
    audio = make_tone(tmp_path / "meeting.wav", seconds=5)
    mid = post_file(client, "meeting.wav", audio.read_bytes()).get_json()["id"]
    m = wait_done(db, mid)
    assert m["status"] == "failed" and "API key" in m["error"] and m["transcript"]
    calls_before = speech.calls
    assert client.post(f"/api/meetings/{mid}/retry").status_code == 200
    m = wait_done(db, mid)
    assert m["status"] == "done" and speech.calls == calls_before


def test_silent_recording_fails_with_a_clear_message(settings, tmp_path):
    client, db, _ = build(settings)
    quiet = make_tone(tmp_path / "quiet.wav", seconds=5, silent=True)
    m = wait_done(db, post_file(client, "quiet.wav", quiet.read_bytes()).get_json()["id"])
    assert m["status"] == "failed" and "no sound" in m["error"]


def test_retry_is_only_for_failed_meetings(settings):
    client, db, _ = build(settings)
    mid = post_file(client, "a.txt", b"hello team").get_json()["id"]
    wait_done(db, mid)
    assert client.post(f"/api/meetings/{mid}/retry").status_code == 409


def test_recording_saved_in_chunks_then_processed(settings, tmp_path):
    client, db, _ = build(settings)
    audio = make_tone(tmp_path / "rec.wav", seconds=6)
    data = audio.read_bytes()
    mid = client.post("/api/recordings").get_json()["id"]
    third = len(data) // 3
    for part in (data[:third], data[third:2 * third], data[2 * third:]):
        assert client.post(f"/api/recordings/{mid}/chunk", data=part).status_code == 200
    assert db.get(mid)["status"] == "uploading"
    client.post(f"/api/recordings/{mid}/finish")
    m = wait_done(db, mid)
    assert m["status"] == "done" and m["source"] == "record"


def test_empty_recording_is_marked_failed(settings):
    client, db, _ = build(settings)
    mid = client.post("/api/recordings").get_json()["id"]
    client.post(f"/api/recordings/{mid}/finish")
    assert db.get(mid)["status"] == "failed"


def test_cancel_removes_the_recording(settings):
    client, db, _ = build(settings)
    mid = client.post("/api/recordings").get_json()["id"]
    client.post(f"/api/recordings/{mid}/chunk", data=b"abc")
    client.post(f"/api/recordings/{mid}/cancel")
    assert db.get(mid) is None and not list(settings.recordings_dir.glob(f"{mid}_*"))


def test_history_lists_and_delete_removes_files(settings):
    client, db, _ = build(settings)
    mid = post_file(client, "a.txt", b"hello team").get_json()["id"]
    wait_done(db, mid)
    assert "a" in client.get("/history").get_data(as_text=True)
    assert client.post(f"/api/meetings/{mid}/delete").status_code == 200
    assert db.get(mid) is None and not list(settings.recordings_dir.glob(f"{mid}_*"))
    assert client.get(f"/meetings/{mid}").status_code == 404


def test_history_survives_a_restart(settings):
    client, db, _ = build(settings)
    mid = post_file(client, "a.txt", b"hello team").get_json()["id"]
    wait_done(db, mid)
    client2, db2, _ = build(settings)
    assert any(m["id"] == mid for m in db2.list())
    assert "a" in client2.get("/history").get_data(as_text=True)


def test_exports_open_and_match_the_notes(settings):
    from docx import Document

    client, db, _ = build(settings)
    mid = post_file(client, "a.txt", b"hello team").get_json()["id"]
    wait_done(db, mid)
    pdf = client.get(f"/meetings/{mid}/export/pdf")
    assert pdf.status_code == 200 and pdf.data.startswith(b"%PDF")
    docx = client.get(f"/meetings/{mid}/export/docx")
    assert docx.status_code == 200
    doc = Document(io.BytesIO(docx.data))
    text = "\n".join(p.text for p in doc.paragraphs) + "\n".join(c.text for t in doc.tables for r in t.rows for c in r.cells)
    for expected in ("Launch planning", "Send the invite", "Priya", "Not mentioned"):
        assert expected in text


def test_export_of_unfinished_meeting_is_refused(settings):
    client, db, _ = build(settings)
    mid = db.create("x", "upload_transcript", None, "failed")
    assert client.get(f"/meetings/{mid}/export/pdf").status_code == 409


def test_a_chunk_sent_twice_is_saved_once(settings):
    client, db, _ = build(settings)
    mid = client.post("/api/recordings").get_json()["id"]
    assert client.post(f"/api/recordings/{mid}/chunk?i=0", data=b"AAAA").status_code == 200
    again = client.post(f"/api/recordings/{mid}/chunk?i=0", data=b"AAAA").get_json()
    assert again["duplicate"] is True
    client.post(f"/api/recordings/{mid}/chunk?i=1", data=b"BBBB")
    from pathlib import Path
    assert Path(db.get(mid)["file_path"]).read_bytes() == b"AAAABBBB"


def test_keys_are_removed_from_error_details():
    from meetingnotes.errors import ApiError
    err = ApiError(detail="HTTP 400: key AIzaSyA1234567890abcdefghijklmnopqrstu was rejected; Bearer abc.def")
    assert "AIza" not in err.detail and "abc.def" not in err.detail and "***" in err.detail


def test_retry_resumes_at_the_part_that_failed(settings, tmp_path):
    from meetingnotes.errors import ApiError

    class FlakySpeech:
        def __init__(self):
            self.calls, self.fail_on = 0, 2

        def transcribe(self, path):
            self.calls += 1
            if self.calls == self.fail_on:
                raise ApiError()
            return f"text of {path.name}"

    speech = FlakySpeech()
    client, db, _ = build(settings, speech=speech)
    audio = make_tone(tmp_path / "meeting.wav", seconds=25)  # three parts of 10 seconds
    mid = post_file(client, "meeting.wav", audio.read_bytes()).get_json()["id"]
    assert wait_done(db, mid)["status"] == "failed" and speech.calls == 2
    client.post(f"/api/meetings/{mid}/retry")
    m = wait_done(db, mid)
    assert m["status"] == "done" and speech.calls == 4  # part 1 was kept: only parts 2 and 3 were sent again
    assert m["transcript"].count("text of") == 3


def test_home_page_is_never_cached(settings):
    client, _, _ = build(settings)
    assert client.get("/").headers["Cache-Control"] == "no-store"

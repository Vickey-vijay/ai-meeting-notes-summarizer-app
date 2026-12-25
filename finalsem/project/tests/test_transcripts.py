import pytest

from meetingnotes.errors import EmptyInputError
from meetingnotes.transcripts import parse_transcript_text, read_transcript_file

VTT = """WEBVTT

NOTE a comment

1
00:00:01.000 --> 00:00:03.500
<v Priya>Hello everyone.</v>

00:00:04.000 --> 00:00:06.000
Let us start.
"""

SRT = """1
00:00:01,000 --> 00:00:03,500
Hello everyone.

2
00:00:04,000 --> 00:00:06,000
Let us start.
"""


def test_vtt_keeps_only_spoken_text():
    assert parse_transcript_text(VTT, "vtt") == "Hello everyone.\nLet us start."


def test_srt_drops_numbers_and_times():
    assert parse_transcript_text(SRT, "srt") == "Hello everyone.\nLet us start."


def test_txt_is_kept_as_is():
    assert parse_transcript_text("  one\n\n\n\ntwo  ", "txt") == "one\n\ntwo"


def test_empty_transcript_is_rejected():
    with pytest.raises(EmptyInputError):
        parse_transcript_text("WEBVTT\n\n", "vtt")


def test_file_with_odd_encoding_is_read(tmp_path):
    p = tmp_path / "a.txt"
    p.write_bytes("caf\xe9 meeting".encode("cp1252"))
    assert "meeting" in read_transcript_file(p)

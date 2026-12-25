import pytest

from meetingnotes.errors import BadFileError, SilentAudioError
from meetingnotes.media import check_has_sound, prepare_audio

from conftest import make_tone


def test_long_audio_is_split_into_chunks(tmp_path):
    src = make_tone(tmp_path / "tone.wav", seconds=25)
    chunks = prepare_audio(src, tmp_path / "work", chunk_seconds=10)
    assert len(chunks) == 3 and all(c.suffix == ".mp3" for c in chunks)


def test_short_audio_is_one_chunk(tmp_path):
    src = make_tone(tmp_path / "tone.wav", seconds=5)
    assert len(prepare_audio(src, tmp_path / "work", chunk_seconds=600)) == 1


def test_silent_audio_is_rejected(tmp_path):
    src = make_tone(tmp_path / "quiet.wav", seconds=5, silent=True)
    with pytest.raises(SilentAudioError):
        check_has_sound(src)


def test_empty_file_is_rejected(tmp_path):
    p = tmp_path / "empty.mp3"
    p.write_bytes(b"")
    with pytest.raises(BadFileError):
        prepare_audio(p, tmp_path / "work")


def test_garbage_file_is_rejected(tmp_path):
    p = tmp_path / "bad.mp3"
    p.write_bytes(b"this is not audio" * 50)
    with pytest.raises(BadFileError):
        prepare_audio(p, tmp_path / "work")

"""Flask app: Record, Upload, History and the notes page."""
from __future__ import annotations

import logging
import os
import shutil
import webbrowser
from logging.handlers import RotatingFileHandler
from pathlib import Path
from threading import Timer

from flask import Flask, abort, jsonify, redirect, render_template, request, send_file, url_for
from werkzeug.utils import secure_filename

from meetingnotes.config import ALLOWED_MEDIA, ALLOWED_TRANSCRIPT, BASE_DIR, Settings
from meetingnotes.db import Database
from meetingnotes.export import export_docx, export_pdf
from meetingnotes.hardware import choose_models, detect_machine
from meetingnotes.local_engines import FasterWhisperEngine, OllamaEngine
from meetingnotes.pipeline import Pipeline, source_for_extension
from meetingnotes.summarizer import NotesWriter

log = logging.getLogger("meetingnotes.app")

TYPE_HELP = "Use video (mp4, mkv, webm, mov), audio (mp3, wav, m4a, ogg, flac) or a transcript (vtt, srt, txt)."


def _setup_logging(settings: Settings) -> None:
    root = logging.getLogger("meetingnotes")
    if any(isinstance(h, RotatingFileHandler) for h in root.handlers):
        return
    root.setLevel(logging.INFO)
    handler = RotatingFileHandler(BASE_DIR / "app.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root.addHandler(handler)


def build_pipeline(settings: Settings, db: Database) -> Pipeline:
    """Choose model sizes for this laptop and wire the local engines into the pipeline."""
    machine = detect_machine()
    choice = choose_models(machine, settings.force_cpu)
    log.info("machine: %.1f GB RAM, gpu=%s (%.1f GB); choice: %s", machine.ram_gb, machine.gpu_name, machine.vram_gb, choice)
    speech = FasterWhisperEngine(settings, choice)
    ollama = OllamaEngine(settings, choice)
    writer = NotesWriter(ollama, retries=settings.notes_retries, long_threshold_words=settings.long_threshold_words,
                         part_words=settings.part_words)
    pipe = Pipeline(settings, db, speech=speech, notes_writer=writer)
    note = choice.note
    if settings.whisper_model or settings.ollama_model:  # sizes set by hand in .env: say what is really used
        note = f"Models set in the .env file: speech {settings.whisper_model or choice.whisper_model}, notes {settings.ollama_model or choice.ollama_model}."
    pipe.system_note = note  # shown on the home screen
    pipe.ollama = ollama
    return pipe


def create_app(settings: Settings | None = None, pipeline: Pipeline | None = None) -> Flask:
    settings = settings or Settings()
    settings.ensure_dirs()
    _setup_logging(settings)
    db = Database(settings.db_path)
    pipeline = pipeline or build_pipeline(settings, db)

    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = settings.max_upload_mb * 1024 * 1024
    app.config["SETTINGS"], app.config["DB"], app.config["PIPELINE"] = settings, db, pipeline

    @app.after_request
    def no_stale_home(resp):
        """The home page is never cached, so a restart never shows an old screen."""
        if request.endpoint == "home":
            resp.headers["Cache-Control"] = "no-store"
        return resp

    def meeting_or_404(meeting_id: int) -> dict:
        m = db.get(meeting_id)
        if m is None:
            abort(404)
        return m

    def public(m: dict) -> dict:
        return {"id": m["id"], "title": m["title"], "source": m["source"], "status": m["status"], "error": m["error"],
                "created_at": m["created_at"], "has_notes": m["notes"] is not None}

    @app.errorhandler(413)
    def too_large(_):
        return jsonify(error=f"This file is larger than the {settings.max_upload_mb} MB limit. Use a smaller file."), 413

    @app.errorhandler(404)
    def not_found(_):
        if request.path.startswith("/api/"):
            return jsonify(error="That meeting was not found."), 404
        return render_template("message.html", heading="Not found", message="That page or meeting does not exist."), 404

    # ---- pages ----
    @app.get("/")
    def home():
        return render_template("home.html", system_note=getattr(pipeline, "system_note", ""))

    @app.get("/api/health")
    def api_health():
        """Is the local model service ready? The home screen shows a warning when it is not."""
        ollama = getattr(pipeline, "ollama", None)
        return jsonify(ollama.health() if ollama else {"running": True, "model_ready": True, "model": ""})

    @app.get("/record")
    def record_page():
        return render_template("record.html")

    @app.get("/upload")
    def upload_page():
        return render_template("upload.html", type_help=TYPE_HELP, limit=settings.max_upload_mb)

    @app.get("/history")
    def history_page():
        return render_template("history.html", meetings=db.list())

    @app.get("/meetings/<int:meeting_id>")
    def meeting_page(meeting_id: int):
        return render_template("meeting.html", m=meeting_or_404(meeting_id))

    # ---- upload ----
    @app.post("/api/upload")
    def api_upload():
        f = request.files.get("file")
        if f is None or not f.filename:
            return jsonify(error="Choose a file first. " + TYPE_HELP), 400
        ext = Path(f.filename).suffix.lower().lstrip(".")
        if ext not in ALLOWED_MEDIA | ALLOWED_TRANSCRIPT:
            return jsonify(error=f"'.{ext or '?'}' files are not supported. {TYPE_HELP}"), 400
        meeting_id = db.create(Path(f.filename).stem or "Untitled meeting", source_for_extension(ext), None)
        dest = settings.recordings_dir / f"{meeting_id}_{secure_filename(f.filename) or 'upload.' + ext}"
        try:
            f.save(dest)
        except OSError:
            log.exception("could not save upload")
            db.update(meeting_id, status="failed", error="The upload could not be saved. Check free disk space and try again.")
            return jsonify(error="The upload could not be saved. Check free disk space and try again.", id=meeting_id), 500
        db.update(meeting_id, file_path=str(dest))
        pipeline.start(meeting_id)
        return jsonify(id=meeting_id, url=url_for("meeting_page", meeting_id=meeting_id))

    # ---- recording (saved in chunks while the meeting goes on) ----
    @app.post("/api/recordings")
    def api_recording_start():
        meeting_id = db.create("Recording", "record", None)
        path = settings.recordings_dir / f"{meeting_id}_recording.webm"
        path.write_bytes(b"")
        db.update(meeting_id, file_path=str(path))
        return jsonify(id=meeting_id)

    @app.post("/api/recordings/<int:meeting_id>/chunk")
    def api_recording_chunk(meeting_id: int):
        m = meeting_or_404(meeting_id)
        if m["source"] != "record" or m["status"] != "uploading":
            return jsonify(error="This recording is no longer open."), 409
        # The browser numbers each chunk. A chunk sent again after a lost reply is ignored, so audio is never saved twice.
        index = request.args.get("i", type=int)
        marker = Path(m["file_path"] + ".next")
        expected = int(marker.read_text()) if marker.exists() else 0
        if index is not None and index < expected:
            return jsonify(ok=True, duplicate=True, size=Path(m["file_path"]).stat().st_size)
        data = request.get_data()
        if data:
            with open(m["file_path"], "ab") as fh:
                fh.write(data)
        if index is not None:
            marker.write_text(str(index + 1))
        return jsonify(ok=True, size=Path(m["file_path"]).stat().st_size)

    @app.post("/api/recordings/<int:meeting_id>/finish")
    def api_recording_finish(meeting_id: int):
        m = meeting_or_404(meeting_id)
        if m["source"] != "record" or m["status"] != "uploading":
            return jsonify(error="This recording is no longer open."), 409
        if Path(m["file_path"]).stat().st_size == 0:
            db.update(meeting_id, status="failed", error="The recording is empty. Nothing was captured.")
            return jsonify(id=meeting_id, url=url_for("meeting_page", meeting_id=meeting_id))
        db.update(meeting_id, title="Recorded meeting " + m["created_at"].replace("T", " "))
        pipeline.start(meeting_id)
        return jsonify(id=meeting_id, url=url_for("meeting_page", meeting_id=meeting_id))

    @app.post("/api/recordings/<int:meeting_id>/cancel")
    def api_recording_cancel(meeting_id: int):
        m = meeting_or_404(meeting_id)
        if m["status"] == "uploading" and m["source"] == "record":
            _remove_files(m)
            db.delete(meeting_id)
        return jsonify(ok=True)

    # ---- meetings ----
    @app.get("/api/meetings/<int:meeting_id>")
    def api_meeting(meeting_id: int):
        return jsonify(public(meeting_or_404(meeting_id)))

    @app.post("/api/meetings/<int:meeting_id>/retry")
    def api_retry(meeting_id: int):
        m = meeting_or_404(meeting_id)
        if m["status"] != "failed":
            return jsonify(error="Only a failed meeting can be retried."), 409
        db.update(meeting_id, status="transcribing" if not m["transcript"] else "summarizing", error=None)
        pipeline.start(meeting_id)
        return jsonify(ok=True)

    @app.post("/api/meetings/<int:meeting_id>/delete")
    def api_delete(meeting_id: int):
        m = meeting_or_404(meeting_id)
        _remove_files(m)
        db.delete(meeting_id)
        return jsonify(ok=True)

    @app.get("/meetings/<int:meeting_id>/export/<fmt>")
    def export(meeting_id: int, fmt: str):
        m = meeting_or_404(meeting_id)
        if m["status"] != "done" or not m["notes"]:
            abort(409)
        out = settings.exports_dir / f"meeting_{meeting_id}.{fmt}"
        if fmt == "pdf":
            export_pdf(m, out)
        elif fmt == "docx":
            export_docx(m, out)
        else:
            abort(404)
        safe = secure_filename(m["title"]) or f"meeting_{meeting_id}"
        return send_file(out, as_attachment=True, download_name=f"{safe}.{fmt}")

    @app.get("/meetings/<int:meeting_id>/recording")
    def recording(meeting_id: int):
        m = meeting_or_404(meeting_id)
        if not m["file_path"] or not Path(m["file_path"]).exists():
            abort(404)
        return send_file(m["file_path"], as_attachment=True)

    def _remove_files(m: dict) -> None:
        if m.get("file_path"):
            Path(m["file_path"]).unlink(missing_ok=True)
            Path(m["file_path"] + ".next").unlink(missing_ok=True)
        shutil.rmtree(settings.work_dir / str(m["id"]), ignore_errors=True)
        for ext in ("pdf", "docx"):
            (settings.exports_dir / f"meeting_{m['id']}.{ext}").unlink(missing_ok=True)

    return app


def _recover_stuck(app: Flask) -> None:
    """After a restart, meetings left mid-way are marked failed so they can be retried."""
    db: Database = app.config["DB"]
    for m in db.list():
        if m["status"] in ("transcribing", "summarizing"):
            db.update(m["id"], status="failed", error="The app was closed while this meeting was processing. Press Retry.")
        elif m["status"] == "uploading" and m["source"] == "record" and m["file_path"] and Path(m["file_path"]).exists() \
                and Path(m["file_path"]).stat().st_size > 0:
            db.update(m["id"], status="failed", error="The recording was interrupted. The saved part can be processed with Retry.")


if __name__ == "__main__":
    application = create_app()
    _recover_stuck(application)
    port = int(os.getenv("PORT", "5000"))
    if os.getenv("NO_BROWSER") != "1":
        Timer(1.2, lambda: webbrowser.open(f"http://127.0.0.1:{port}/")).start()
    import window_watch  # ends the server when the run.bat window is closed (only when run.bat asked for it)

    window_watch.start_if_enabled()
    application.run(host="127.0.0.1", port=port, debug=False, threaded=True)

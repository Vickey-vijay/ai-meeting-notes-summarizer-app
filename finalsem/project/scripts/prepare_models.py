"""Download the speech model chosen for this laptop (run by setup.bat; needs the internet once)."""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from meetingnotes.config import Settings  # noqa: E402
from meetingnotes.hardware import choose_models, detect_machine  # noqa: E402


def main() -> int:
    settings = Settings()
    choice = choose_models(detect_machine(), settings.force_cpu)
    size = settings.whisper_model or choice.whisper_model
    print(f"Downloading the speech model '{size}' (one time, a few hundred MB)...")
    try:
        from faster_whisper.utils import download_model

        path = download_model(size)
    except Exception as exc:
        print(f"FAILED: {exc}")
        return 1
    print("Speech model ready:", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Look at this laptop and choose model sizes that fit it."""
from __future__ import annotations

import ctypes
import logging
import os
import shutil
import subprocess
from dataclasses import dataclass

log = logging.getLogger("meetingnotes.hardware")


@dataclass(frozen=True)
class Machine:
    ram_gb: float
    gpu_name: str | None
    vram_gb: float


@dataclass(frozen=True)
class ModelChoice:
    whisper_model: str
    whisper_device: str  # "cuda" or "cpu"
    whisper_compute: str
    ollama_model: str
    note: str  # one plain sentence shown on screen


def total_ram_gb() -> float:
    """Installed memory in GB (Windows first, then a Linux fallback)."""
    try:
        class _Mem(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                        ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong),
                        ("ullAvailPageFile", ctypes.c_ulonglong), ("ullTotalVirtual", ctypes.c_ulonglong),
                        ("ullAvailVirtual", ctypes.c_ulonglong), ("sullAvailExtendedVirtual", ctypes.c_ulonglong)]

        stat = _Mem()
        stat.dwLength = ctypes.sizeof(_Mem)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))  # type: ignore[attr-defined]
        return round(stat.ullTotalPhys / 1024 ** 3, 1)
    except Exception:
        try:
            return round(os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / 1024 ** 3, 1)
        except Exception:
            return 8.0


def gpu_info() -> tuple[str, float] | None:
    """Name and dedicated memory (GB) of the first NVIDIA graphics card, or None."""
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    try:
        out = subprocess.run([exe, "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=15).stdout.strip().splitlines()
        name, mem = [x.strip() for x in out[0].split(",")]
        return name, round(float(mem) / 1024, 1)
    except Exception as exc:
        log.warning("could not read the graphics card: %s", exc)
        return None


def detect_machine() -> Machine:
    gpu = gpu_info()
    return Machine(total_ram_gb(), gpu[0] if gpu else None, gpu[1] if gpu else 0.0)


def choose_models(m: Machine, force_cpu: bool = False) -> ModelChoice:
    """Pick the biggest models that fit. Rules are simple on purpose so they can be explained."""
    vram = 0.0 if force_cpu else m.vram_gb
    if vram >= 8 and m.ram_gb >= 16:
        return ModelChoice("medium", "cuda", "float16", "llama3.1:8b", f"Using the {m.gpu_name} ({vram:g} GB): medium speech model and Llama 3.1 8B.")
    if vram >= 5.5 and m.ram_gb >= 12:
        return ModelChoice("small", "cuda", "float16", "llama3.1:8b", f"Using the {m.gpu_name} ({vram:g} GB): small speech model and Llama 3.1 8B.")
    if vram >= 3:
        return ModelChoice("small", "cuda", "int8_float16", "llama3.2:3b", f"Using the {m.gpu_name} ({vram:g} GB): small speech model and Llama 3.2 3B.")
    if m.ram_gb >= 12:
        return ModelChoice("base", "cpu", "int8", "llama3.2:3b", "No usable graphics card, so the processor is used. Expect long waits for long meetings.")
    return ModelChoice("tiny", "cpu", "int8", "llama3.2:1b", "Little memory and no usable graphics card: the smallest models are used. Notes will be less accurate and slow.")


if __name__ == "__main__":  # used by setup.bat: prints the models chosen for this laptop
    from .config import Settings

    s = Settings()
    c = choose_models(detect_machine(), s.force_cpu)
    print(f"WHISPER={s.whisper_model or c.whisper_model}")
    print(f"OLLAMA={s.ollama_model or c.ollama_model}")
    print(f"NOTE={c.note}")

"""Audio loading with ffmpeg (works for any video or audio format)."""
import os
import shutil
import subprocess

import numpy as np

SR = 16000


_BUNDLED = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bin",
                        "ffmpeg.exe" if os.name == "nt" else "ffmpeg")


def _ffmpeg() -> str:
    if os.path.exists(_BUNDLED):
        return _BUNDLED
    found = shutil.which("ffmpeg")
    if not found:
        raise RuntimeError("برنامج ffmpeg غير موجود. أعد تشغيل ملف التثبيت.")
    return found


def load_audio(path: str) -> np.ndarray:
    """Decode any media file to 16 kHz mono float32."""
    cmd = [
        _ffmpeg(), "-nostdin", "-loglevel", "error", "-i", path,
        "-vn", "-ac", "1", "-ar", str(SR), "-f", "s16le", "-",
    ]
    flags = 0x08000000 if os.name == "nt" else 0          # no console window on Windows
    proc = subprocess.run(cmd, capture_output=True, creationflags=flags)
    if proc.returncode != 0 or not proc.stdout:
        msg = proc.stderr.decode(errors="ignore").strip()[-400:]
        raise RuntimeError(f"تعذّر قراءة الصوت من الملف. {msg}")
    return np.frombuffer(proc.stdout, np.int16).astype(np.float32) / 32768.0


def slice_audio(audio: np.ndarray, start: float, end: float) -> np.ndarray:
    return audio[max(0, int(start * SR)): max(0, int(end * SR))]


def duration(audio: np.ndarray) -> float:
    return len(audio) / SR

"""Speech to text.

- Whisper (faster-whisper): ~100 languages, automatic language detection,
  per-segment detection so mixed-language speech is tracked.
- MMS (Meta, 1000+ languages): for languages Whisper does not know
  (e.g. Luganda, Acholi, Ateso). The language must be given (ISO 639-3).
"""
import os

import numpy as np

from .audio import SR, slice_audio

_models = {}


def _device():
    try:
        import torch
        if os.name == "nt":   # let CTranslate2 find the CUDA/cuDNN DLLs shipped with torch
            lib = os.path.join(os.path.dirname(torch.__file__), "lib")
            if os.path.isdir(lib):
                os.environ["PATH"] = lib + os.pathsep + os.environ.get("PATH", "")
                try:
                    os.add_dll_directory(lib)
                except Exception:
                    pass
        return "cuda" if torch.cuda.is_available() else "cpu"
    except Exception:
        return "cpu"


# ---------------------------------------------------------------- Whisper
def _whisper(size: str):
    key = ("whisper", size)
    if key not in _models:
        from faster_whisper import WhisperModel
        dev = _device()
        compute = "float16" if dev == "cuda" else "int8"
        threads = int(os.environ.get("MUTARJIM_THREADS", "0")) or os.cpu_count() or 4
        _models[key] = WhisperModel(size, device=dev, compute_type=compute, cpu_threads=threads)
    return _models[key]


def transcribe_whisper(audio: np.ndarray, size: str = "large-v3", language: str | None = None,
                       progress=None) -> tuple[list[dict], str, float]:
    model = _whisper(size)
    seg_iter, info = model.transcribe(
        audio,
        language=language,
        multilingual=language is None,     # re-detect language through the file
        task="transcribe",                 # never let Whisper translate on its own
        vad_filter=True,
        beam_size=5,
        condition_on_previous_text=False,  # fewer repetition loops on long files
    )
    total = max(info.duration, 1e-6)
    segments = []
    for s in seg_iter:
        text = s.text.strip()
        if not text:
            continue
        segments.append({
            "start": round(s.start, 2), "end": round(s.end, 2), "text": text,
            "lang": language or info.language, "lang_prob": None,
        })
        if progress:
            progress(min(s.end / total, 1.0))

    # Per-segment language check (catches switching between languages)
    if language is None and hasattr(model, "detect_language"):
        for seg in segments:
            if seg["end"] - seg["start"] < 1.5:
                continue
            try:
                lang, prob, _ = model.detect_language(audio=slice_audio(audio, seg["start"], seg["end"]))
            except Exception:
                break
            seg["lang_prob"] = round(float(prob), 2)
            if prob >= 0.6:
                seg["lang"] = lang
    return segments, info.language, float(info.language_probability)


# ---------------------------------------------------------------- MMS
MMS_MODEL = "facebook/mms-1b-all"


def _speech_chunks(audio: np.ndarray, max_len: float = 20.0) -> list[tuple[float, float]]:
    """Split on silence using the VAD bundled with faster-whisper; fixed windows as fallback."""
    try:
        from faster_whisper.vad import VadOptions, get_speech_timestamps
        ts = get_speech_timestamps(audio, VadOptions(min_silence_duration_ms=400))
        spans = [(t["start"] / SR, t["end"] / SR) for t in ts]
    except Exception:
        n = len(audio) / SR
        spans = [(i, min(i + max_len, n)) for i in np.arange(0, n, max_len)]
    chunks = []
    for st, en in spans:
        while en - st > max_len:
            chunks.append((st, st + max_len))
            st += max_len
        if chunks and en - chunks[-1][0] <= max_len and st - chunks[-1][1] < 0.6:
            chunks[-1] = (chunks[-1][0], en)   # merge close pieces into one subtitle line
        else:
            chunks.append((st, en))
    return [(round(float(a), 2), round(float(b), 2)) for a, b in chunks if b - a > 0.3]


def transcribe_mms(audio: np.ndarray, lang3: str, progress=None) -> list[dict]:
    import torch
    from transformers import AutoProcessor, Wav2Vec2ForCTC

    key = ("mms",)
    if key not in _models:
        proc = AutoProcessor.from_pretrained(MMS_MODEL)
        model = Wav2Vec2ForCTC.from_pretrained(MMS_MODEL).to(_device()).eval()
        _models[key] = (proc, model, None)
    proc, model, loaded = _models[key]
    if loaded != lang3:
        try:
            proc.tokenizer.set_target_lang(lang3)
            model.load_adapter(lang3)
        except Exception as e:
            raise RuntimeError(
                f"حزمة اللغة '{lang3}' غير مثبتة لنموذج MMS. ثبّتها مرة وحدة (تحتاج إنترنت):\n"
                f"  ./install.sh --add-mms {lang3}"
            ) from e
        _models[key] = (proc, model, lang3)

    chunks = _speech_chunks(audio)
    segments = []
    for i, (st, en) in enumerate(chunks):
        piece = slice_audio(audio, st, en)
        inputs = proc(piece, sampling_rate=SR, return_tensors="pt").to(model.device)
        with torch.no_grad():
            logits = model(**inputs).logits
        text = proc.decode(torch.argmax(logits, dim=-1)[0]).strip()
        if text:
            segments.append({"start": st, "end": en, "text": text, "lang": lang3, "lang_prob": None})
        if progress:
            progress((i + 1) / max(len(chunks), 1))
    return segments

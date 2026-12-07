"""Spoken language identification with MMS-LID (1000+ languages, offline)."""
import os

import numpy as np

from .audio import SR, duration, slice_audio

LID_MODEL = os.environ.get("MUTARJIM_LID_MODEL", "facebook/mms-lid-1024")
_m = None


def _load():
    global _m
    if _m is None:
        import torch
        from transformers import AutoFeatureExtractor, Wav2Vec2ForSequenceClassification
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        fe = AutoFeatureExtractor.from_pretrained(LID_MODEL)
        model = Wav2Vec2ForSequenceClassification.from_pretrained(LID_MODEL).to(dev).eval()
        _m = (fe, model, torch)
    return _m


def identify(audio: np.ndarray, windows: int = 5, win_len: float = 10.0) -> list[tuple[str, float]]:
    """Average language probabilities over several windows spread across the file."""
    fe, model, torch = _load()
    total = duration(audio)
    if total <= win_len:
        starts = [0.0]
    else:
        step = (total - win_len) / max(windows - 1, 1)
        starts = [i * step for i in range(windows)]
    acc = None
    used = 0
    for st in starts:
        piece = slice_audio(audio, st, st + win_len)
        if len(piece) < SR or float(np.abs(piece).mean()) < 1e-3:   # skip silence
            continue
        inputs = fe(piece, sampling_rate=SR, return_tensors="pt").to(model.device)
        with torch.no_grad():
            probs = torch.softmax(model(**inputs).logits[0], dim=-1).cpu()
        acc = probs if acc is None else acc + probs
        used += 1
    if acc is None:
        return []
    acc = acc / used
    top = torch.topk(acc, 5)
    labels = model.config.id2label
    return [(labels[int(i)], round(float(p), 3)) for p, i in zip(top.values, top.indices)]

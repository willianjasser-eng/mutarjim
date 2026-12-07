"""Tone / emotion from the voice itself (not from the words).

Primary model: emotion2vec+ large (9 classes) via FunASR.
Fallback: a 4-class wav2vec2/HuBERT classifier via transformers.
Results are indicators, not facts.
"""
import os

import numpy as np

from .audio import SR, slice_audio

LABELS_AR = {
    "neutral": "هادئ / محايد", "happy": "مرتاح / فرحان", "sad": "حزين",
    "angry": "معصّب", "fearful": "قلق / خائف", "surprised": "متفاجئ",
    "disgusted": "منزعج", "other": "أخرى", "unknown": "غير واضح",
}
COLORS = {
    "neutral": "#8d99a6", "happy": "#e0a800", "sad": "#3d6fd9", "angry": "#d63a3a",
    "fearful": "#8e44ad", "surprised": "#13a89e", "disgusted": "#6b8e23",
    "other": "#c4c4c4", "unknown": "#dedede",
}
_SHORT = {"neu": "neutral", "hap": "happy", "ang": "angry", "sad": "sad"}

_model = None


def _norm(label: str) -> str:
    label = label.split("/")[-1].strip().lower()
    label = _SHORT.get(label, label)
    return label if label in LABELS_AR else "other"


ENGINE_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "emotion_engine")


def _engine() -> str:
    try:
        return open(ENGINE_FILE).read().strip()
    except Exception:
        return "emotion2vec"


class EmotionAnalyzer:
    def __init__(self):
        self.kind = None
        try:
            if _engine() != "emotion2vec":    # FunASR crashed on this machine at install time
                raise RuntimeError("fallback")
            from funasr import AutoModel
            self.m = AutoModel(model="emotion2vec/emotion2vec_plus_large", hub="hf", disable_update=True)
            self.kind = "emotion2vec"
        except Exception:
            from transformers import pipeline
            self.m = pipeline("audio-classification", model="superb/hubert-large-superb-er")
            self.kind = "superb"

    def analyze(self, wav: np.ndarray) -> tuple[str, float, dict]:
        if len(wav) < int(0.8 * SR):
            return "unknown", 0.0, {}
        wav = wav[: 30 * SR]
        if self.kind == "emotion2vec":
            res = self.m.generate(wav, granularity="utterance", extract_embedding=False)[0]
            dist = {}
            for lab, sc in zip(res["labels"], res["scores"]):
                k = _norm(lab)
                dist[k] = dist.get(k, 0.0) + float(sc)
        else:
            res = self.m({"raw": wav, "sampling_rate": SR}, top_k=4)
            dist = {_norm(r["label"]): float(r["score"]) for r in res}
        dist.pop("unknown", None)
        if not dist:
            return "unknown", 0.0, {}
        best = max(dist, key=dist.get)
        return best, round(dist[best], 2), {k: round(v, 3) for k, v in dist.items()}


def analyze_segments(audio: np.ndarray, segments: list[dict], progress=None):
    global _model
    if _model is None:
        _model = EmotionAnalyzer()
    for i, seg in enumerate(segments):
        label, score, dist = _model.analyze(slice_audio(audio, seg["start"], seg["end"]))
        seg["emotion"], seg["emotion_score"], seg["emotions"] = label, score, dist
        if progress:
            progress((i + 1) / max(len(segments), 1))
    return segments

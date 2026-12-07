"""Who is speaking: voice embeddings (ECAPA, offline) + clustering into speakers."""
import numpy as np

from .audio import SR, slice_audio

MODEL = "speechbrain/spkrec-ecapa-voxceleb"
_enc = None


def _encoder():
    global _enc
    if _enc is None:
        import torch
        try:
            from speechbrain.inference.speaker import EncoderClassifier
        except ImportError:   # older speechbrain
            from speechbrain.pretrained import EncoderClassifier
        from huggingface_hub import snapshot_download
        path = snapshot_download(MODEL)
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        _enc = (EncoderClassifier.from_hparams(source=path, savedir=path, run_opts={"device": dev}), torch)
    return _enc


def diarize(audio: np.ndarray, segments: list[dict], max_speakers: int = 8, threshold: float = 0.72, progress=None):
    """Adds seg['speaker'] = 1..N. Short segments inherit the nearest speaker."""
    enc, torch = _encoder()
    embs, idx = [], []
    for i, s in enumerate(segments):
        piece = slice_audio(audio, s["start"], s["end"])
        if len(piece) >= int(1.0 * SR):
            with torch.no_grad():
                e = enc.encode_batch(torch.from_numpy(piece[: 20 * SR]).unsqueeze(0)).squeeze().cpu().numpy()
            embs.append(e / (np.linalg.norm(e) + 1e-9))
            idx.append(i)
        if progress:
            progress((i + 1) / len(segments) * 0.9)

    if len(embs) == 0:
        for s in segments:
            s["speaker"] = 1
        return segments
    if len(embs) == 1:
        labels = [0]
    else:
        from sklearn.cluster import AgglomerativeClustering
        X = np.stack(embs)
        cl = AgglomerativeClustering(n_clusters=None, metric="cosine", linkage="average",
                                     distance_threshold=threshold).fit(X)
        labels = list(cl.labels_)
        if len(set(labels)) > max_speakers:
            labels = list(AgglomerativeClustering(n_clusters=max_speakers, metric="cosine",
                                                  linkage="average").fit(X).labels_)

    order = {}                       # number speakers by first appearance
    for lab in labels:
        order.setdefault(lab, len(order) + 1)
    for i, lab in zip(idx, labels):
        segments[i]["speaker"] = order[lab]
    known = [i for i in range(len(segments)) if "speaker" in segments[i]]
    for i, s in enumerate(segments):
        if "speaker" not in s:
            near = min(known, key=lambda k: abs(k - i))
            s["speaker"] = segments[near]["speaker"]
    if progress:
        progress(1.0)
    return segments

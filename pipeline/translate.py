"""Offline translation between 200 languages with Meta NLLB-200."""
import re

from .langs import to_nllb

_cache = {}
CODE_RE = re.compile(r"^[a-z]{3}_[A-Z][a-z]{3}$")


class Translator:
    def __init__(self, model_name: str = "facebook/nllb-200-distilled-600M"):
        import torch
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

        self.torch = torch
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        self.tok = AutoTokenizer.from_pretrained(model_name)
        dtype = torch.float16 if self.device == "cuda" else torch.float32
        self.model = AutoModelForSeq2SeqLM.from_pretrained(model_name, torch_dtype=dtype).to(self.device).eval()
        self.codes = {t for t in self.tok.get_vocab() if CODE_RE.match(t)}

    def resolve(self, lang: str) -> str | None:
        return to_nllb(lang, self.codes)

    def _batch(self, texts: list[str], src: str, tgt: str) -> list[str]:
        self.tok.src_lang = src
        enc = self.tok(texts, return_tensors="pt", padding=True, truncation=True, max_length=400).to(self.device)
        max_new = min(512, int(enc["input_ids"].shape[1] * 2.2) + 16)
        with self.torch.no_grad():
            out = self.model.generate(
                **enc,
                forced_bos_token_id=self.tok.convert_tokens_to_ids(tgt),
                max_new_tokens=max_new, num_beams=4,
            )
        return [t.strip() for t in self.tok.batch_decode(out, skip_special_tokens=True)]

    def translate_segments(self, segments: list[dict], tgt: str, batch_size: int = 8, progress=None):
        """Fill seg['translation'] in place. Groups consecutive segments by source language."""
        tgt = self.resolve(tgt) or tgt
        groups, cur = [], []
        for seg in segments:
            src = self.resolve(seg["lang"])
            seg["nllb_src"] = src
            if cur and cur[-1]["nllb_src"] != src:
                groups.append(cur)
                cur = []
            cur.append(seg)
        if cur:
            groups.append(cur)

        done, total = 0, max(len(segments), 1)
        for group in groups:
            src = group[0]["nllb_src"]
            for i in range(0, len(group), batch_size):
                part = group[i:i + batch_size]
                if src is None:
                    for s in part:
                        s["translation"] = ""
                        s["note"] = "لغة المصدر غير مدعومة في نموذج الترجمة"
                elif src == tgt:
                    for s in part:
                        s["translation"] = s.get("clean") or s["text"]
                else:
                    for s, t in zip(part, self._batch([s.get("clean") or s["text"] for s in part], src, tgt)):
                        s["translation"] = t
                done += len(part)
                if progress:
                    progress(done / total)
        return segments


def get_translator(model_name: str) -> Translator:
    if model_name not in _cache:
        _cache[model_name] = Translator(model_name)
    return _cache[model_name]

"""Translation for Creole languages (Seychellois, Mauritian, Cape Verdean, Krio, ...)
using the open Kreyol-MT model (mBART-50 based). Offline once installed."""
import json
import os

from .langs import KREYOL_FALLBACK

MODEL = "jhu-clsp/kreyol-mt"
MAP_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "kreyol_map.json")
_m = None


def lang_map() -> dict:
    try:
        with open(MAP_FILE, encoding="utf-8") as f:
            return {**KREYOL_FALLBACK, **json.load(f)}
    except Exception:
        return dict(KREYOL_FALLBACK)


def supports(iso3: str) -> bool:
    return iso3 in lang_map()


def _load():
    global _m
    if _m is None:
        import torch
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
        dev = "cuda" if torch.cuda.is_available() else "cpu"
        tok = AutoTokenizer.from_pretrained(MODEL, do_lower_case=False, use_fast=False, keep_accents=True)
        model = AutoModelForSeq2SeqLM.from_pretrained(MODEL).to(dev).eval()
        _m = (tok, model, torch)
    return _m


def translate(texts: list[str], src3: str, tgt3: str) -> list[str]:
    """src3/tgt3 are ISO 639-3 codes present in the Kreyol-MT table."""
    tok, model, torch = _load()
    table = lang_map()
    src_tok, tgt_tok = table[src3], table[tgt3]
    out = []
    for text in texts:
        ids = tok(f"{text} </s> {src_tok}", add_special_tokens=False, return_tensors="pt").input_ids.to(model.device)
        with torch.no_grad():
            gen = model.generate(
                ids, num_beams=4, max_length=min(256, ids.shape[1] * 3 + 16), min_length=1,
                early_stopping=True, decoder_start_token_id=tok.convert_tokens_to_ids(tgt_tok),
            )
        out.append(tok.decode(gen[0], skip_special_tokens=True).strip())
    return out

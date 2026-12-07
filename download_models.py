"""One-time model download (the only step that uses the internet).

  python download_models.py                 # everything (recommended)
  python download_models.py --whisper medium --no-lid
  python download_models.py --add-mms lug,ach,crs
"""
import argparse
import ast
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(ROOT, "data")
os.makedirs(DATA, exist_ok=True)
sys.path.insert(0, ROOT)

from huggingface_hub import hf_hub_download, list_repo_files, snapshot_download  # noqa: E402

from pipeline.langs import AFRICAN_ISO3  # noqa: E402

MMS = "facebook/mms-1b-all"


def say(msg):
    print(f"\n==> {msg}", flush=True)


def whisper(size):
    say(f"Whisper ({size})")
    from faster_whisper import WhisperModel
    WhisperModel(size, device="cpu", compute_type="int8")


def weights_pattern(repo: str) -> list[str]:
    """Prefer safetensors; fall back to .bin when a repo has no safetensors on main."""
    files = list_repo_files(repo)
    return ["*.safetensors"] if any(f.endswith(".safetensors") for f in files) else ["*.bin"]


def nllb(name):
    say(f"NLLB-200 translation ({name})")
    snapshot_download(name, allow_patterns=["*.json", "*.model", "sentencepiece*"] + weights_pattern(name))


def mms(langs: list[str]):
    files = list_repo_files(MMS)
    have = {f[len("adapter."):-len(".safetensors")] for f in files if f.startswith("adapter.") and f.endswith(".safetensors")}
    wanted = sorted(set(langs) & have)
    skipped = sorted(set(langs) - have)
    say(f"MMS speech model + {len(wanted)} language packs")
    if skipped:
        print("   not available in MMS:", " ".join(skipped))
    base = ["config.json", "preprocessor_config.json", "tokenizer_config.json", "vocab.json", "special_tokens_map.json"]
    weights = "model.safetensors" if "model.safetensors" in files else "pytorch_model.bin"
    snapshot_download(MMS, allow_patterns=base + [weights] + [f"adapter.{l}.safetensors" for l in wanted])
    path = os.path.join(DATA, "mms_langs.json")
    old = set(json.load(open(path))) if os.path.exists(path) else set()
    json.dump(sorted(old | set(wanted)), open(path, "w"))


def lid(name):
    say(f"Spoken language identification ({name})")
    snapshot_download(name, allow_patterns=["*.json"] + weights_pattern(name))
    open(os.path.join(DATA, "lid_ready"), "w").write(name)


def emotion():
    """Download emotion2vec+, then test it in a separate process: FunASR can crash hard on
    some Windows setups. If it does, the app uses a smaller transformers model instead."""
    import subprocess
    say("Voice tone model (emotion2vec+)")
    engine = "superb"
    try:
        snapshot_download("emotion2vec/emotion2vec_plus_large")
        probe = ("from funasr import AutoModel;"
                 "AutoModel(model='emotion2vec/emotion2vec_plus_large', hub='hf', disable_update=True)")
        r = subprocess.run([sys.executable, "-c", probe], timeout=900)
        if r.returncode == 0:
            engine = "emotion2vec"
        else:
            print(f"   emotion2vec cannot run on this machine (exit {r.returncode}); using fallback model")
    except Exception as e:
        print("   emotion2vec failed, using fallback model:", e)
    if engine == "superb":
        snapshot_download("superb/hubert-large-superb-er")
    open(os.path.join(DATA, "emotion_engine"), "w").write(engine)


def speakers():
    say("Speaker recognition (ECAPA)")
    snapshot_download("speechbrain/spkrec-ecapa-voxceleb")


def kreyol():
    say("Creole translation (Kreyol-MT: Seychellois, Mauritian, Krio, ...)")
    repo = "jhu-clsp/kreyol-mt"
    snapshot_download(repo, allow_patterns=["*.json", "*.model", "*.safetensors", "*.bin", "sentencepiece*"])
    try:   # read the language-token table from the model card
        text = open(hf_hub_download(repo, "README.md"), encoding="utf-8").read()
        m = re.search(r"dictmap\s*=\s*(\{.*?\})", text, re.S)
        table = ast.literal_eval(m.group(1)) if m else {}
        if table:
            json.dump(table, open(os.path.join(DATA, "kreyol_map.json"), "w"), indent=1)
            print(f"   {len(table)} languages mapped")
    except Exception as e:
        print("   could not read language table, using built-in subset:", e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--whisper", default="large-v3")
    ap.add_argument("--nllb", default="facebook/nllb-200-distilled-600M")
    ap.add_argument("--lid", default="facebook/mms-lid-1024")
    ap.add_argument("--no-lid", action="store_true")
    ap.add_argument("--no-mms", action="store_true")
    ap.add_argument("--mms-all", action="store_true", help="all 1100+ MMS languages (~10 GB more)")
    ap.add_argument("--add-mms", default="", help="comma separated ISO 639-3 codes, e.g. lug,crs")
    ap.add_argument("--only", default="", help="re-run single steps, e.g. nllb,lid")
    a = ap.parse_args()

    if a.only:
        steps = {"nllb": lambda: nllb(a.nllb), "lid": lambda: lid(a.lid), "emotion": emotion,
                 "speakers": speakers, "kreyol": kreyol, "emotion_": emotion, "whisper": lambda: whisper(a.whisper)}
        for name in a.only.split(","):
            steps[name.strip()]()
        return
    if a.add_mms:
        mms([c.strip() for c in a.add_mms.split(",") if c.strip()])
        return
    whisper(a.whisper)
    if a.whisper != "medium":
        whisper("medium")          # for the "balanced" quality option
    whisper("small")               # for the "fast" quality option
    nllb(a.nllb)
    if not a.no_mms:
        if a.mms_all:
            files = list_repo_files(MMS)
            mms([f[8:-12] for f in files if f.startswith("adapter.") and f.endswith(".safetensors")])
        else:
            mms(AFRICAN_ISO3)
    if not a.no_lid:
        lid(a.lid)
    emotion()
    speakers()
    kreyol()
    say("Done. Models are stored locally; the app now runs fully offline.")


if __name__ == "__main__":
    main()

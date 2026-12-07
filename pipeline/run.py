"""Full pipeline: media -> language -> text -> translation -> tone -> report."""
import json
import os
import time

from . import asr, emotion, kreyol, llm, report
from .audio import duration, load_audio
from .langs import (ARABIC_DIALECT_NLLB, ISO3_TO_WHISPER, WHISPER_STRONG, WHISPER_TO_ISO3,
                    lang_name)

DATA = os.path.join(os.path.dirname(__file__), "..", "data")
NLLB_TO_KREYOL = {"arb": "ara", "eng": "eng", "fra": "fra", "por": "por", "spa": "spa", "deu": "deu", "zho": "zho"}


def _mms_langs() -> set:
    try:
        with open(os.path.join(DATA, "mms_langs.json"), encoding="utf-8") as f:
            return set(json.load(f))
    except Exception:
        return set()


def _lid_installed() -> bool:
    return os.path.exists(os.path.join(DATA, "lid_ready"))


def choose_engine(audio, source: str, notes: list) -> tuple[str, str | None, dict]:
    """Returns (engine, language, info). engine is 'whisper' or 'mms'."""
    mms = _mms_langs()
    info = {"lid": []}
    if source and source != "auto":
        w = source if source in WHISPER_TO_ISO3 else ISO3_TO_WHISPER.get(source)
        if w in WHISPER_STRONG:
            return "whisper", w, info
        iso3 = WHISPER_TO_ISO3.get(source, source)
        if iso3 in mms:
            return "mms", iso3, info
        notes.append(f"حزمة صوت لغة '{source}' غير مثبتة، استُخدم التعرف العام بدلها.")
        return "whisper", w, info

    if not _lid_installed():
        return "whisper", None, info
    try:
        from .lid import identify
        info["lid"] = identify(audio)
    except Exception as e:
        notes.append(f"تعذّر التعرف على اللغة بنموذج MMS-LID: {e}")
        return "whisper", None, info
    if not info["lid"]:
        return "whisper", None, info
    top, prob = info["lid"][0]
    if top in ARABIC_DIALECT_NLLB:
        info["dialect"] = top
    w = ISO3_TO_WHISPER.get(top)
    if w in WHISPER_STRONG:
        return "whisper", None, info          # let Whisper follow language switches itself
    if top in mms:
        return "mms", top, info
    if w:
        return "whisper", w, info
    notes.append(f"اللغة المكتشفة ({top}) بدون حزمة صوت مثبتة، استُخدم التعرف العام.")
    return "whisper", None, info


def translate(segments, target: str, nllb_model: str, notes: list, dialect: str | None, progress):
    from .translate import get_translator
    tr = get_translator(nllb_model)
    tgt = tr.resolve(target) or target
    if dialect:
        for s in segments:
            if s["lang"] == "ar":
                s["lang"] = ARABIC_DIALECT_NLLB[dialect]

    nllb_part, kreyol_part, missing = [], [], []
    for s in segments:
        iso3 = WHISPER_TO_ISO3.get(s["lang"], s["lang"])
        if tr.resolve(s["lang"]):
            nllb_part.append(s)
        elif kreyol.supports(iso3):
            kreyol_part.append(s)
        else:
            s["translation"] = ""
            missing.append(s["lang"])

    tr.translate_segments(nllb_part, tgt, progress=lambda f: progress(f * 0.8))

    if kreyol_part:
        t3 = NLLB_TO_KREYOL.get(tgt[:3])
        by_lang = {}
        for s in kreyol_part:
            by_lang.setdefault(WHISPER_TO_ISO3.get(s["lang"], s["lang"]), []).append(s)
        for src3, segs in by_lang.items():
            texts = [s["text"] for s in segs]
            if t3 and kreyol.supports(t3):
                outs = kreyol.translate(texts, src3, t3)
            else:   # pivot through English
                eng = kreyol.translate(texts, src3, "eng")
                outs = [tr._batch([e], "eng_Latn", tgt)[0] if e else "" for e in eng]
            for s, o in zip(segs, outs):
                s["translation"] = o
                s["engine_tr"] = "kreyol-mt"
        notes.append("الجمل الكريولية تُرجمت بنموذج Kreyol-MT، ودقته أقل من اللغات الكبيرة.")
    if missing:
        names = "، ".join(sorted({lang_name(m) for m in missing}))
        notes.append(f"لا يوجد نموذج ترجمة أوفلاين لـ: {names}. يظهر النص الأصلي فقط لهذه الجمل.")
    progress(1.0)


def process(media_path: str, opts: dict, out_dir: str, on_progress=lambda stage, frac: None) -> dict:
    t0 = time.time()
    notes: list[str] = []

    on_progress("decode", 0.0)
    audio = load_audio(media_path)
    total = duration(audio)
    if total < 0.5:
        raise RuntimeError("الملف ما فيه صوت واضح.")
    on_progress("decode", 1.0)

    on_progress("lid", 0.0)
    engine, lang, info = choose_engine(audio, opts.get("source", "auto"), notes)
    on_progress("lid", 1.0)

    on_progress("asr", 0.0)
    prog = lambda f: on_progress("asr", f)
    if engine == "mms":
        try:
            segments = asr.transcribe_mms(audio, lang, progress=prog)
            main_lang, main_prob = lang, (info["lid"][0][1] if info["lid"] else None)
        except RuntimeError as e:
            notes.append(str(e))
            engine = "whisper"
    if engine == "whisper":
        segments, main_lang, main_prob = asr.transcribe_whisper(
            audio, opts.get("whisper", "large-v3"), language=lang if lang in WHISPER_TO_ISO3 else None, progress=prog)
    if not segments:
        raise RuntimeError("ما انكتب أي كلام. تأكد إن المقطع فيه كلام مسموع.")

    if opts.get("speakers", True):
        on_progress("speakers", 0.0)
        try:
            from .speakers import diarize
            diarize(audio, segments, progress=lambda f: on_progress("speakers", f))
        except Exception as e:
            notes.append(f"تعذّر تمييز المتحدثين: {e}")

    if opts.get("normalize", True) and llm.available():
        on_progress("normalize", 0.0)
        try:
            n = llm.normalize(segments, WHISPER_STRONG, progress=lambda f: on_progress("normalize", f))
            if n:
                notes.append(f"أُعيدت صياغة {n} جملة لصيغة سليمة قبل الترجمة. النص الأصلي محفوظ كما قيل.")
        except Exception as e:
            notes.append(f"تعذّر تصحيح الكلام المكسر: {e}")

    on_progress("translate", 0.0)
    target = opts.get("target", "arb_Arab")
    try:
        translate(segments, target, opts.get("nllb", "facebook/nllb-200-distilled-600M"),
                  notes, info.get("dialect"), lambda f: on_progress("translate", f))
    except Exception as e:
        notes.append(f"تعذّرت الترجمة: {e}")

    if opts.get("emotion", True):
        on_progress("emotion", 0.0)
        try:
            emotion.analyze_segments(audio, segments, progress=lambda f: on_progress("emotion", f))
        except Exception as e:
            notes.append(f"تعذّر تحليل النبرة: {e}")
    for s in segments:
        s["emotion_ar"] = emotion.LABELS_AR.get(s.get("emotion") or "", "")

    stats = report.stats(segments, total)
    summary = ""
    if opts.get("report", True):
        on_progress("report", 0.0)
        if llm.available():
            try:
                summary = llm.write_report(segments, report.stats_text(stats), report.langs_text(stats),
                                           opts.get("kind", "edu"))
            except Exception as e:
                notes.append(f"تعذّر إنشاء التقرير العام: {e}")
        else:
            notes.append(f"نموذج التقرير ({llm.MODEL}) غير شغال. شغّل Ollama ليظهر التقرير العام.")
        on_progress("report", 1.0)

    result = {
        "file": opts.get("display_name", os.path.basename(media_path)),
        "duration": round(total, 2), "engine": engine,
        "main_lang": main_lang, "main_lang_name": lang_name(main_lang),
        "main_lang_prob": round(main_prob, 2) if main_prob else None,
        "lid": info["lid"], "dialect": info.get("dialect"), "target": target, "kind": opts.get("kind", "edu"),
        "segments": segments, "stats": stats, "summary": summary, "notes": notes,
        "elapsed": round(time.time() - t0, 1), "created": int(time.time()),
    }
    report.write_outputs(result, out_dir)
    return result

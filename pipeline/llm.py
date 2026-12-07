"""General report written by a local model running in Ollama (127.0.0.1 only).
The report adapts to the kind of clip: lesson, comedy sketch, series/film scene, or general."""
import json
import os
import urllib.request

OLLAMA = os.environ.get("MUTARJIM_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
MODEL = os.environ.get("MUTARJIM_LLM", "qwen2.5:7b")
CHUNK = 9000

SYSTEM = (
    "أنت مساعد يشرح المقاطع المترجمة لشخص لا يعرف لغتها الأصلية. تكتب بالعربية المبسطة وبشكل منظم. "
    "اعتمد فقط على النص والمؤشرات المعطاة، ولا تخترع أحداثاً أو معلومات. إذا لم تكن متأكداً فقل ذلك. "
    "مؤشرات النبرة تقديرية من الصوت وقد تخطئ، فاذكرها بحذر. "
    "لا تقدم أي تشخيص نفسي أو طبي، ولا تحكم على صدق المتحدثين أو نواياهم."
)

COMMON_END = """## العامية والتعابير
نقاط: كل كلمة أو تعبير عامي أو مصطلح لا يُفهم حرفياً من النص الأصلي، ومعناه الحقيقي. إذا لم يوجد اكتب: لا يوجد.
## ملاحظات على جودة الفهم
أي جمل يبدو أن تحويلها أو ترجمتها غير دقيق."""

SECTIONS = {
    "edu": """## الخلاصة
فقرة من 3 إلى 5 جمل.
## المواضيع الرئيسية
نقاط مختصرة.
## أهم النقاط التعليمية
نقاط، مع التوقيت بين قوسين.
## أسلوب المتحدث ونبرته
وصف عام مبني على المؤشرات والكلام، مع ذكر أنها تقديرية.
## لحظات لافتة
نقاط بالتوقيت.
""",
    "comedy": """## فكرة السكتش
فقرة قصيرة: الموقف، ومن الأطراف، وكيف يتطور.
## شرح النكت
لكل نكتة أو لحظة مضحكة: التوقيت بين قوسين، وماذا قيل، ولماذا هي مضحكة (تلاعب بالألفاظ، مفارقة، مرجع ثقافي، مبالغة...). إذا كانت النكتة تعتمد على كلمة في اللغة الأصلية لا تُترجم، اشرح الكلمة ومعناها المزدوج.
## المراجع الثقافية
أي إشارة لعادات أو أشخاص أو أحداث أو أماكن يحتاج المشاهد الأجنبي أن يعرفها.
## الشخصيات ونبرتها
لكل متحدث: دوره في السكتش وأسلوبه ونبرته الغالبة (تقديرية).
""",
    "drama": """## ملخص المشهد
فقرة من 3 إلى 5 جمل: ماذا يحدث.
## الشخصيات
لكل متحدث: ما يبدو من دوره، وموقفه، ونبرته الغالبة (تقديرية).
## العلاقات والتوتر
ما العلاقة بين الشخصيات كما تظهر من الحوار، وأين يتصاعد التوتر أو يهدأ، مع التوقيت.
## لحظات مهمة
نقاط بالتوقيت: جمل مفصلية أو تحولات في المشاعر.
## ما قد يفوت المشاهد الأجنبي
تلميحات، أو معانٍ ضمنية، أو مراجع ثقافية في الحوار.
""",
    "general": """## الخلاصة
فقرة من 3 إلى 5 جمل.
## المتحدثون ونبرتهم
لكل متحدث: ما يقوله إجمالاً ونبرته الغالبة (تقديرية).
## أهم ما قيل
نقاط بالتوقيت.
## لحظات لافتة
نقاط بالتوقيت: تغير واضح في النبرة أو كلام مهم.
""",
}
KIND_AR = {"edu": "درس تعليمي", "comedy": "سكتش كوميدي", "drama": "مشهد من مسلسل أو فيلم", "general": "مقطع عام"}

REPORT_PROMPT = """هذا نص {kind} مترجم. كل سطر فيه: التوقيت، والمتحدث، ونبرة الصوت المقدرة، ثم الترجمة، وبعدها النص الأصلي بين علامتي «».

{body}

إحصاءات النبرة: {stats}
اللغات: {langs}

اكتب تقريراً بالأقسام التالية، كل قسم بعنوان يبدأ بـ ##:
{sections}{common}"""

CHUNK_PROMPT = ("لخّص هذا الجزء من {kind} في نقاط، واحتفظ بالتوقيتات، ومن قال ماذا، "
                "والنكت أو التعابير العامية أو لحظات النبرة اللافتة:\n\n{body}")


def available() -> bool:
    try:
        with urllib.request.urlopen(f"{OLLAMA}/api/tags", timeout=2) as r:
            names = [m.get("name", "") for m in json.load(r).get("models", [])]
        return any(n == MODEL or n.split(":")[0] == MODEL or n.startswith(MODEL + ":") for n in names)
    except Exception:
        return False


def _ask(prompt: str, fmt: str | None = None) -> str:
    body = {
        "model": MODEL, "system": SYSTEM, "prompt": prompt, "stream": False,
        "options": {"temperature": 0.2 if fmt else 0.3, "num_ctx": 8192},
    }
    if fmt:
        body["format"] = fmt
    payload = json.dumps(body).encode()
    req = urllib.request.Request(f"{OLLAMA}/api/generate", data=payload, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=900) as r:
        return json.load(r).get("response", "").strip()


def _fmt(t: float) -> str:
    return f"{int(t // 60):02d}:{int(t % 60):02d}"


def write_report(segments: list[dict], stats: str, langs: str, kind: str = "edu") -> str:
    kind = kind if kind in SECTIONS else "general"
    lines = []
    for s in segments:
        who = f"متحدث {s['speaker']}" if s.get("speaker") else "-"
        tr = s.get("translation") or ""
        orig = f" «{s['text']}»" if tr and tr != s["text"] else ""
        if s.get("clean"):
            orig += f" [بصياغة سليمة: {s['clean']}]"
        lines.append(f"[{_fmt(s['start'])}] [{who}] ({s.get('emotion_ar') or '-'}) {tr or s['text']}{orig}")
    body = "\n".join(lines)
    if len(body) > CHUNK:   # long file: summarise parts first, then the whole
        parts, cur = [], ""
        for ln in lines:
            if len(cur) + len(ln) > CHUNK:
                parts.append(cur)
                cur = ""
            cur += ln + "\n"
        if cur:
            parts.append(cur)
        body = "\n\n".join(f"### الجزء {i + 1}\n" + _ask(CHUNK_PROMPT.format(kind=KIND_AR[kind], body=p))
                           for i, p in enumerate(parts))
    return _ask(REPORT_PROMPT.format(kind=KIND_AR[kind], body=body, stats=stats, langs=langs,
                                     sections=SECTIONS[kind], common=COMMON_END))


NORMALIZE_PROMPT = """These are consecutive lines of transcribed speech. Speakers may use broken grammar, heavy accents,
slang, filler words or a dialect. Rewrite EACH line as one clear, grammatical sentence that keeps exactly the
same meaning, in the SAME language as the line (for Arabic dialects, write Modern Standard Arabic).
Do not add information, do not translate to another language, do not merge or split lines.
If a line is already correct, copy it unchanged.
Return ONLY a JSON array of strings with exactly {n} items, in the same order.

{lines}"""


def normalize(segments: list[dict], allowed_langs: set, batch: int = 15, progress=None) -> int:
    """Adds seg['clean'] for lines in well-known languages. Returns how many lines changed."""
    todo = [s for s in segments if s["lang"][:2] in allowed_langs or s["lang"] in allowed_langs]
    changed = 0
    for i in range(0, len(todo), batch):
        part = todo[i:i + batch]
        listing = "\n".join(f"{k + 1}. {s['text']}" for k, s in enumerate(part))
        try:
            raw = _ask(NORMALIZE_PROMPT.format(n=len(part), lines=listing), fmt="json")
            out = json.loads(raw)
            if isinstance(out, dict):          # some models wrap the list
                out = next((v for v in out.values() if isinstance(v, list)), [])
        except Exception:
            out = []
        if isinstance(out, list) and len(out) == len(part):
            for s, c in zip(part, out):
                c = str(c).strip()
                # keep only plausible rewrites: non-empty and not wildly longer than the original
                if c and len(c) <= 3 * len(s["text"]) + 40 and c != s["text"]:
                    s["clean"] = c
                    changed += 1
        if progress:
            progress(min(1.0, (i + batch) / max(len(todo), 1)))
    return changed

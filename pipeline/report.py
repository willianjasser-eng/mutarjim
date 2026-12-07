"""Statistics, subtitle files and a standalone HTML report. All text is escaped."""
import html
import json
import os
import re
import zipfile

from .emotion import COLORS, LABELS_AR
from .langs import lang_name


def stats(segments: list[dict], total: float) -> dict:
    speech = sum(s["end"] - s["start"] for s in segments) or 1e-6
    emo, langs = {}, {}
    for s in segments:
        d = s["end"] - s["start"]
        e = s.get("emotion")
        if e and e != "unknown":
            emo[e] = emo.get(e, 0) + d
        langs[s["lang"]] = langs.get(s["lang"], 0) + d
    emo_total = sum(emo.values()) or 1e-6
    spk = {}
    for s in segments:
        if s.get("speaker"):
            d = spk.setdefault(s["speaker"], {"id": s["speaker"], "time": 0.0, "emo": {}})
            d["time"] += s["end"] - s["start"]
            if s.get("emotion") and s["emotion"] != "unknown":
                d["emo"][s["emotion"]] = d["emo"].get(s["emotion"], 0) + s["end"] - s["start"]
    speakers = []
    for d in sorted(spk.values(), key=lambda d: d["id"]):
        top = max(d["emo"], key=d["emo"].get) if d["emo"] else None
        speakers.append({"id": d["id"], "pct": round(d["time"] / speech * 100, 1),
                         "tone": top, "tone_label": LABELS_AR.get(top, "") if top else ""})
    return {
        "speakers": speakers,
        "duration": round(total, 1), "speech": round(speech, 1), "segments": len(segments),
        "emotions": sorted(({"key": k, "label": LABELS_AR[k], "pct": round(v / emo_total * 100, 1)}
                            for k, v in emo.items()), key=lambda x: -x["pct"]),
        "langs": sorted(({"code": k, "name": lang_name(k), "pct": round(v / speech * 100, 1)}
                         for k, v in langs.items()), key=lambda x: -x["pct"]),
    }


def stats_text(st: dict) -> str:
    return "، ".join(f"{e['label']} {e['pct']}%" for e in st["emotions"]) or "غير متوفرة"


def langs_text(st: dict) -> str:
    return "، ".join(f"{l['name']} {l['pct']}%" for l in st["langs"])


def ts(t: float, sep: str = ",") -> str:
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d}{sep}{ms:03d}"


def clock(t: float) -> str:
    t = int(t)
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"


def srt(segments: list[dict], key: str) -> str:
    rows = [s for s in segments if s.get(key)]
    return "\n".join(f"{i}\n{ts(s['start'])} --> {ts(s['end'])}\n{s[key]}\n" for i, s in enumerate(rows, 1))


def md_to_html(md: str) -> str:
    """Tiny, safe markdown: escape first, then headings / bullets / bold."""
    out, in_list = [], False
    for raw in (md or "").splitlines():
        line = html.escape(raw.strip())
        line = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", line)
        bullet = re.match(r"^[-*•]\s+(.*)", line)
        if bullet:
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{bullet.group(1)}</li>")
            continue
        if in_list:
            out.append("</ul>")
            in_list = False
        if line.startswith("#"):
            out.append(f"<h3>{line.lstrip('#').strip()}</h3>")
        elif line:
            out.append(f"<p>{line}</p>")
    if in_list:
        out.append("</ul>")
    return "\n".join(out)


def _bars(items, label_key, color_fn):
    return "".join(
        f'<div class="row"><span>{html.escape(str(i[label_key]))}</span>'
        f'<i><b style="width:{i["pct"]}%;background:{color_fn(i)}"></b></i><em>{i["pct"]}%</em></div>'
        for i in items)


def html_report(r: dict) -> str:
    e = html.escape
    st = r["stats"]
    dur = r["duration"] or 1
    strip = "".join(
        f'<b style="right:{s["start"] / dur * 100:.3f}%;width:{max((s["end"] - s["start"]) / dur * 100, .15):.3f}%;'
        f'background:{COLORS.get(s.get("emotion") or "unknown")}" title="{e(clock(s["start"]))} {e(s.get("emotion_ar", ""))}"></b>'
        for s in r["segments"])
    rows = "".join(
        f'<tr><td class="t">{clock(s["start"])}</td><td>{s.get("speaker") or ""}</td><td dir="auto">{e(s["text"])}{('<br><small style="color:#2f6f62">' + e(s["clean"]) + '</small>') if s.get("clean") else ''}</td>'
        f'<td dir="auto">{e(s.get("translation", ""))}</td>'
        f'<td><span class="dot" style="background:{COLORS.get(s.get("emotion") or "unknown")}"></span>'
        f'{e(s.get("emotion_ar") or "-")} {int((s.get("emotion_score") or 0) * 100) or ""}</td></tr>'
        for s in r["segments"])
    notes = "".join(f"<li>{e(n)}</li>" for n in r["notes"])
    return f"""<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>تقرير: {e(r['file'])}</title><style>
body{{font:16px/1.7 "IBM Plex Sans Arabic",Tahoma,sans-serif;margin:0;background:#f6f4ef;color:#1b1d22}}
main{{max-width:1000px;margin:auto;padding:32px 20px}}h1{{font-size:30px;margin:0 0 4px}}
.meta{{color:#5b616b}}section{{background:#fff;border-radius:14px;padding:20px 24px;margin:18px 0}}
h2{{font-size:19px;margin:0 0 12px}}h3{{font-size:17px;margin:18px 0 6px}}
.strip{{position:relative;height:26px;background:#ecebe6;border-radius:6px;overflow:hidden}}
.strip b{{position:absolute;top:0;bottom:0}}.row{{display:grid;grid-template-columns:150px 1fr 56px;gap:10px;align-items:center;margin:6px 0}}
.row i{{height:10px;background:#ecebe6;border-radius:5px;overflow:hidden}}.row b{{display:block;height:100%}}
.row em{{font-style:normal;text-align:left;font-variant-numeric:tabular-nums}}
table{{width:100%;border-collapse:collapse;font-size:15px}}td,th{{padding:8px;border-bottom:1px solid #eee;vertical-align:top;text-align:start}}
.t{{white-space:nowrap;color:#5b616b;font-variant-numeric:tabular-nums}}.dot{{display:inline-block;width:9px;height:9px;border-radius:50%;margin-inline-end:6px}}
.warn{{color:#7a5a00}}</style></head><body><main>
<h1>{e(r['file'])}</h1><div class="meta">المدة {clock(r['duration'])} · اللغة الأساسية {e(r['main_lang_name'])} · {st['segments']} جملة</div>
<section><h2>النبرة عبر المقطع</h2><div class="strip">{strip}</div>
<div style="margin-top:14px">{_bars(st['emotions'], 'label', lambda i: COLORS[i['key']])}</div>
<p class="meta">مؤشرات تقديرية من الصوت، وليست تشخيصاً.</p></section>
{f'<section><h2>المتحدثون</h2>{_bars([dict(x, n="متحدث " + str(x["id"]) + (" · " + x["tone_label"] if x["tone_label"] else "")) for x in st["speakers"]], "n", lambda i: "#2f6f62")}</section>' if len(st["speakers"]) > 1 else ''}
<section><h2>اللغات</h2>{_bars(st['langs'], 'name', lambda i: '#2f6f62')}</section>
{f'<section><h2>التقرير العام</h2>{md_to_html(r["summary"])}</section>' if r['summary'] else ''}
{f'<section class="warn"><h2>ملاحظات</h2><ul>{notes}</ul></section>' if notes else ''}
<section><h2>النص الكامل</h2><table><tr><th>الوقت</th><th>المتحدث</th><th>الأصل</th><th>الترجمة</th><th>النبرة</th></tr>{rows}</table></section>
</main></body></html>"""


def _who(s: dict) -> str:
    return f" متحدث {s['speaker']}:" if s.get("speaker") else ""


def write_outputs(r: dict, out_dir: str):
    os.makedirs(out_dir, exist_ok=True)
    files = {
        "result.json": json.dumps(r, ensure_ascii=False, indent=1),
        "original.srt": srt(r["segments"], "text"),
        "translation.srt": srt(r["segments"], "translation"),
        "original.txt": "\n".join(f"[{clock(s['start'])}]{_who(s)} {s['text']}" for s in r["segments"]),
        "clean.txt": "\n".join(f"[{clock(s['start'])}]{_who(s)} {s.get('clean') or s['text']}" for s in r["segments"]),
        "translation.txt": "\n".join(f"[{clock(s['start'])}]{_who(s)} {s.get('translation', '')}" for s in r["segments"]),
        "report.html": html_report(r),
    }
    for name, content in files.items():
        with open(os.path.join(out_dir, name), "w", encoding="utf-8") as f:
            f.write(content)
    with zipfile.ZipFile(os.path.join(out_dir, "all.zip"), "w", zipfile.ZIP_DEFLATED) as z:
        for name in files:
            z.write(os.path.join(out_dir, name), name)

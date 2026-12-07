"""Mutarjim local server. Binds to 127.0.0.1 by default; no outside connections."""
import os

# Privacy: never reach the internet at runtime
os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("TRANSFORMERS_OFFLINE", "1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("DO_NOT_TRACK", "1")

import json
import queue
import re
import shutil
import threading
import time
import uuid

from fastapi import Body, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from pipeline import llm
from pipeline.langs import AFRICAN_ISO3, TARGETS, WHISPER_STRONG, lang_name
from pipeline.run import DATA, _mms_langs, process

ROOT = os.path.dirname(os.path.abspath(__file__))
JOBS = os.path.join(ROOT, "data", "jobs")
os.makedirs(JOBS, exist_ok=True)

MAX_MB = int(os.environ.get("MUTARJIM_MAX_MB", "0"))          # 0 = no limit
UPLOADS = os.path.join(ROOT, "data", "uploads")
os.makedirs(UPLOADS, exist_ok=True)
CHUNK_MAX = 64 * 1024 * 1024
DISK_MARGIN = 2 * 1024 ** 3
ALLOWED = {".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v", ".3gp", ".mp3", ".wav", ".m4a",
           ".ogg", ".oga", ".opus", ".flac", ".aac", ".wma", ".amr"}
VIDEO = {".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v", ".3gp"}
JOB_RE = re.compile(r"^[a-f0-9]{32}$")
OUTPUTS = {"report.html", "original.srt", "translation.srt", "original.txt", "translation.txt", "clean.txt",
           "result.json", "all.zip"}
STAGES = ["decode", "lid", "asr", "speakers", "normalize", "translate", "emotion", "report"]
WEIGHTS = {"decode": 3, "lid": 5, "asr": 42, "speakers": 7, "normalize": 8, "translate": 14, "emotion": 12, "report": 9}

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
work: "queue.Queue[str]" = queue.Queue()
state: dict[str, dict] = {}
lock = threading.Lock()


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self'; style-src 'self'; font-src 'self'; "
        "img-src 'self' data:; media-src 'self' blob:; connect-src 'self'; "
        "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["X-Frame-Options"] = "DENY"
    return resp


def job_dir(job_id: str) -> str:
    if not JOB_RE.match(job_id or ""):
        raise HTTPException(404)
    path = os.path.join(JOBS, job_id)
    if not os.path.isdir(path):
        raise HTTPException(404)
    return path


def save_meta(job_id: str, meta: dict):
    tmp = os.path.join(JOBS, job_id, "meta.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False)
    os.replace(tmp, os.path.join(JOBS, job_id, "meta.json"))


def load_meta(job_id: str) -> dict:
    with lock:
        if job_id in state:
            return dict(state[job_id])
    try:
        with open(os.path.join(JOBS, job_id, "meta.json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def worker():
    while True:
        job_id = work.get()
        meta = load_meta(job_id)

        def progress(stage, frac):
            before = sum(WEIGHTS[s] for s in STAGES[:STAGES.index(stage)])
            with lock:
                m = state[job_id]
                m["stage"] = stage
                m["progress"] = round(min(99.0, before + WEIGHTS[stage] * frac), 1)

        with lock:
            state[job_id] = {**meta, "status": "running", "stage": "decode", "progress": 0, "started": time.time()}
        try:
            d = os.path.join(JOBS, job_id)
            result = process(os.path.join(d, meta["input"]), meta["opts"], os.path.join(d, "out"), progress)
            final = {**state[job_id], "status": "done", "progress": 100, "stage": "done",
                     "lang": result["main_lang_name"], "duration": result["duration"]}
        except Exception as e:
            import traceback
            print(traceback.format_exc(), flush=True)
            final = {**state[job_id], "status": "error", "error": friendly_error(e)}
        with lock:
            state.pop(job_id, None)
        save_meta(job_id, final)
        work.task_done()


@app.get("/api/info")
def info():
    try:
        import torch
        gpu = torch.cuda.get_device_name(0) if torch.cuda.is_available() else None
    except Exception:
        gpu = None
    mms = sorted(_mms_langs())
    whisper_langs = sorted(WHISPER_STRONG)
    sources = [{"code": c, "name": lang_name(c)} for c in whisper_langs] + \
              [{"code": c, "name": lang_name(c)} for c in mms if c not in whisper_langs]
    return {
        "gpu": gpu, "llm": llm.available(), "llm_model": llm.MODEL,
        "lid": os.path.exists(os.path.join(DATA, "lid_ready")),
        "mms_count": len(mms), "african_mms": len([c for c in mms if c in AFRICAN_ISO3]),
        "targets": [{"code": c, "name": n} for n, c in TARGETS], "sources": sources,
        "max_mb": MAX_MB, "free_gb": round(shutil.disk_usage(UPLOADS).free / 1024 ** 3, 1), "default_quality": os.environ.get("MUTARJIM_DEFAULT_QUALITY", "best"),
        "qualities": [q for q, m in WHISPER_BY_QUALITY.items() if m in installed_whisper()] or list(WHISPER_BY_QUALITY),
    }


WHISPER_BY_QUALITY = {"best": "large-v3", "balanced": "medium", "fast": "small"}


def installed_whisper() -> list[str]:
    hub = os.path.join(os.environ.get("HF_HOME", os.path.join(ROOT, "models")), "hub")
    have = []
    for size in ("large-v3", "medium", "small"):
        snap = os.path.join(hub, f"models--Systran--faster-whisper-{size}", "snapshots")
        if os.path.isdir(snap) and any(os.path.exists(os.path.join(snap, d, "model.bin")) for d in os.listdir(snap)):
            have.append(size)
    return have


def pick_whisper(quality: str) -> str:
    """The model for the chosen quality, or the closest one that is installed."""
    want = WHISPER_BY_QUALITY.get(quality, "large-v3")
    have = installed_whisper()
    if not have or want in have:
        return want
    order = ["large-v3", "medium", "small"]
    return min(have, key=lambda m: abs(order.index(m) - order.index(want)))


def _check_opts(o: dict) -> dict:
    source, target = str(o.get("source", "auto")), str(o.get("target", "arb_Arab"))
    kind, quality = str(o.get("kind", "edu")), str(o.get("quality", "best"))
    if not re.fullmatch(r"auto|[a-z]{2,3}", source) or not re.fullmatch(r"[a-z]{3}_[A-Za-z]{4}", target):
        raise HTTPException(400, "خيارات اللغة غير صحيحة")
    if kind not in ("edu", "comedy", "drama", "general"):
        raise HTTPException(400, "نوع المقطع غير صحيح")
    whisper = pick_whisper(quality)
    return {"source": source, "target": target, "kind": kind, "whisper": whisper,
            "emotion": bool(o.get("emotion", True)), "report": bool(o.get("report", True)),
            "speakers": bool(o.get("speakers", True)), "normalize": bool(o.get("normalize", True))}


def upload_dir(uid: str) -> str:
    if not JOB_RE.match(uid or ""):
        raise HTTPException(404)
    d = os.path.join(UPLOADS, uid)
    if not os.path.isdir(d):
        raise HTTPException(404, "الرفع غير موجود أو انتهت صلاحيته")
    return d


@app.post("/api/uploads")
def start_upload(body: dict = Body(...)):
    name = os.path.basename(str(body.get("name") or "file"))[:180]
    size = int(body.get("size") or 0)
    ext = os.path.splitext(name)[1].lower()
    if ext not in ALLOWED:
        raise HTTPException(400, f"صيغة غير مدعومة: {ext or 'بدون امتداد'}")
    if size <= 0:
        raise HTTPException(400, "الملف فارغ")
    if MAX_MB and size > MAX_MB * 1024 * 1024:
        raise HTTPException(413, f"الملف أكبر من الحد المضبوط ({MAX_MB} ميجا)")
    free = shutil.disk_usage(UPLOADS).free
    if size + DISK_MARGIN > free:
        raise HTTPException(507, f"المساحة الفاضية في الجهاز ({free / 1024**3:.1f} جيجا) ما تكفي لهذا الملف "
                                 f"({size / 1024**3:.1f} جيجا). فضّ مساحة وحاول مرة ثانية.")
    uid = uuid.uuid4().hex
    d = os.path.join(UPLOADS, uid)
    os.makedirs(d)
    with open(os.path.join(d, "meta.json"), "w", encoding="utf-8") as f:
        json.dump({"name": name, "size": size, "ext": ext, "created": time.time()}, f, ensure_ascii=False)
    open(os.path.join(d, "data"), "wb").close()
    return {"upload": uid, "received": 0, "chunk": 16 * 1024 * 1024}


@app.get("/api/uploads/{uid}")
def upload_status(uid: str):
    d = upload_dir(uid)
    return {"received": os.path.getsize(os.path.join(d, "data"))}


@app.put("/api/uploads/{uid}")
async def upload_chunk(uid: str, request: Request, offset: int):
    d = upload_dir(uid)
    with open(os.path.join(d, "meta.json"), encoding="utf-8") as f:
        meta = json.load(f)
    path = os.path.join(d, "data")
    have = os.path.getsize(path)
    if offset != have:                       # client is out of step: tell it where to resume
        return JSONResponse({"received": have}, status_code=409)
    written = 0
    with open(path, "ab") as f:
        async for part in request.stream():
            written += len(part)
            if written > CHUNK_MAX or have + written > meta["size"]:
                f.truncate(have)
                raise HTTPException(400, "حجم القطعة غير صحيح")
            f.write(part)
    return {"received": have + written}


@app.post("/api/uploads/{uid}/finish")
def finish_upload(uid: str, body: dict = Body(...)):
    d = upload_dir(uid)
    with open(os.path.join(d, "meta.json"), encoding="utf-8") as f:
        meta = json.load(f)
    if os.path.getsize(os.path.join(d, "data")) != meta["size"]:
        raise HTTPException(409, "الملف ما اكتمل رفعه")
    opts = _check_opts(body)
    job_id = uuid.uuid4().hex
    jd = os.path.join(JOBS, job_id)
    os.makedirs(jd)
    os.replace(os.path.join(d, "data"), os.path.join(jd, "input" + meta["ext"]))
    shutil.rmtree(d, ignore_errors=True)
    job = {
        "id": job_id, "name": meta["name"], "input": "input" + meta["ext"], "video": meta["ext"] in VIDEO,
        "size": meta["size"], "created": time.time(), "status": "queued", "progress": 0, "stage": "queued",
        "opts": {**opts, "display_name": meta["name"]},
    }
    save_meta(job_id, job)
    work.put(job_id)
    return {"id": job_id, "name": meta["name"]}


@app.delete("/api/uploads/{uid}")
def cancel_upload(uid: str):
    shutil.rmtree(upload_dir(uid), ignore_errors=True)
    return {"ok": True}


@app.get("/api/jobs")
def list_jobs():
    out = []
    for jid in os.listdir(JOBS):
        if JOB_RE.match(jid):
            m = load_meta(jid)
            if m:
                out.append({k: m.get(k) for k in ("id", "name", "status", "progress", "stage", "created",
                                                   "lang", "duration", "error", "video")})
    return sorted(out, key=lambda m: -(m["created"] or 0))


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    d = job_dir(job_id)
    m = load_meta(job_id)
    resp = {k: m.get(k) for k in ("id", "name", "status", "progress", "stage", "error", "video", "created")}
    if m.get("status") == "done":
        with open(os.path.join(d, "out", "result.json"), encoding="utf-8") as f:
            resp["result"] = json.load(f)
    return JSONResponse(resp)


@app.get("/api/jobs/{job_id}/media")
def media(job_id: str):
    d = job_dir(job_id)
    m = load_meta(job_id)
    return FileResponse(os.path.join(d, m["input"]))


@app.get("/api/jobs/{job_id}/file/{name}")
def output(job_id: str, name: str):
    if name not in OUTPUTS:
        raise HTTPException(404)
    path = os.path.join(job_dir(job_id), "out", name)
    if not os.path.exists(path):
        raise HTTPException(404)
    base = re.sub(r"[^\w\-. ]+", "_", os.path.splitext(load_meta(job_id).get("name", "file"))[0])[:80] or "file"
    return FileResponse(path, filename=f"{base} - {name}")


@app.post("/api/jobs/{job_id}/retry")
def retry_job(job_id: str):
    job_dir(job_id)
    m = load_meta(job_id)
    if m.get("status") not in ("error", "done"):
        raise HTTPException(409, "الملف قيد المعالجة")
    opts = m.get("opts", {})
    quality = {v: k for k, v in WHISPER_BY_QUALITY.items()}.get(opts.get("whisper"), "best")
    opts["whisper"] = pick_whisper(quality)
    m.update({"opts": opts, "status": "queued", "progress": 0, "stage": "queued", "error": None})
    save_meta(job_id, m)
    work.put(job_id)
    return {"ok": True}


def friendly_error(e: Exception) -> str:
    msg = str(e)
    if "outgoing traffic has been disabled" in msg or "cached snapshot" in msg:
        return ("أحد النماذج المطلوبة غير مثبت على هذا الجهاز، والتطبيق ما يتصل بالإنترنت. "
                "جرّب جودة أقل، أو أعد تشغيل ملف التثبيت لتنزيل النماذج الناقصة.\n\nالتفاصيل: " + msg[:300])
    if "out of memory" in msg.lower() or isinstance(e, MemoryError):
        return "الذاكرة ما كفت لمعالجة هذا الملف. اقفل البرامج الثانية أو اختر جودة أسرع.\n\nالتفاصيل: " + msg[:300]
    return msg[:600]


@app.delete("/api/jobs/{job_id}")
def delete_job(job_id: str):
    d = job_dir(job_id)
    if load_meta(job_id).get("status") in ("running",):
        raise HTTPException(409, "الملف قيد المعالجة")
    shutil.rmtree(d, ignore_errors=True)
    return {"ok": True}


@app.on_event("startup")
def startup():
    for jid in os.listdir(JOBS):   # resume anything left unfinished
        if JOB_RE.match(jid):
            m = load_meta(jid)
            if m.get("status") in ("queued", "running"):
                save_meta(jid, {**m, "status": "queued", "progress": 0})
                work.put(jid)
    for uid in os.listdir(UPLOADS):   # drop unfinished uploads older than 3 days
        p = os.path.join(UPLOADS, uid)
        stamp = os.path.join(p, "data") if os.path.exists(os.path.join(p, "data")) else p
        if os.path.isdir(p) and time.time() - os.path.getmtime(stamp) > 3 * 86400:
            shutil.rmtree(p, ignore_errors=True)
    threading.Thread(target=worker, daemon=True).start()


app.mount("/", StaticFiles(directory=os.path.join(ROOT, "web"), html=True), name="web")

if __name__ == "__main__":
    import uvicorn
    host = os.environ.get("MUTARJIM_HOST", "127.0.0.1")
    port = int(os.environ.get("MUTARJIM_PORT", "7860"))
    print(f"\n  مترجم يعمل على: http://{'localhost' if host == '127.0.0.1' else host}:{port}\n")
    uvicorn.run(app, host=host, port=port, log_level="warning")

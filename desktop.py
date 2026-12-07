"""Mutarjim desktop app: runs the local engine and shows it in its own window.

Windows / Linux / macOS. Started from the desktop shortcut (pythonw desktop.py).
"""
import os
import socket
import sys
import threading
import time
import urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
os.chdir(ROOT)
sys.path.insert(0, ROOT)


def load_env():
    path = os.path.join(ROOT, ".env")
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.strip().split("=", 1)
                os.environ.setdefault(k, v)
    os.environ.setdefault("HF_HOME", os.path.join(ROOT, "models"))
    for k in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_HUB_DISABLE_TELEMETRY", "DO_NOT_TRACK",
              "HF_HUB_DISABLE_SYMLINKS_WARNING"):
        os.environ.setdefault(k, "1")
    bin_dir = os.path.join(ROOT, "bin")       # bundled ffmpeg, if present
    if os.path.isdir(bin_dir):
        os.environ["PATH"] = bin_dir + os.pathsep + os.environ.get("PATH", "")


def log_to_file():
    """pythonw has no console: keep errors in data/app.log."""
    os.makedirs(os.path.join(ROOT, "data"), exist_ok=True)
    f = open(os.path.join(ROOT, "data", "app.log"), "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = f


def log(msg: str):
    print(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}", flush=True)


SPLASH = """<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><style>
body{margin:0;height:100vh;display:grid;place-items:center;background:#0e5a52;color:#fff;
font:18px/1.6 "Segoe UI",Tahoma,sans-serif;text-align:center}
.s{width:46px;height:46px;border:4px solid rgba(255,255,255,.25);border-top-color:#f2a516;border-radius:50%;
margin:0 auto 18px;animation:r 1s linear infinite}@keyframes r{to{transform:rotate(360deg)}}
small{opacity:.75;font-size:14px}</style></head><body><div><div class="s"></div>
<div>جاري تشغيل مترجم…</div><small>أول تشغيل ممكن ياخذ دقيقة أو دقيقتين</small></div></body></html>"""

ERROR = """<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8"><style>
body{margin:0;height:100vh;display:grid;place-items:center;background:#1b1d22;color:#fff;
font:17px/1.7 "Segoe UI",Tahoma,sans-serif;text-align:center;padding:24px}</style></head><body><div>
<h2>تعذّر تشغيل مترجم</h2><p>التفاصيل محفوظة في الملف: D:\\Mutarjim\\data\\app.log</p></div></body></html>"""


def alive(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/info", timeout=1.5):
            return True
    except Exception:
        return False


def port_free(port: int) -> bool:
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def start_engine(port: int):
    log("importing server")
    import uvicorn
    import server
    log("server imported; starting engine")

    class Engine(uvicorn.Server):
        def install_signal_handlers(self):   # running in a thread
            pass

    cfg = uvicorn.Config(server.app, host="127.0.0.1", port=port, log_level="warning")
    threading.Thread(target=Engine(cfg).run, daemon=True).start()
    deadline = time.time() + 600
    while time.time() < deadline:
        if alive(port):
            return
        time.sleep(0.5)
    raise RuntimeError("engine did not start within 10 minutes")


def main():
    load_env()
    if "--log" in sys.argv or sys.executable.lower().endswith("pythonw.exe") or not sys.stdout:
        log_to_file()
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Mutarjim.App")
        except Exception:
            pass

    log(f"starting (python {sys.version.split()[0]})")
    port = int(os.environ.get("MUTARJIM_PORT", "7860"))

    def boot(window=None):
        nonlocal port
        try:
            if alive(port):
                log(f"engine already running on {port}")
            else:
                if not port_free(port):
                    port = 7861
                start_engine(port)
                log(f"engine ready on {port}")
            url = f"http://127.0.0.1:{port}/"
            if window is not None:
                window.load_url(url)
            return url
        except Exception:
            import traceback
            log("boot failed:\n" + traceback.format_exc())
            if window is not None:
                window.load_html(ERROR)
            raise

    try:
        import webview
    except Exception as e:                   # no native window toolkit: use the browser
        log(f"pywebview unavailable ({e}); opening browser")
        import webbrowser
        webbrowser.open(boot())
        while True:
            time.sleep(3600)

    try:
        webview.settings["ALLOW_DOWNLOADS"] = True
    except Exception:
        pass
    window = webview.create_window("مترجم", html=SPLASH, width=1320, height=880, min_size=(900, 620),
                                   text_select=True, background_color="#0e5a52")
    log("window created")
    try:
        webview.start(boot, window, private_mode=False, storage_path=os.path.join(ROOT, "data", "webview"))
    except TypeError:                        # older pywebview
        webview.start(boot, window)
    log("window closed")


if __name__ == "__main__":
    main()

"""Local HTTP service used by the Emby and Jellyfin plugins.

GET  /         -> small status page for people
GET  /health   -> the same facts as JSON
POST /analyze  {"path": "...", "force": false, "intros": true, "credits": true}  -> same JSON as skipmark.py --json
POST /stop     -> the engine ends itself

Listens on 127.0.0.1 only. Docker Desktop containers reach it as host.docker.internal.
"""
import argparse
import ctypes
import html
import json
import os
import signal
import socket
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import media
import plex_credits
from skipmark import VERSION, VIDEO, analyze

HOME = os.path.dirname(os.path.abspath(__file__))
HOSTS = {"127.0.0.1", "localhost", "host.docker.internal"}
LOG_LIMIT = 1 << 20
FOLDERS = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/.cache"), "skipmark", "folders.txt")
PROBLEMS = {"missing": "ffmpeg was not found: install it (or Emby or Jellyfin) and start the engine again",
            "no chromaprint": "this ffmpeg was built without chromaprint: end credits work, intros cannot be found"}
PROBLEMS_AR = {"missing": "ما لقينا ffmpeg. ركّبه وشغّل المحرك من جديد",
               "no chromaprint": "نسخة ffmpeg هذي ما تدعم كشف المقدمات. النهايات تشتغل عادي"}

PAGE = """<!doctype html>
<html lang="ar" dir="rtl"><meta charset="utf-8"><meta http-equiv="refresh" content="10">
<meta name="viewport" content="width=device-width"><title>SkipMark</title>
<style>
body{margin:0;min-height:100vh;display:grid;place-items:center;background:#17131f;color:#f3ece2;font:17px/1.7 "Segoe UI",Tahoma,sans-serif}
main{width:min(560px,88vw)}
h1{margin:0;font-size:40px;line-height:1.2;color:#e8b45a}
.on{margin:4px 0 28px;font-size:20px}
.on::before{content:"";display:inline-block;width:11px;height:11px;margin-inline-end:10px;border-radius:50%%;background:#5fc98b}
dl{margin:0;display:grid;grid-template-columns:auto 1fr;gap:0 28px}
dt,dd{margin:0;padding:11px 0;border-top:1px solid #372f45}
dt{color:#b3a8bd}
dd{overflow-wrap:anywhere}
</style>
<main><h1>SkipMark</h1><p class="on">المحرك شغّال</p><dl>%s</dl></main></html>"""


def local_path(path, maps):
    """Translate a path seen by the media server into a path on this computer."""
    for src, dst in sorted(maps, key=lambda m: -len(m[0].rstrip("/\\"))):      # /media/films before /media
        root = src.rstrip("/\\")
        if path == root or path.startswith((root + "/", root + "\\")):
            return dst.rstrip("/\\") + path[len(root):]
    return path


def mapping(text):
    src, sep, dst = text.partition("=")
    if not (src and sep and dst):
        raise argparse.ArgumentTypeError("use SERVER_PATH=LOCAL_PATH")
    return src, dst


def folders():
    """SERVER_PATH=LOCAL_PATH lines of folders.txt. Read for every request, so a change needs no restart."""
    try:
        with open(FOLDERS, encoding="utf-8-sig") as f:
            parts = [line.strip().partition("=") for line in f if not line.lstrip().startswith("#")]
    except (OSError, UnicodeDecodeError):
        return []
    return [(src.strip(), dst.strip()) for src, _, dst in parts if src.strip() and dst.strip()]


def clock(seconds):
    s = int(seconds)
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


class Handler(BaseHTTPRequestHandler):
    timeout = 30                              # seconds for a caller to finish its request
    maps = []
    refine = False
    problem = None                            # see media.ffmpeg_problem()
    done = 0
    last = None                               # (file name, credits start or None)

    def reply(self, code, body, kind="application/json"):
        data = (body if isinstance(body, str) else json.dumps(body, ensure_ascii=False)).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def allowed(self):
        """Refuse web pages: no browser Origin, and only known host names (DNS rebinding)."""
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0].lower()
        if self.headers.get("Origin") or host not in HOSTS:
            self.reply(403, {"error": "forbidden"})
            return False
        return True

    def status_page(self):
        rows = [("كشف الكتابة على", str(plex_credits.DEVICE)),
                ("علامة النهاية", "أول ما تخلص القصة" if self.refine else "نفس توقيت Plex"),
                ("طلبات من وقت التشغيل", str(Handler.done))]
        if self.problem:
            rows.insert(0, ("مشكلة", PROBLEMS_AR[self.problem]))
        if Handler.last:
            name, start = Handler.last
            rows.append(("آخر ملف", name))
            rows.append(("بداية التتر فيه", "ما لقى تتر" if start is None else clock(start)))
        return PAGE % "".join(f'<dt>{k}</dt><dd><bdi>{html.escape(v)}</bdi></dd>' for k, v in rows)

    def do_GET(self):
        if self.allowed():
            if self.path == "/health":
                self.reply(200, {"ok": True, "version": VERSION, "device": plex_credits.DEVICE, "refine": self.refine,
                                 "problem": self.problem and PROBLEMS[self.problem], "problem_ar": self.problem and PROBLEMS_AR[self.problem], "blocked": self.problem == "missing",
                                 "pid": os.getpid(), "home": HOME})
            elif self.path == "/":
                self.reply(200, self.status_page(), "text/html")
            else:
                self.reply(404, {"error": "not found"})

    def do_POST(self):
        if not self.allowed():
            return
        if self.path == "/stop":
            self.reply(200, {"ok": True})
            threading.Timer(0.2, os._exit, (0,)).start()
            return None
        if self.path != "/analyze":
            return self.reply(404, {"error": "not found"})
        try:
            size = int(self.headers.get("Content-Length") or 0)
            if not 0 < size <= 65536:
                return self.reply(400, {"error": "bad request size"})
            req = json.loads(self.rfile.read(size).decode("utf-8"))
            path = local_path(req["path"], self.maps + folders())
            intros, credits = req.get("intros") is not False, req.get("credits") is not False
            if not (intros or credits):
                return self.reply(400, {"error": "nothing asked for"})
            if os.path.splitext(path)[1].lower() not in VIDEO:
                return self.reply(415, {"error": "not a video file"})
            if not os.path.isfile(path):
                return self.reply(404, {"error": "file not found on the engine's computer. Media server in Docker? Write its folders in " + FOLDERS + ", for example /media=H:/series", "path": path})
        except (KeyError, TypeError, AttributeError, ValueError) as exc:
            return self.reply(400, {"error": f"bad request: {exc}"})
        if self.problem == "missing":
            return self.reply(503, {"error": PROBLEMS["missing"]})
        try:
            found = analyze(path, bool(req.get("force")), refine=self.refine, intros=intros, credits=credits)
            Handler.done += 1
            for note in found["notes"]:
                print(f"note: {os.path.basename(path)}: {note}", file=sys.stderr, flush=True)
            Handler.last = os.path.basename(path), found["credits"] and found["credits"]["start"]
            self.reply(200, found)
        except (BrokenPipeError, ConnectionResetError):
            pass                              # client gave up; the result is cached for its next try
        except Exception as exc:
            traceback.print_exc()
            self.reply(500, {"error": str(exc)[:300]})

    def log_message(self, fmt, *args):
        print(self.log_date_time_string(), fmt % args, file=sys.stderr, flush=True)


class Server(ThreadingHTTPServer):
    # On Windows "reuse" would let a second engine take the same port next to a running one.
    allow_reuse_address = os.name != "nt"


def running(port):
    """/health of the engine that already answers on this port, or None."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=5) as r:
            answer = json.load(r)
    except (OSError, ValueError):
        return None
    return answer if isinstance(answer, dict) and answer.get("ok") else None      # some other program may live on this port


def program_of(pid):
    """Full path of the program behind a process number, or None."""
    if os.name != "nt":
        try:
            return os.readlink(f"/proc/{pid}/exe")
        except OSError:
            return None
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = ctypes.c_void_p
    k.QueryFullProcessImageNameW.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_wchar_p, ctypes.POINTER(ctypes.c_ulong)]
    k.CloseHandle.argtypes = [ctypes.c_void_p]
    h = k.OpenProcess(0x1000, False, int(pid))             # only the right to ask for its name
    if not h:
        return None
    try:
        name, size = ctypes.create_unicode_buffer(32768), ctypes.c_ulong(32768)
        return name.value if k.QueryFullProcessImageNameW(h, 0, name, ctypes.byref(size)) else None
    finally:
        k.CloseHandle(h)


def is_engine(pid):
    """Is the program behind this number the same Python as ours? The answer on the port alone is no proof."""
    ours = {os.path.realpath(p) for p in (sys.executable, getattr(sys, "_base_executable", None)) if p}
    if os.name == "nt":                       # the hidden engine runs in pythonw.exe
        ours |= {os.path.join(os.path.dirname(p), name) for p in ours for name in ("python.exe", "pythonw.exe")}
    program = program_of(pid)
    return bool(program) and os.path.normcase(os.path.realpath(program)) in {os.path.normcase(p) for p in ours}


def listening(port):
    with socket.socket() as s:
        s.settimeout(2)
        return s.connect_ex(("127.0.0.1", port)) == 0


def stop(port):
    """Stop the engine started from this same folder. Any other copy is left alone."""
    for _ in range(3):                        # a very busy engine may need a moment to answer
        other = running(port)
        if other or not listening(port):
            break
    if not other:
        if listening(port):
            print("the program on this port does not answer like the engine, left running")
            return 1
        print("engine is not running")
        return 0
    if os.path.normcase(other.get("home") or "") != os.path.normcase(HOME):
        print("the engine on this port was started from another folder, left running")
        return 1
    try:
        urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/stop", data=b"", method="POST"), timeout=5).close()
    except urllib.error.HTTPError as exc:     # engines before 0.4.0 cannot end themselves
        if exc.code != 404 or not is_engine(other["pid"]):
            print("the process behind this port is not the engine, left running")
            return 1
        os.kill(other["pid"], signal.SIGTERM)
    except OSError:                           # gone before it could answer
        pass
    for _ in range(50):
        if not listening(port):
            print("engine stopped")
            return 0
        time.sleep(0.2)
    print("engine did not stop")
    return 1


def log_to(path):
    """Send all output to a file (the hidden engine has no window). Starts over above 1 MB."""
    path = os.path.expandvars(path)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    big = os.path.isfile(path) and os.path.getsize(path) > LOG_LIMIT
    sys.stdout = sys.stderr = open(path, "w" if big else "a", encoding="utf-8", buffering=1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--map", action="append", default=[], type=mapping, metavar="SERVER_PATH=LOCAL_PATH",
                    help="translate paths seen by a Docker media server, e.g. /media=H:/series")
    ap.add_argument("--refine", action="store_true", help="go further than Plex: move the start to the first card, use the closing music")
    ap.add_argument("--log", metavar="FILE", help="write messages to a file instead of the window")
    ap.add_argument("--stop", action="store_true", help="stop the engine that was started from this folder")
    a = ap.parse_args()
    if a.stop:
        return stop(a.port)
    if a.log:
        log_to(a.log)
    other = running(a.port)
    if other:
        if os.path.normcase(other.get("home") or "") == os.path.normcase(HOME):
            print(f"this engine already runs on port {a.port}")
            return 0
        print(f"another copy of the engine (version {other.get('version')}, folder {other.get('home') or 'unknown'}) already runs on port "
              f"{a.port}. Close it, then start this one again", flush=True)
        return 1
    Handler.maps, Handler.refine, Handler.problem = a.map, a.refine, media.ffmpeg_problem()
    if Handler.problem:
        print(PROBLEMS[Handler.problem], flush=True)
    plex_credits.net()                        # load the model now, so a missing one is reported at the start
    try:
        server = Server(("127.0.0.1", a.port), Handler)
    except OSError as exc:
        print(f"port {a.port} is used by another program: {exc}", flush=True)
        return 1
    print(f"SkipMark engine on http://127.0.0.1:{a.port}, text detection on: {plex_credits.DEVICE}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    plex_credits.leave(main())

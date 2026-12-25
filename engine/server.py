"""Local HTTP service used by the Emby and Jellyfin plugins.

GET  /health
POST /analyze  {"path": "...", "force": false}  -> same JSON as skipmark.py --json

Listens on 127.0.0.1 only. Docker Desktop containers reach it as host.docker.internal.
"""
import argparse
import json
import os
import sys
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import plex_credits
from skipmark import VERSION, VIDEO, analyze

HOSTS = {"127.0.0.1", "localhost", "host.docker.internal"}


def local_path(path, maps):
    """Translate a path seen by the media server into a path on this computer."""
    for src, dst in maps:
        root = src.rstrip("/\\")
        if path == root or path.startswith((root + "/", root + "\\")):
            return dst.rstrip("/\\") + path[len(root):]
    return path


def mapping(text):
    src, sep, dst = text.partition("=")
    if not (src and sep and dst):
        raise argparse.ArgumentTypeError("use SERVER_PATH=LOCAL_PATH")
    return src, dst


class Handler(BaseHTTPRequestHandler):
    maps = []
    refine = False

    def reply(self, code, body):
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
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

    def do_GET(self):
        if self.allowed():
            if self.path == "/health":
                self.reply(200, {"ok": True, "version": VERSION, "device": plex_credits.DEVICE})
            else:
                self.reply(404, {"error": "not found"})

    def do_POST(self):
        if not self.allowed():
            return
        if self.path != "/analyze":
            return self.reply(404, {"error": "not found"})
        try:
            size = int(self.headers.get("Content-Length") or 0)
            if not 0 < size <= 65536:
                return self.reply(400, {"error": "bad request size"})
            req = json.loads(self.rfile.read(size).decode("utf-8"))
            path = local_path(req["path"], self.maps)
            if os.path.splitext(path)[1].lower() not in VIDEO:
                return self.reply(415, {"error": "not a video file"})
            if not os.path.isfile(path):
                return self.reply(404, {"error": "file not found", "path": path})
        except (KeyError, TypeError, AttributeError, ValueError) as exc:
            return self.reply(400, {"error": f"bad request: {exc}"})
        try:
            self.reply(200, analyze(path, bool(req.get("force")), refine=self.refine))
        except (BrokenPipeError, ConnectionResetError):
            pass                              # client gave up; the result is cached for its next try
        except Exception as exc:
            traceback.print_exc()
            self.reply(500, {"error": str(exc)[:300]})

    def log_message(self, fmt, *args):
        print(self.log_date_time_string(), fmt % args, file=sys.stderr, flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--map", action="append", default=[], type=mapping, metavar="SERVER_PATH=LOCAL_PATH",
                    help="translate paths seen by a Docker media server, e.g. /media=H:/series")
    ap.add_argument("--refine", action="store_true", help="go further than Plex: move the start to the first card, use the closing music")
    a = ap.parse_args()
    Handler.maps, Handler.refine = a.map, a.refine
    plex_credits.net()                        # load the model now, so a missing one is reported at the start
    print(f"SkipMark engine on http://127.0.0.1:{a.port}, text detection on: {plex_credits.DEVICE}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", a.port), Handler).serve_forever()

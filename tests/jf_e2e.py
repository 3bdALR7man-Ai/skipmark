"""End-to-end test of the Jellyfin plugin in a throwaway container (random password, media read-only).

Usage: python jf_e2e.py <demo folder from make_demo.py>   (engine running with --map "/media=<demo folder>")
"""
import json
import os
import re
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
NAME, BASE = "skipmark-jf-test", "http://127.0.0.1:8098"
MEDIA = os.path.abspath(sys.argv[1]).replace("\\", "/")
AUTH = 'MediaBrowser Client="skipmark-test", Device="test", DeviceId="skipmark-test", Version="1"'
truth = {int(re.search(r"E(\d+)", t["file"])[1]): t for t in json.load(open(os.path.join(MEDIA, "truth.json"), encoding="utf-8"))}
token = None
bad = 0


def docker(*a):
    return subprocess.run(["docker", *a], capture_output=True, text=True, encoding="utf-8", errors="replace")


def api(method, path, body=None):
    head = {"Authorization": AUTH + (f', Token="{token}"' if token else ""), "Content-Type": "application/json"}
    req = urllib.request.Request(BASE + path, method=method, headers=head,
                                 data=None if body is None else json.dumps(body).encode())
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
    return json.loads(raw) if raw[:1] in (b"{", b"[") else raw


def wait(check, seconds, what):
    end = time.time() + seconds
    while time.time() < end:
        try:
            v = check()
            if v:
                return v
        except (urllib.error.URLError, ConnectionError, TimeoutError):
            pass
        time.sleep(3)
    raise SystemExit("timeout: " + what)


docker("rm", "-f", NAME)
r = docker("create", "--name", NAME, "-p", "127.0.0.1:8098:8096", "-v", f"{MEDIA}:/media:ro", "jellyfin/jellyfin:latest")
print("create", r.returncode, r.stderr[-200:])
stage = os.path.join(HERE, "jf_stage")
os.makedirs(os.path.join(stage, "plugins", "SkipMark"), exist_ok=True)
os.makedirs(os.path.join(stage, "plugins", "configurations"), exist_ok=True)
with open(os.path.join(ROOT, "dist", "jellyfin", "SkipMark.Jellyfin.dll"), "rb") as s, \
        open(os.path.join(stage, "plugins", "SkipMark", "SkipMark.Jellyfin.dll"), "wb") as d:
    d.write(s.read())
open(os.path.join(stage, "plugins", "configurations", "SkipMark.Jellyfin.xml"), "w").write(
    '<?xml version="1.0" encoding="utf-8"?><PluginConfiguration><EngineUrl>http://host.docker.internal:8765</EngineUrl>'
    "<Intros>true</Intros><Credits>true</Credits><Movies>false</Movies></PluginConfiguration>")
print("cp", docker("cp", stage + "/.", NAME + ":/config/").stderr[-200:])
print("start", docker("start", NAME).returncode)
wait(lambda: api("GET", "/System/Info/Public").get("Version"), 180, "server start")
pw = secrets.token_urlsafe(16)
wait(lambda: api("GET", "/Startup/User") is not None, 90, "startup wizard")
api("POST", "/Startup/Configuration", {"UICulture": "en-US", "MetadataCountryCode": "US", "PreferredMetadataLanguage": "en"})
api("POST", "/Startup/User", {"Name": "test", "Password": pw})
api("POST", "/Startup/Complete")
token = api("POST", "/Users/AuthenticateByName", {"Username": "test", "Pw": pw})["AccessToken"]
if os.environ.get("SKIPMARK_DEMO_VIEWER"):      # screenshots only: a user without a password, loopback port
    v = api("POST", "/Users/New", {"Name": "viewer", "Password": ""})
    api("POST", f"/Users/{v['Id']}/Policy", {**v["Policy"], "IsAdministrator": True, "IsHidden": False})
print("plugins", [(p["Name"], p["Version"], p["Status"]) for p in api("GET", "/Plugins") if p["Name"] == "SkipMark"])
status = api("GET", "/SkipMark/Status")          # what the settings page shows about the engine
if not status.get("Ok") or not status.get("Device"):
    bad += 1
print("ok     settings page sees the engine" if not bad else f"FAILED settings page sees the engine: {status}")
wait(lambda: all(t["State"] == "Idle" for t in api("GET", "/ScheduledTasks")), 300, "startup tasks")
api("POST", "/Library/VirtualFolders?name=Shows&collectionType=tvshows&refreshLibrary=true",
    {"LibraryOptions": {"PathInfos": [{"Path": "/media"}], "EnableInternetProviders": False}})
want = sum(f.lower().endswith((".mkv", ".mp4")) for _, _, fs in os.walk(MEDIA) for f in fs)


def episodes():
    items = api("GET", "/Items?Recursive=true&IncludeItemTypes=Episode&Fields=Path,MediaSources")["Items"]
    return items if len(items) >= want and all(i.get("RunTimeTicks") for i in items) else None


time.sleep(5)
if not episodes():                              # the scan asked for above is dropped when another one is still running
    wait(lambda: all(t["State"] == "Idle" for t in api("GET", "/ScheduledTasks")), 300, "tasks idle before the scan")
    if not episodes():
        api("POST", "/Library/Refresh")
eps = wait(episodes, 300, "library scan")
print("episodes", len(eps))
wait(lambda: all(t["State"] == "Idle" for t in api("GET", "/ScheduledTasks")), 600, "tasks idle")
task = next(t for t in api("GET", "/ScheduledTasks") if "segment" in (t["Key"] + t["Name"]).lower())
print("task", task["Key"], task["Name"])
api("POST", f"/ScheduledTasks/Running/{task['Id']}")
time.sleep(5)
wait(lambda: api("GET", f"/ScheduledTasks/{task['Id']}")["State"] == "Idle", 540, "segment task")
print("result", api("GET", f"/ScheduledTasks/{task['Id']}").get("LastExecutionResult", {}).get("Status"))
for e in sorted(eps, key=lambda e: e.get("IndexNumber") or 0):
    seg = api("GET", f"/MediaSegments/{e['Id']}")["Items"]
    print(f"E{e.get('IndexNumber')} dur={e['RunTimeTicks'] / 1e7:.0f}", [(s["Type"], round(s["StartTicks"] / 1e7, 1), round(s["EndTicks"] / 1e7, 1)) for s in seg])
    want, got = truth[e["IndexNumber"]], {s["Type"]: s for s in seg}
    for name, kind, side, right in (("intro start", "Intro", "StartTicks", want["intro"][0]), ("intro end", "Intro", "EndTicks", want["intro"][1]),
                                    ("credits start", "Outro", "StartTicks", want["credits"])):
        if kind not in got or abs(got[kind][side] / 1e7 - right) > 1:
            bad += 1
            print("FAILED", name, "should be", right)
log = docker("logs", NAME)
print("\n".join([ln[:260] for ln in (log.stdout + log.stderr).splitlines() if "skipmark" in ln.lower() or "[ERR]" in ln][-15:]))
print("FAILED" if bad else "ok     every segment within one second")
sys.exit(1 if bad else 0)

"""End-to-end test of the Emby plugin in a throwaway container (media read-only, loopback port only).

Checks: engine off -> task fails visibly; dry run writes nothing; write fills markers and keeps chapters;
a second run without 'replace' changes nothing; replace leaves correct markers alone;
a broken credits marker at 0:00 is repaired and backed up.

Usage: python emby_e2e.py <demo folder from make_demo.py>   (engine running with --map "/media=<demo folder>")
"""
import json
import os
import re
import secrets
import sqlite3
import subprocess
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
NAME, BASE = "skipmark-emby-test", "http://127.0.0.1:8099/emby"
MEDIA = os.path.abspath(sys.argv[1]).replace("\\", "/")
truth = json.load(open(os.path.join(MEDIA, "truth.json"), encoding="utf-8"))
AUTH = 'Emby Client="skipmark-test", Device="test", DeviceId="skipmark-test", Version="1"'
token = None
bad = []


def check(what, ok):
    print("ok    " if ok else "FAILED", what, flush=True)
    if not ok:
        bad.append(what)


def on_time(found):
    """Every marker within one second of the time the invented season was made with."""
    right = True
    for t in truth:
        n = str(int(re.search(r"E(\d+)", t["file"])[1]))
        got = {k: s for k, s in next(v for key, v in found.items() if key.endswith("/" + n)) if k != "Chapter"}
        for name, want in (("IntroStart", t["intro"][0]), ("IntroEnd", t["intro"][1]), ("CreditsStart", t["credits"])):
            if name not in got or abs(got[name] - want) > 1:
                right = False
                print("    episode", n, name, "is", got.get(name), "should be", want)
    return right


def docker(*a):
    return subprocess.run(["docker", *a], capture_output=True, text=True, encoding="utf-8", errors="replace")


def api(method, path, body=None):
    head = {"X-Emby-Authorization": AUTH, "Content-Type": "application/json"}
    if token:
        head["X-Emby-Token"] = token
    req = urllib.request.Request(BASE + path, method=method, headers=head,
                                 data=None if body is None else json.dumps(body).encode())
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"{method} {path.split('?')[0]} -> {e.code} {e.read()[:300]}")
    return json.loads(raw) if raw[:1] in (b"{", b"[") else raw


def wait(check, seconds, what):
    end = time.time() + seconds
    while time.time() < end:
        try:
            v = check()
            if v:
                return v
        except (RuntimeError, OSError):      # still starting up
            pass
        time.sleep(3)
    raise SystemExit("timeout: " + what)


def options(**kw):
    o = {"EngineUrl": "http://host.docker.internal:8765", "WriteMarkers": False, "ReplaceExisting": False,
         "Intros": True, "Credits": True, "Movies": False, "OnlySeries": "", **kw}
    f = os.path.join(HERE, "SkipMark.json")
    json.dump(o, open(f, "w"))
    docker("exec", NAME, "mkdir", "-p", "/config/plugins/configurations")
    r = docker("cp", f, NAME + ":/config/plugins/configurations/SkipMark.json")
    if r.returncode:
        raise SystemExit("options: " + r.stderr)
    docker("restart", NAME)
    wait(lambda: api("GET", "/System/Info/Public").get("Version"), 180, "restart")


def run():
    t = next(t for t in api("GET", "/ScheduledTasks") if t.get("Key") == "SkipMarkDetect")
    before = (t.get("LastExecutionResult") or {}).get("StartTimeUtc")
    api("POST", f"/ScheduledTasks/Running/{t['Id']}")

    def done():
        x = api("GET", f"/ScheduledTasks/{t['Id']}")
        r = x.get("LastExecutionResult") or {}
        return r if x["State"] == "Idle" and r.get("StartTimeUtc") != before else None
    r = wait(done, 540, "SkipMark task")
    return r["Status"], (r.get("ErrorMessage") or "")[:140]


def markers():
    out = {}
    for i in api("GET", f"/Users/{uid}/Items?Recursive=true&IncludeItemTypes=Episode&Fields=Chapters,Path")["Items"]:
        out[os.path.basename(os.path.dirname(i["Path"])) + "/" + str(i.get("IndexNumber"))] = [
            (c.get("MarkerType", "Chapter"), round(c["StartPositionTicks"] / 1e7, 1)) for c in i.get("Chapters", [])]
    return out


docker("rm", "-f", NAME)
r = docker("create", "--name", NAME, "-e", "UID=0", "-e", "GID=0", "-p", "127.0.0.1:8099:8096",
           "-v", f"{MEDIA}:/media:ro", "emby/embyserver:4.10.3.0")
print("create", r.returncode, r.stderr[-200:])
stage = os.path.join(HERE, "emby_stage")
os.makedirs(os.path.join(stage, "plugins"), exist_ok=True)
with open(os.path.join(ROOT, "dist", "emby", "SkipMark.Emby.dll"), "rb") as s, \
        open(os.path.join(stage, "plugins", "SkipMark.Emby.dll"), "wb") as d:
    d.write(s.read())
print("cp", docker("cp", stage + "/.", NAME + ":/config/").returncode, "start", docker("start", NAME).returncode)
print("version", wait(lambda: api("GET", "/System/Info/Public").get("Version"), 180, "server start"))
api("GET", "/Startup/User")
pw = secrets.token_urlsafe(16)          # throwaway, never printed
api("POST", "/Startup/User", {"Name": "test", "Password": pw, "NewPw": pw})
api("POST", "/Startup/Complete")
login = api("POST", "/Users/AuthenticateByName", {"Username": "test", "Pw": pw})
token, uid = login["AccessToken"], login["User"]["Id"]
if os.environ.get("SKIPMARK_DEMO_VIEWER"):      # screenshots only: a user without a password, loopback port
    v = api("POST", "/Users/New", {"Name": "viewer"})
    api("POST", f"/Users/{v['Id']}/Policy", {**v["Policy"], "IsAdministrator": True, "IsHidden": False, "IsHiddenRemotely": False})
print("plugin", [(p["Name"], p["Version"]) for p in api("GET", "/Plugins") if p["Name"] == "SkipMark"])
api("POST", "/Library/VirtualFolders", {"Name": "Shows", "CollectionType": "tvshows", "RefreshLibrary": True, "Paths": ["/media"],
                                        "LibraryOptions": {"PathInfos": [{"Path": "/media"}], "EnableInternetProviders": False}})
wait(lambda: len(markers()) >= len(truth), 300, "library scan")
wait(lambda: all(t["State"] == "Idle" for t in api("GET", "/ScheduledTasks")), 300, "tasks idle")

options(EngineUrl="http://host.docker.internal:9")
status, why = run()
check(f"1 engine off fails and says why: {why}", status == "Failed" and "does not answer" in why)
options(OnlySeries="No Such Show")
status, why = run()
check(f"1 a missing series fails instead of scanning everything: {why}", status == "Failed" and "not found" in why)
options()
start = markers()
check("2 dry run writes nothing", run()[0] == "Completed" and markers() == start)
options(WriteMarkers=True, OnlySeries="Sand City")      # by name, as older versions saved it
check("3 write run completes", run()[0] == "Completed")
wrote = markers()
for k, v in sorted(wrote.items()):
    print("   ", k, [m for m in v if m[0] != "Chapter"], "chapters kept:",
          [m for m in v if m[0] == "Chapter"] == [m for m in start[k] if m[0] == "Chapter"])
check("3 every marker within one second", on_time(wrote))
last = json.loads(docker("exec", NAME, "cat", "/config/plugins/configurations/SkipMark/last-run.json").stdout or "{}")
check(f"3 settings page knows the last scan: {last}", last.get("marked") == len(truth) and last.get("failed") == 0 and not last.get("trial"))
check("3 chapters kept", all([m for m in v if m[0] == "Chapter"] == [m for m in start[k] if m[0] == "Chapter"] for k, v in wrote.items()))
check("4 second run changes nothing", run()[0] == "Completed" and markers() == wrote)
options(WriteMarkers=True, ReplaceExisting=True)
check("5 replace leaves right markers alone", run()[0] == "Completed" and markers() == wrote)

# 6: put one credits marker at 0:00, as found in real libraries, and let a normal run repair it
docker("stop", NAME)
db = os.path.join(HERE, "e2e_library.db")
for ext in ("", "-wal", "-shm"):
    if os.path.exists(db + ext):
        os.remove(db + ext)
    docker("cp", f"{NAME}:/config/data/library.db{ext}", db + ext)
q = sqlite3.connect(db)
item = q.execute("select ItemId from Chapters3 where MarkerType=3 order by ItemId limit 1").fetchone()[0]
print("6 broke      :", q.execute("update Chapters3 set StartPositionTicks=0 where MarkerType=3 and ItemId=?", (item,)).rowcount, "marker")
q.commit()
q.execute("pragma wal_checkpoint(truncate)")
q.close()
docker("cp", db, NAME + ":/config/data/library.db")
docker("start", NAME)
docker("exec", NAME, "sh", "-c", "true")
wait(lambda: api("GET", "/System/Info/Public").get("Version"), 180, "start after edit")
options(WriteMarkers=True)
broken = markers()
print("  credits at 0:00 before:", sum(m == ("CreditsStart", 0.0) for v in broken.values() for m in v))
check("6 marker at 0:00 is repaired", run()[0] == "Completed" and {k: sorted(v) for k, v in markers().items()} == {k: sorted(v) for k, v in wrote.items()})
print("backup lines :", docker("exec", NAME, "sh", "-c", "wc -l < /config/plugins/configurations/SkipMark/replaced-markers.tsv").stdout.strip())
log = docker("exec", NAME, "sh", "-c", "grep -h SkipMark /config/logs/embyserver*.txt | grep -iE 'finished|error' | tail -8")
print(log.stdout[-1500:])
sys.exit(1 if bad else 0)

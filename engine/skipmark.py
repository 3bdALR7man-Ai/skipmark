"""SkipMark engine: intro and end-credits times for any local video file.

Episodes: compares the file with its neighbours in the same folder/season (repeated audio) and reads the picture.
Single videos and films: end credits only, from the picture.

CLI:  python skipmark.py <video or folder> [--json] [--edl] [--force] [--refine]
"""
import argparse
import hashlib
import json
import os
import re
import sys
import threading

import numpy as np

import plex_credits
from credits import find_credits, refined_credits
from intro import CACHE, STEP, compare, consensus, fingerprint
from media import duration_of
from refine import snap

VERSION = 7                   # part of the cache key: raise it when results can change
VIDEO = {".mkv", ".mp4", ".m4v", ".avi", ".mov", ".ts", ".m2ts", ".webm", ".wmv", ".mpg", ".mpeg"}
EPISODE = re.compile(r"[Ss](\d{1,2})[ ._-]*[Ee](\d{1,3})|(?<!\d)(\d{1,2})x(\d{2,3})(?!\d)")
# "E01", "Ep 01", "Episode 1": no season in the name, so it comes from the folder ("Season 01", "S1").
EPISODE_ONLY = re.compile(r"(?<![^\W\d_])(?:episode|ep|e|الحلقة|حلقة)[ ._-]*(\d{1,3})(?!\d)", re.IGNORECASE)
SEASON_DIR = re.compile(r"(?:season|s|الموسم|موسم)[ ._-]*(\d{1,2})$", re.IGNORECASE)
NEIGHBOURS = 7
LOCK = threading.Lock()       # one heavy analysis at a time


def episode_key(path):
    """(season, episode) or None. Season 0 = not written anywhere."""
    name = os.path.splitext(os.path.basename(path))[0]
    m = EPISODE.search(name)
    if m:
        return (int(m[1]), int(m[2])) if m[1] else (int(m[3]), int(m[4]))
    m = EPISODE_ONLY.search(name)
    if not m:
        return None
    season = SEASON_DIR.search(os.path.basename(os.path.dirname(path)))
    return (int(season[1]) if season else 0, int(m[1]))


def show_title(path):
    """The part of the file name before the episode number, for comparing two files."""
    name = os.path.splitext(os.path.basename(path))[0]
    m = EPISODE.search(name) or EPISODE_ONLY.search(name)
    return re.sub(r"[\W_]+", " ", name[:m.start()] if m else name).strip().lower()


def neighbours(path):
    """Closest episodes of the same season, one file per episode: same folder, else sibling folders (one per episode)."""
    me = episode_key(path)
    if not me:
        return []
    folder = os.path.dirname(os.path.abspath(path))

    def scan(folders, title=None):
        best = {}
        for d in folders:
            try:
                names = sorted(os.listdir(d))
            except OSError:
                continue
            for name in names:
                if os.path.splitext(name)[1].lower() in VIDEO:
                    key = episode_key(os.path.join(d, name))
                    if key and key[0] == me[0] and key[1] != me[1] and title in (None, show_title(name)):
                        best.setdefault(key[1], os.path.join(d, name))
        return best

    best = scan([folder])
    if len(best) < 2:
        up = os.path.dirname(folder)
        # Only when this folder holds a single episode, so unrelated shows are never mixed in.
        if up != folder and sum(os.path.splitext(n)[1].lower() in VIDEO for n in os.listdir(folder)) <= 2:
            title = show_title(path)
            if not title:                     # "Ep01.mkv" says nothing about the show
                return []
            subs = sorted(e.path for e in os.scandir(up) if e.is_dir())[:200]
            best = scan([up] + subs, title)
    return [best[e] for e in sorted(best, key=lambda e: abs(e - me[1]))[:NEIGHBOURS]]


def head(path, dur):
    return fingerprint(path, min(dur * 0.4, 1500))


def tail(path, dur):
    n = min(600, dur * 0.2)
    off = int(dur - n)
    return off, fingerprint(path, n + 5, off)


def tail_runs(a, others):
    """Stretches of end audio shared with at least 40 % of the neighbours: [(start_s, end_s, share)]."""
    if len(others) < 2:
        return []
    cover = np.zeros(len(a) + 1, dtype=np.int32)
    for b in others:
        mask = np.zeros(len(a) + 1, dtype=bool)
        for s, e in compare(a, b)[0]:
            mask[s:e] = True
        cover += mask
    need = max(2, int(np.ceil(len(others) * 0.4)))
    edges = np.nonzero(np.diff(np.concatenate([[False], cover >= need, [False]]).astype(np.int8)))[0]
    out = []
    for s, e in zip(edges[::2], edges[1::2]):
        share = float(np.median(cover[s:e])) / len(others)
        if out and (s * STEP - out[-1][1]) <= 10:
            out[-1] = (out[-1][0], e * STEP, max(share, out[-1][2]))
        else:
            out.append((s * STEP, e * STEP, share))
    return [r for r in out if r[1] - r[0] >= 12]


def find_intro(path, dur, a, others):
    if len(others) < 2:
        return None
    got = consensus([compare(a, b)[0] for b in others], len(a))
    if not got:
        return None
    s, e, support = got
    share = support / len(others)
    if support < 2 or share < 0.3:
        return None
    t0, w0 = snap(path, s, "start", dur)
    t1, w1 = snap(path, e, "end", dur)
    if t1 - t0 < 12:
        return None
    return {"start": round(float(t0), 3), "end": round(float(t1), 3), "confidence": "high" if share >= 0.6 else "medium",
            "method": f"audio {support}/{len(others)}+{w0}/{w1}"}


def cache_file(path, near, refine=False):
    st = os.stat(path)
    key = "|".join([f"{VERSION}{'r' if refine else ''}", os.path.abspath(path), str(st.st_size), str(int(st.st_mtime))] + near)
    return os.path.join(CACHE, "result-" + hashlib.sha1(key.encode()).hexdigest() + ".json")


def analyze(path, force=False, credits=True, refine=False):
    """refine: move the credits start to the first card instead of keeping the Plex-style answer."""
    path = os.path.abspath(path)
    near = neighbours(path)
    store = cache_file(path, near, refine)
    if not force:
        try:
            with open(store, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):     # not analysed yet, or a damaged cache file
            pass
    with LOCK:
        dur = duration_of(path)
        heads, tails, notes = [], [], []
        for f in near:
            try:
                d = duration_of(f)
                heads.append(head(f, d))
                if refine:
                    tails.append((f, *tail(f, d)))
            except Exception as exc:      # one broken neighbour must not stop the others
                notes.append(f"{os.path.basename(f)}: {str(exc)[:120]}")
        intro, runs, me = None, [], None
        try:
            if near:
                intro = find_intro(path, dur, head(path, dur), heads)
                if refine:
                    off, a = me = tail(path, dur)
                    runs = [(off + s, off + e, share) for s, e, share in tail_runs(a, [b for _, _, b in tails])]
        except RuntimeError as exc:       # no audio track: picture only
            notes.append(str(exc)[:160])
        found = None
        if credits:
            found = refined_credits(path, dur, runs, me, tails) if refine else find_credits(path, dur)
        result = {"file": path, "duration": round(dur, 3), "neighbours": len(near), "intro": intro,
                  "credits": found, "device": plex_credits.DEVICE, "notes": notes}
        if credits:
            os.makedirs(CACHE, exist_ok=True)
            tmp = store + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(result, f, ensure_ascii=False, indent=1)
            os.replace(tmp, store)
        return result


def write_edl(result):
    """Kodi/MPlayer style sidecar; action 3 = commercial break (skippable)."""
    out = os.path.splitext(result["file"])[0] + ".edl"
    if os.path.exists(out):
        return None                       # never overwrite an existing one
    lines = [f"{s['start']:.3f}\t{s['end']:.3f}\t3" for s in (result["intro"], result["credits"]) if s]
    if lines:
        with open(out, "w", encoding="ascii") as f:
            f.write("\n".join(lines) + "\n")
        return out
    return None


def main():
    ap = argparse.ArgumentParser(description="Find intro and end credits in local video files.")
    ap.add_argument("target")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--edl", action="store_true", help="write a .edl file next to each video")
    ap.add_argument("--force", action="store_true", help="ignore cached results")
    ap.add_argument("--refine", action="store_true", help="go further than Plex: move the start to the first card, use the closing music")
    a = ap.parse_args()
    files = [a.target]
    if os.path.isdir(a.target):
        files = sorted(os.path.join(d, f) for d, _, fs in os.walk(a.target) for f in fs
                       if os.path.splitext(f)[1].lower() in VIDEO)
    bad = 0
    for f in files:
        try:
            r = analyze(f, a.force, refine=a.refine)
        except Exception as exc:
            bad += 1
            print(f"FAILED {f}: {exc}", file=sys.stderr, flush=True)
            continue
        if a.edl:
            write_edl(r)
        if a.json:
            print(json.dumps(r, ensure_ascii=False), flush=True)
        else:
            def show(s):
                return "-" if not s else f"{s['start']:.1f} -> {s['end']:.1f} ({s['confidence']}, {s['method']})"
            print(f"{os.path.basename(f)}\n  intro   {show(r['intro'])}\n  credits {show(r['credits'])}", flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

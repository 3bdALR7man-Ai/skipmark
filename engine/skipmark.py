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
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import plex_credits
from credits import find_credits, refined_credits
from intro import CACHE, LAG, STEP, NoSound, compare, consensus, exact_runs, fingerprint
from media import duration_of
from refine import opening_edge
from shared import black_until, opening_last, opening_pairs, opening_start, own_picture, same_opening

VERSION = 21                   # part of the cache key: raise it when results can change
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


def neighbours(path, trouble=None):
    """Closest episodes of the same season, one file per episode: same folder, else sibling folders (one per episode)."""
    me = episode_key(path)
    if not me:
        return []
    folder = os.path.dirname(os.path.abspath(path))

    def scan(folders, fits=lambda other: True):
        best = {}
        for d in folders:
            try:
                names = sorted(os.listdir(d))
            except OSError as exc:
                if trouble is not None and d == folder:
                    trouble.append(f"the folder could not be read: {exc}"[:160])
                continue
            for name in names:
                if os.path.splitext(name)[1].lower() in VIDEO:
                    key = episode_key(os.path.join(d, name))
                    if key and key[0] == me[0] and key[1] != me[1] and fits(show_title(name)):
                        best.setdefault(key[1], os.path.join(d, name))
        return best

    mine = show_title(path)                   # several shows in one folder: take this one ("Show" and "Show 1999" are the same)
    best = scan([folder], lambda other: other.startswith(mine) or mine.startswith(other))
    if len(best) < 2:
        try:
            titles = [show_title(n) for n in os.listdir(folder) if os.path.splitext(n)[1].lower() in VIDEO]
            if len(set(titles)) == len(titles):   # no title comes twice: the words before the number name the episode, not the show
                best = scan([folder])
            up = os.path.dirname(folder)
            # Only when this folder holds a single episode, so unrelated shows are never mixed in.
            if len(best) < 2 and up != folder and len(titles) <= 2:
                if not mine:                      # "Ep01.mkv" says nothing about the show
                    return []
                subs = sorted(e.path for e in os.scandir(up) if e.is_dir())[:200]
                best = scan([up] + subs, lambda other: other == mine)
        except OSError:                           # a folder that may not be listed: nothing to compare with
            pass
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
    """others: (file, fingerprint) of the neighbours."""
    if len(others) < 2:
        return None
    got = consensus([exact_runs(a, b) for _, b in others], len(a))
    if not got:
        return None
    s, e, support = got
    share = support / len(others)
    s, e = s + LAG, e + LAG
    # Two neighbours are enough even in a season where most episodes have no opening, because the picture must agree as well.
    if support < 2 or not same_opening(path, s, e, opening_pairs(a, others, (s + e) / 2)):
        return None
    t0, w0 = opening_edge(path, s, "start", dur)
    if w0 != "file start":
        seen = opening_start(path, s, opening_pairs(a, others, s))
        if seen is not None:
            t0, w0 = opening_edge(path, seen, "start", dur, exact=True)
            w0 = "shared " + w0
    pairs = opening_pairs(a, others, e)
    t1, w1 = opening_edge(path, e, "end", dur, pairs=pairs)
    seen = opening_last(path, e, pairs)
    if seen is not None and t1 < seen - 0.4:      # the titles are still on screen there
        t1, w1 = opening_edge(path, seen, "end", dur, exact=True, pairs=pairs)
        w1 = "shared " + w1
    elif seen is not None and seen >= e - 0.5 and t1 > seen + 0.7:
        # Sound and picture both end here, so a black gap further on belongs to the story.
        t2, w2 = opening_edge(path, seen, "end", dur, exact=True, pairs=pairs)
        if w2 != "picture":
            t1, w1 = t2, "shared " + w2
    elif seen is not None and t1 > seen + 0.7 and own_picture(path, seen, t1):
        # The music goes on over the first scene, or the opening has a last shot of its own. The second one ends with the music.
        clear = w1 in ("cut", "black") and abs(t1 - e) <= 0.7
        t2, w2 = opening_edge(path, seen, "end", dur, exact=True, pairs=pairs)
        if t2 - t0 >= 12 and (seen >= e - 10 or not clear):
            t1, w1 = t2, "own picture " + w2
        elif not clear and not (w1 == "black" and t1 > e and black_until(path, e, t1)):
            return None
    if t1 - t0 < 12:
        return None
    return {"start": round(float(t0), 3), "end": round(float(t1), 3), "confidence": "high" if share >= 0.6 else "medium",
            "method": f"audio {support}/{len(others)}+{w0}/{w1}"}


def cache_file(path, near, refine=False, part=""):
    def stamp(f):                         # a neighbour that was replaced or finished downloading asks for a new answer
        try:
            st = os.stat(f)
            return f"{f}|{st.st_size}|{st.st_mtime_ns}"
        except OSError:
            return f
    key = "|".join([f"{VERSION}{'r' if refine else ''}{part}"] + [stamp(f) for f in [os.path.abspath(path)] + near])
    return os.path.join(CACHE, "result-" + hashlib.sha1(key.encode()).hexdigest() + ".json")


def lasting(problem):
    """A damaged file stays damaged. Anything else (busy, network, not finished) may be gone at the next try."""
    return any(w in str(problem) for w in ("Invalid data", "moov atom not found", "EBML header parsing failed", "ended prematurely"))


def remembered(names):
    for name in names:
        try:
            with open(name, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):         # not analysed yet, or a damaged cache file
            pass
    return None


def analyze(path, force=False, credits=True, refine=False, intros=True):
    """refine: move the credits start to the first card instead of keeping the Plex-style answer."""
    path = os.path.abspath(path)
    ends = refine and credits                 # the closing music is wanted
    trouble = []

    def places():
        near = neighbours(path, trouble) if intros or ends else []
        full = cache_file(path, near, refine)
        return near, full, full if intros and credits else cache_file(path, near, refine, "i" if intros else "c")

    near, full, store = places()
    answer = None if force else remembered((full, store))
    if answer:
        return answer
    with LOCK:
        trouble.clear()
        near, full, store = places()          # the wait can be long: a file may have changed, or was asked for twice
        answer = None if force else remembered((full, store))
        if answer:
            return answer
        dur = duration_of(path)
        notes, sure = list(trouble), not trouble

        def attempt(label, work):
            """work(), or None and a note. One broken file or track must not stop the rest."""
            nonlocal sure
            try:
                return work()
            except NoSound as exc:
                note = label + str(exc)
            except Exception as exc:
                note = label + str(exc)[:160]
                sure = sure and lasting(exc)
            if note not in notes:
                notes.append(note)
            return None

        heads, tails = [], []
        for f in near:
            label = os.path.basename(f) + ": "
            d = attempt(label, lambda: duration_of(f))
            if d is None:
                continue
            a = attempt(label, lambda: head(f, d)) if intros else None
            if a is not None:
                heads.append((f, a))
            b = attempt(label, lambda: tail(f, d)) if ends else None
            if b is not None:
                tails.append((f, *b))
        intro, runs, me, opening, found = None, [], None, None, None
        with ThreadPoolExecutor(1) as side:                # the opening is worked out while the credits are
            if near and intros:
                a = attempt("", lambda: head(path, dur))
                if a is not None:
                    opening = side.submit(find_intro, path, dur, a, heads)
            if near and ends:
                me = attempt("", lambda: tail(path, dur))
                if me is not None:
                    off, a = me
                    runs = [(off + s, off + e, share) for s, e, share in tail_runs(a, [b for _, _, b in tails])]
            if credits:
                found = refined_credits(path, dur, runs, me, tails) if refine else find_credits(path, dur)
            if opening:
                intro = attempt("", opening.result)
        result = {"file": path, "duration": round(dur, 3), "neighbours": len(near), "intro": intro,
                  "credits": found, "device": plex_credits.DEVICE, "notes": notes}
        if sure and places()[2] == store:     # not when a file was replaced in the meantime
            tmp = f"{store}.{os.getpid()}.tmp"
            try:
                os.makedirs(CACHE, exist_ok=True)
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(result, f, ensure_ascii=False, indent=1)
                os.replace(tmp, store)
                for part in ("i", "c") if store == full else ("",) if force else ():       # older answers must not come back
                    old = cache_file(path, near, refine, part)
                    if old != store and os.path.exists(old):
                        os.remove(old)
            except OSError as exc:            # full disk or locked folder: the answer is still good
                notes.append(f"result not remembered: {exc}"[:160])
        return result


def write_edl(result):
    """Kodi/MPlayer style sidecar; action 3 = commercial break (skippable)."""
    out = os.path.splitext(result["file"])[0] + ".edl"
    if os.path.exists(out):
        return None                       # never overwrite an existing one
    lines = [f"{s['start']:.3f}\t{s['end']:.3f}\t3" for s in (result["intro"], result["credits"]) if s]
    if lines:
        with open(out, "x", encoding="ascii") as f:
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
    for stream in (sys.stdout, sys.stderr):      # file names in any language, also into a pipe on Windows
        stream.reconfigure(encoding="utf-8", errors="replace")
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
            try:
                write_edl(r)
            except OSError as exc:
                bad += 1
                print(f"FAILED {f}: cannot write the .edl file: {exc}", file=sys.stderr, flush=True)
        if a.json:
            print(json.dumps(r, ensure_ascii=False), flush=True)
        else:
            def show(s):
                return "-" if not s else f"{s['start']:.1f} -> {s['end']:.1f} ({s['confidence']}, {s['method']})"
            print(f"{os.path.basename(f)}\n  intro   {show(r['intro'])}\n  credits {show(r['credits'])}", flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    plex_credits.leave(main())

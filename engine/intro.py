"""Intro detector: finds the audio that repeats between episodes of one season (Chromaprint fingerprints).

Works on any list of video files that share an opening. Reads the media only; caches fingerprints on disk.
"""
import hashlib
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from media import FFMPEG, QUIET

CACHE = os.environ.get("SKIPMARK_CACHE") or os.path.join(
    os.environ.get("LOCALAPPDATA") or os.path.expanduser("~/.cache"), "skipmark", "cache")
STEP = 1365 / 11025          # seconds between fingerprint items
MAX_BITS = 8                 # differing bits (of 32) still counted as the same sound
GAP = int(3.0 / STEP)        # longest mismatch bridged inside one run
MIN_LEN, MAX_LEN = 15.0, 240.0
POP = np.array([bin(i).count("1") for i in range(65536)], dtype=np.uint8)


def popcount(x):
    return POP[x & 0xFFFF] + POP[x >> 16]


def fingerprint(path, seconds, start=0):
    st = os.stat(path)
    key = hashlib.sha1(f"{path}|{st.st_size}|{int(st.st_mtime)}|{int(seconds)}{f"|{int(start)}" if start else ""}".encode()).hexdigest()
    os.makedirs(CACHE, exist_ok=True)
    cached = os.path.join(CACHE, key + ".npy")
    if os.path.exists(cached):
        return np.load(cached)
    r = subprocess.run([FFMPEG, "-nostdin", "-v", "error", "-ss", str(int(start)), "-t", str(int(seconds)), "-i", path, "-map", "0:a:0", "-vn", "-sn", "-dn",
                        "-ac", "2", "-f", "chromaprint", "-fp_format", "raw", "-"], capture_output=True, timeout=900, **QUIET)
    fp = np.frombuffer(r.stdout[:len(r.stdout) // 4 * 4], dtype="<u4").copy()
    if not len(fp):
        raise RuntimeError("no audio fingerprint: " + r.stderr.decode("utf-8", "ignore")[-200:])
    part = f"{cached}.{os.getpid()}.npy"       # a half-written file must never be read as a fingerprint
    np.save(part, fp)
    os.replace(part, cached)
    return fp


def candidate_shifts(a, b, top=12):
    """Offsets (index in b minus index in a) with the most identical fingerprint items."""
    order = np.argsort(b, kind="stable")
    sb = b[order]
    lo, hi = np.searchsorted(sb, a, "left"), np.searchsorted(sb, a, "right")
    votes = np.zeros(len(a) + len(b), dtype=np.int32)
    for i in np.nonzero((hi > lo) & (hi - lo < 40))[0]:   # skip silence-like values that match everywhere
        votes[order[lo[i]:hi[i]] - i + len(a)] += 1
    smooth = np.convolve(votes, np.ones(3, dtype=np.int32), "same")
    out = []
    for _ in range(top):
        k = int(smooth.argmax())
        if smooth[k] < 4:
            break
        out.append(k - len(a))
        smooth[max(0, k - 3):k + 4] = 0
    return out


def runs(a, b, shift):
    """Matching stretches at one offset, as (start, end) indexes in a."""
    s, e = max(0, -shift), min(len(a), len(b) - shift)
    if e - s < MIN_LEN / STEP:
        return []
    hit = np.nonzero(popcount(a[s:e] ^ b[s + shift:e + shift]) <= MAX_BITS)[0]
    if not len(hit):
        return []
    out = []
    for part in np.split(hit, np.nonzero(np.diff(hit) > GAP)[0] + 1):
        length = part[-1] - part[0] + 1
        if length * STEP >= MIN_LEN and len(part) / length >= 0.5:
            out.append((int(part[0]) + s, int(part[-1]) + s + 1))
    return out


def compare(a, b):
    """Return (runs in a, runs in b)."""
    ra, rb = [], []
    for shift in candidate_shifts(a, b):
        for s, e in runs(a, b, shift):
            ra.append((s, e))
            rb.append((s + shift, e + shift))
    return ra, rb


def consensus(per_partner, n):
    """per_partner: one list of runs per other episode. Return (start_s, end_s, support) or None."""
    cover = np.zeros(n + 1, dtype=np.int32)
    partners = 0
    for rs in per_partner:
        mask = np.zeros(n + 1, dtype=bool)
        for s, e in rs:
            mask[s:e] = True
        partners += bool(rs)
        cover += mask
    if not partners:
        return None
    best = None
    for level in sorted({max(1, int(np.ceil(cover.max() * f))) for f in (0.5, 0.75)}):
        on = np.concatenate([[False], cover >= level, [False]])
        edges = np.nonzero(np.diff(on.astype(np.int8)))[0]
        for s, e in zip(edges[::2], edges[1::2]):
            sec = (e - s) * STEP
            if MIN_LEN <= sec <= MAX_LEN:
                score = float(cover[s:e].sum()) * STEP
                if best is None or score > best[0]:
                    best = (score, s * STEP, e * STEP, int(np.median(cover[s:e])))
    return best and best[1:]


def detect_season(files, seconds, neighbours=6, workers=6):
    """files: episodes in order; seconds: how much of each to listen to. Return {file: (start, end, support) | None}."""
    def load(f):
        try:
            return fingerprint(f, seconds[f])
        except Exception as exc:   # a broken file must not sink the season
            print("  fingerprint failed:", os.path.basename(f), str(exc)[:120], flush=True)
            return None
    with ThreadPoolExecutor(workers) as ex:
        fps = dict(zip(files, ex.map(load, files)))
    good = [f for f in files if fps[f] is not None]
    found = {f: [] for f in good}
    for i, f in enumerate(good):
        for g in good[i + 1:i + 1 + neighbours]:
            ra, rb = compare(fps[f], fps[g])
            found[f].append(ra)
            found[g].append(rb)
    return {f: consensus(found[f], len(fps[f])) if f in found else None for f in files}

"""First-pass end-credits detector: text density per frame, following the approach Plex uses. Not affiliated with Plex.

Usage: python plex_credits.py <video> [<video> ...]   -> prints segments as seconds from start.
Model: the public frozen EAST text detector (get_model.py downloads it).
Frames: one every 2 s, taken from the last 10 % of the file (15 %, then 20 % if credits start at the window edge).
"""
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading

import cv2
import numpy as np

from get_model import MODEL
from media import FFMPEG, QUIET, duration_of

LAYER = "feature_fusion/Conv_7/Sigmoid"
NET, DEVICE = None, None
ONE = threading.RLock()            # the model answers one caller at a time; two at once crash the program


def _cells(n, img):
    n.setInput(cv2.dnn.blobFromImage(img, 1.0, (320, 320), (100, 40, 0), True, False))
    return n.forward(LAYER)[0, 0] >= 0.999


def _on_gpu():
    """The text model on the graphics card (OpenCL) and the card's name, or None when it is missing or answers differently."""
    if os.environ.get("SKIPMARK_DEVICE", "").lower() == "cpu" or not cv2.ocl.haveOpenCL():
        return None
    card = cv2.ocl.Device.getDefault()
    if card.type() != cv2.ocl.Device_TYPE_GPU:
        return None
    sample = np.full((320, 320, 3), 20, np.uint8)
    for k in range(5):
        cv2.putText(sample, "SAMPLE NAME", (40, 60 + 50 * k), cv2.FONT_HERSHEY_SIMPLEX, 1, (255, 255, 255), 2)
    try:
        n = cv2.dnn.readNet(MODEL)
        n.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
        n.setPreferableTarget(cv2.dnn.DNN_TARGET_OPENCL)
        got = _cells(n, sample)
    except cv2.error:
        return None
    want = _cells(cv2.dnn.readNet(MODEL), sample)
    return (n, card.name()) if want.any() and (got == want).all() else None


def net():
    global NET, DEVICE
    with ONE:
        if NET is None:
            if not os.path.isfile(MODEL):
                raise RuntimeError("text model is missing, run: python engine/get_model.py")
            NET, DEVICE = _on_gpu() or (cv2.dnn.readNet(MODEL), "CPU")
        return NET


def scores(blob):
    """Text score per cell. When the graphics card stops answering (driver reset, sleep), the processor takes over."""
    global NET, DEVICE
    with ONE:
        n = net()
        try:
            n.setInput(blob)
            return n.forward(LAYER)[0, 0].copy()
        except cv2.error as exc:
            if DEVICE == "CPU":
                raise
            print(f"{DEVICE} stopped answering, going on with the processor: {str(exc)[:200]}", file=sys.stderr, flush=True)
            NET, DEVICE = cv2.dnn.readNet(MODEL), "CPU"
            NET.setInput(blob)
            return NET.forward(LAYER)[0, 0].copy()


def measure(jpg):
    """Return (entropy, histogram_peak_ratio, text_cells, text_x, text_y) for one frame."""
    img = cv2.imdecode(np.fromfile(jpg, dtype=np.uint8), cv2.IMREAD_COLOR)
    ent, peak = [], []
    for c in range(3):
        h = np.bincount(img[:, :, c].ravel(), minlength=256).astype(np.float64)
        total = h.sum()
        p = h[h > 0] / total
        ent.append(float(-(p * np.log(p)).sum() / np.log(256)))
        k = int(h.argmax())
        peak.append(float(1.0 - h[max(k - 3, 0):min(k + 3, 255)].sum() / total))
    score = scores(cv2.dnn.blobFromImage(img, 1.0, (320, 320), (100, 40, 0), True, False))
    ys, xs = np.nonzero(score >= 0.999)
    cnt = int(len(xs))
    tx = float(xs.mean() / 80.0) if cnt else 0.0
    ty = float(ys.mean() / 80.0) if cnt else 0.0
    return sum(ent) / 3, sum(peak) / 3, cnt, tx, ty


def extract(path, start, tmp):
    for hw in (["-hwaccel", "cuda"], []):
        for f in glob.glob(os.path.join(tmp, "*.jpg")):
            os.remove(f)
        r = subprocess.run([FFMPEG, "-nostdin", "-v", "error", *hw, "-skip_frame", "noref", "-ss", str(start), "-i", path,
                        "-map", "0:v:0", "-vf", "fps=0.5,scale=w=320:h=320:force_original_aspect_ratio=increase",
                        "-f", "image2", os.path.join(tmp, "thumb-%05d.jpg")],
                       capture_output=True, timeout=900, **QUIET)
        files = sorted(glob.glob(os.path.join(tmp, "*.jpg")))
        if files and not r.returncode:
            return files
    return []


# Each frame: dict(i=1-based index, t=ms inside window, ent, peak, n, x, y)
def mean(frames, a, b, key):
    seg = frames[a if a < len(frames) else 0:b if 0 < b <= len(frames) else len(frames)]
    return sum(f[key] for f in seg) / len(seg) if seg else 0.0


def drop_static_text(runs):
    """Drop runs holding >=5 consecutive frames of motionless text over a busy picture (signs, watermarks)."""
    kept = []
    for run in runs:
        ref, streak, best = run[0], 0, 0
        for f in run:
            same = (f["ent"] >= 0.7 and f["n"] >= 1 and f["x"] > 0 and f["y"] > 0 and abs(f["n"] - ref["n"]) < 3
                    and abs(f["y"] - ref["y"]) <= 0.01 and abs(f["x"] - ref["x"]) <= 0.01)
            if same:
                streak += 1
            else:
                best, ref, streak = max(best, streak), f, 0
        if max(best, streak) < 5:
            kept.append(run)
    return kept


def merge_close(runs):
    out, acc = [], []
    for k, run in enumerate(runs):
        acc.append(run)
        if k < len(runs) - 1:
            nxt = runs[k + 1]
            if run[-1]["ent"] - nxt[0]["ent"] < 0.7:
                gap = abs(run[-1]["i"] - nxt[0]["i"])
                if gap <= 4:
                    continue
                if gap == 5 and mean(run, 0, len(run), "ent") < 0.6 and mean(nxt, 0, len(nxt), "ent") < 0.6:
                    continue
        out.append([f for r in acc for f in r])
        acc = []
    return out


def merge_bridged(runs, frames):
    """Join runs separated by <=10 s, or by a gap that still looks like credits."""
    out, acc = [], []
    for k, run in enumerate(runs):
        acc.append(run)
        if k < len(runs) - 1:
            nxt = runs[k + 1]
            if abs(run[-1]["t"] - nxt[0]["t"]) <= 10000:
                continue
            s, e = run[-1]["i"], nxt[0]["i"]
            text, ent, peak = mean(frames, s, e, "n"), mean(frames, s, e, "ent"), mean(frames, s, e, "peak")
            split = not (ent < 0.62 and text >= 3.5) and not (ent >= 0.62 and text >= 60) and peak > 0.3
            if not split:
                continue
        else:
            last = run[-1]["i"]
            if last < len(frames) - 2 and mean(frames, last, len(frames), "peak") <= 0.3:
                acc.append(frames[last + 1:])
        out.append([f for r in acc for f in r])
        acc = []
    return out


def text_placed_like_credits(run):
    """Reject runs whose text sits mostly at the bottom (subtitles) or at the edges (logos)."""
    dense = [f for f in run if f["n"] > 8]
    good = [f for f in dense if 0.1 < f["x"] < 0.9 and 0.1 < f["y"] < 0.7 and (f["ent"] < 0.75 or f["y"] < 0.65)]
    return not dense or len(good) / len(dense) >= 0.6


def segment(frames):
    """Return list of (first_index, last_index), [] for none, or None when the window must be widened."""
    n = len(frames)
    runs, cur = [], []
    for f in frames:
        if f["ent"] <= 0.2 or f["n"] > 8:
            cur.append(f)
        elif cur:
            runs.append(cur)
            cur = []
    if cur:
        runs.append(cur)
    runs = merge_close(drop_static_text(runs))
    runs = [r for r in runs if len(r) > 5]
    runs = merge_bridged(runs, frames)
    runs = [r for r in runs if len(r) > 10 or r[-1]["i"] > n - 3]
    runs = [r for r in runs if text_placed_like_credits(r)]
    runs = [r for k, r in enumerate(runs)
            if k >= len(runs) - 1 or len(r) > 30 or abs(r[-1]["i"] - runs[k + 1][0]["i"]) < 100]
    out = []
    for run in runs:
        lead = 0
        while lead < len(run) and run[lead]["n"] >= 10 and run[lead]["ent"] > 0.5:
            lead += 1
        first = run[0]["i"]
        if lead < 5:
            first = run[lead]["i"] if lead < len(run) else run[-1]["i"]
        start = next((f["i"] for f in run if f["i"] >= first and f["n"] >= 1), first)
        if start < run[-1]["i"]:
            out.append((start, run[-1]["i"]))
    if not out:
        return []
    if out[0][0] < 4:
        return None
    if n - out[-1][1] < 11:
        out[-1] = (out[-1][0], n)
    return out


def detect(path, dur=None):
    """Return dict(duration, window, segments=[(start_s, end_s)])."""
    dur = dur or duration_of(path)
    dur_ms = round(dur * 1000)
    tmp = tempfile.mkdtemp(prefix="credits-", dir=os.environ.get("TMPDIR"))
    try:
        for fraction in (0.9, 0.85, 0.8):
            off_ms = int(np.float32(dur_ms) * np.float32(fraction))  # float32 math, ms kept for the result
            files = extract(path, off_ms // 1000, tmp)  # whole seconds for -ss
            if not files:
                raise RuntimeError("the end of the video cannot be read, the file may be incomplete")
            frames = []
            for k, f in enumerate(files):
                ent, peak, cnt, x, y = measure(f)
                frames.append({"i": k + 1, "t": k * 2000, "ent": ent, "peak": peak, "n": cnt, "x": x, "y": y})
            segs = segment(frames)
            if segs is None:
                continue
            out = []
            for a, b in segs:
                end = dur_ms if b >= len(frames) else min(dur_ms, off_ms + frames[b - 1]["t"])
                out.append(((off_ms + frames[a - 1]["t"]) / 1000, end / 1000))
            return {"duration": dur, "window": fraction, "segments": out}
        return {"duration": dur, "window": 0.8, "segments": []}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def leave(code):
    """End the program at once. The graphics driver can hang while Python cleans up after itself."""
    for stream in (sys.stdout, sys.stderr):
        try:
            if stream:                        # the hidden engine has none
                stream.flush()
        except (OSError, ValueError):
            pass
    os._exit(code or 0)


if __name__ == "__main__":
    for video in sys.argv[1:]:
        print(json.dumps({"file": video, **detect(video)}, ensure_ascii=False))

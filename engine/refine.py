"""Snap an approximate intro boundary to the picture: a hard cut, or the edge of a black gap.

Audio matching is good to a second or two; the eye notices the cut. Reads a few seconds of video around the boundary.
"""
import numpy as np

import media

FPS, W, H = 12, 64, 36


def frames(path, start, length):
    fs = list(media.frames(path, start, length, FPS, W, H, gray=True))
    return np.stack(fs).astype(np.int16) if fs else np.zeros((0, H, W), np.int16)


def events(f):
    """Return (cut indexes, black runs as (first black, first non-black))."""
    diff = np.concatenate([[0.0], np.abs(np.diff(f, axis=0)).mean(axis=(1, 2))])
    cuts = []
    for i in range(1, len(f)):
        near = np.concatenate([diff[max(1, i - 6):i], diff[i + 1:i + 7]])
        if diff[i] >= 6 and len(near) and diff[i] >= 3 * (np.median(near) + 0.5) and diff[i] == diff[max(1, i - 2):i + 3].max():
            cuts.append(i)
    black = np.percentile(f.reshape(len(f), -1), 98, axis=1) < 28
    edges = np.nonzero(np.diff(np.concatenate([[False], black, [False]]).astype(np.int8)))[0]
    return cuts, [(int(a), int(b)) for a, b in zip(edges[::2], edges[1::2]) if b - a >= 3]


def snap(path, t, kind, duration):
    """kind: 'start' or 'end'. Return (time, reason)."""
    before, after = (3.0, 4.0) if kind == "start" else (2.5, 6.0)
    lo = max(0.0, t - before)
    if kind == "start" and t < 1.5:
        return 0.0, "file start"
    f = frames(path, lo, min(duration, t + after) - lo)
    if len(f) < FPS:
        return t, "audio"
    cuts, blacks = events(f)
    ref = (t - lo) * FPS
    options = []
    for a, b in blacks:
        i = a if kind == "start" else b
        if 0 < i < len(f):                      # an edge outside the clip is unknown, not a boundary
            options.append((abs(i - ref) * 0.6, i, "black"))
    for c in cuts:
        if not any(a - 2 <= c <= b + 2 for a, b in blacks):
            options.append((abs(c - ref), c, "cut"))
    options = [o for o in options if o[0] <= 3.0 * FPS]
    if not options:
        return t, "audio"
    _, i, why = min(options)
    return lo + i / FPS, why

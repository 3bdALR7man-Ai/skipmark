"""Snap an approximate intro boundary to the picture: a hard cut, or the edge of a black gap.

Audio matching is good to a second or two; the eye notices the cut. Reads a few seconds of video around the boundary.
"""
import numpy as np

import media

FPS, W, H = 12, 64, 36
LONG_BLACK = 4 * FPS         # a first scene can fade in from black for many seconds: never skip more empty black than this
LETTERING = 48               # brightest point of a frame with a title on it, however small; black and faint stars stay below


def frames(path, start, length):
    fs = list(media.frames(path, start, length, FPS, W, H, gray=True))
    return np.stack(fs).astype(np.int16) if fs else np.zeros((0, H, W), np.int16)


def lettered(path, start, length, fps=FPS):
    """Per frame: 0 nothing as bright as a title, 1 lettering on black, 2 a picture.
    Read larger than the rest: small credits on black vanish at 64 x 36."""
    return np.array([0 if (f >= LETTERING).sum() < 3 else 1 if np.percentile(f, 90) < 28 else 2
                     for f in media.frames(path, start, length, fps, 160, 90, gray=True, bars=True)], dtype=np.int8)


def after_cards(lit, others, ref, end):
    """(last frame of the opening, first frame that must not be skipped) inside a black stretch that ends at `end`.

    The name of the episode on black belongs to the opening: the neighbours show a card at the same moment. Lettering that only
    this episode has ("July 1945") belongs to the story, and so does whatever comes well after the last such card."""
    hit = np.nonzero(lit[:end])[0]
    hit = hit[hit > ref]
    votes = np.zeros(len(lit), dtype=int)
    for o in others:
        if len(o):
            card = np.convolve(o == 1, np.ones(2 * (FPS // 4) + 1), "same") > 0        # a quarter of a second of play
            n = min(len(card), len(votes))
            votes[:n] += card[:n]
    last = None
    for g in np.split(hit, np.nonzero(np.diff(hit) > FPS // 3)[0] + 1):
        if not len(g):
            continue
        if last is None and g[-1] <= ref + FPS / 2:            # the last title fades out
            ref = int(g[-1])
        elif last is not None and g[0] - last > 1.5 * FPS:
            return last, int(g[0])
        elif len(g) >= 3:
            good = votes[g] >= max(2, len(others) / 2)
            if good.mean() < 0.5:
                return ref if last is None else last, int(g[0])
            hold, first = FPS * 3 // 4, int(good.argmax())
            alone = np.convolve(~good[first:], np.ones(hold), "valid") > hold - 0.5 if len(g) - first >= hold else np.zeros(1, bool)
            if alone.any():                                    # a date that follows the name without a gap
                at = int(g[first + int(alone.argmax())])
                return at, at
            last = int(g[-1])
    return ref if last is None else last, end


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


def opening_edge(path, t, kind, duration, exact=False, pairs=()):
    """Edge of the opening. t: where the sound shared with the other episodes starts or ends. Return (time, reason).

    A black gap that touches the shared sound belongs to the opening, so the marker sits where the story stops (or comes back).
    Without one it is the nearest hard cut. The search is short on the story side: a marker inside the story is the worse mistake.
    exact: t comes from the shared picture and is already right to a fraction of a second.
    pairs: (file, shift) of the neighbours, to tell the name of the episode from lettering in the story."""
    plain = "picture" if exact else "audio"
    if kind == "start" and t < 2.7:
        return 0.0, "file start"
    before, after = (7.0, 3.0) if kind == "start" else (3.0, 16.0)
    lo = max(0.0, t - before)
    f = frames(path, lo, min(duration, t + after) - lo)
    if len(f) < FPS:
        return t, plain
    cuts, blacks = events(f)
    ref = (t - lo) * FPS
    reach = (-0.7, 0.7) if exact else (-3.0, 2.5) if kind == "start" else (-2.5, 4.5)
    level = np.percentile(f.reshape(len(f), -1), 98, axis=1)
    lit, others = np.zeros(0, dtype=bool), []
    if kind == "end" and blacks:
        length = min(duration, t + after) - lo
        lit = lettered(path, lo, length)
        others = [lettered(p, lo + shift, length) for p, shift in pairs if lo + shift >= 0]
    near = []
    for a, b in blacks:
        # A dark scene is not black: keep only the part around the darkest frame, on the side of the story.
        low = a + int(level[a:b].argmin())
        if kind == "end":
            b = next((i for i in range(low, b) if level[i] > level[low] + 5), b)
        else:
            a = next((i + 1 for i in range(low, a - 1, -1) if level[i] > level[low] + 5), a)
        if a <= ref <= b:
            off = 0.0
        elif kind == "start" or ref > b:       # end: the music may still fade out while the story is back
            off = (b - ref) / FPS
        else:
            off = (a - ref) / FPS
            if off > 0.7 and any(ref - (0.7 if off < 2 else 2.5) * FPS <= c < a - FPS / 2 for c in cuts):
                continue                       # the opening ended with that cut, the black gap comes later in the story
        other = a
        if kind == "end":                      # the name of the episode on black still belongs to the opening
            done, stop = after_cards(lit, others, max(a, ref), b)
            other = min(b, stop, int(done) + LONG_BLACK)
        if reach[0] <= off <= reach[1] and (0 < other < len(f) or (kind == "start" and lo == 0)):
            near.append((abs(off), other))
    if near:
        return lo + min(near)[1] / FPS, "black"
    first, last = (-0.5, 0.5) if exact else (-2.5, 1.5) if kind == "start" else (-2.2, 2.5)
    near = [(abs(c - ref), c) for c in cuts if first <= (c - ref) / FPS <= last]
    return (lo + min(near)[1] / FPS, "cut") if near else (t, plain)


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

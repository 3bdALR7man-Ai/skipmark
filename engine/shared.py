"""Where the closing sequence begins, from the picture it shares with the neighbour episodes.

The closing sequence shows the same pictures in every episode of a season; the story never does. Two episodes are lined up by the
end music they share, and the first moment from which their pictures stay equal is the end of the story. This tells a real closing
card from a sign, a screen or a programme logo inside the last scene.
"""
import numpy as np

import media
from intro import STEP, compare

FPS, W, H = 5, 64, 36
PLAY = 2                         # frames of play when lining up two episodes (one audio step is 0.12 s)
GAP = 5                          # unequal frames bridged inside one equal stretch
HOLD = 3.0                       # seconds the pictures must stay equal
LEAD = 15                        # seconds looked at before the shared music starts
LONGEST = 240                    # seconds of picture read at most
FLAT = 4.0                       # grey spread below which a frame is plain (black)
PARTNERS = 3


def grab(path, start, length):
    fs = list(media.frames(path, start, length, FPS, W, H, gray=True))
    return np.stack(fs) if fs else np.zeros((0, H, W), np.uint8)


def alike(a, b):
    """Frame by frame: the same picture? Uses the pattern, so two dark scenes are not equal just for being dark."""
    a, b = (x.reshape(len(x), -1).astype(np.float32) for x in (a, b))
    ma, mb, sa, sb = a.mean(1), b.mean(1), a.std(1), b.std(1)
    corr = ((a - ma[:, None]) * (b - mb[:, None])).mean(1) / np.maximum(sa * sb, 1e-6)
    near = np.abs(ma - mb) <= 12
    return near & np.where((sa < FLAT) & (sb < FLAT), True, corr >= 0.85)


def first_equal(same):
    """Index where the first equal stretch of at least HOLD seconds begins, or None. A stretch open at index 0 has no known start."""
    hit = np.nonzero(same)[0]
    if not len(hit):
        return None
    for part in np.split(hit, np.nonzero(np.diff(hit) > GAP)[0] + 1):
        length = part[-1] - part[0] + 1
        if length >= HOLD * FPS and len(part) >= 0.8 * length:
            return int(part[0]) if part[0] > 0 else None
    return None


def black_before(clip, slack=2):
    """How many frames before the end of the clip its closing black gap begins, 0 without one.
    slack: the picture that follows the gap may already be in the last frames."""
    dark = [np.percentile(f, 98) < 28 for f in clip[::-1]]
    n = next((k for k, d in enumerate(dark[:slack + 1]) if d), None)
    if n is None:
        return 0
    while n < len(dark) and dark[n]:
        n += 1
    return n


def line_up(me, near, guess):
    """[(file, shift, start of the shared music)] for the neighbours whose end audio covers `guess`. me, near: (offset, fingerprint)."""
    off, a = me
    out = []
    for f, off_b, b in near:
        best = None
        for (s, e), (s2, _) in zip(*compare(a, b)):
            if off + e * STEP >= guess + 5 and off + s * STEP <= guess + 30 and (best is None or e - s > best[0]):
                best = (e - s, (off_b + s2 * STEP) - (off + s * STEP), off + s * STEP)
        if best:
            out.append((f, best[1], best[2]))
        if len(out) == PARTNERS:
            break
    return out


def shared_start(path, dur, me, near, guess):
    """(start in seconds, [(file, shift)]) or None when fewer than two neighbours agree."""
    pairs = line_up(me, near, guess)
    if len(pairs) < 2:
        return None
    music = float(np.median([m for _, _, m in pairs]))
    hi = min(dur, max(guess + 10, music + 45))
    lo = max(0.0, music - LEAD, hi - LONGEST)
    mine = grab(path, lo, hi - lo)
    votes = []
    for f, shift, _ in pairs:
        if lo + shift - PLAY / FPS < 0:
            continue
        other = grab(f, lo + shift - PLAY / FPS, hi - lo + 2 * PLAY / FPS)
        n = min(len(mine), len(other) - 2 * PLAY)
        if n < HOLD * FPS:
            continue
        k = first_equal(np.any([alike(mine[:n], other[p:p + n]) for p in range(2 * PLAY + 1)], axis=0))
        if k is not None:
            votes.append(lo + k / FPS)
    if len(votes) < 2:
        return None
    at = float(np.median(votes))
    if sum(abs(v - at) <= 1.0 for v in votes) < 2:
        return None
    # The story ends where the picture goes black, and that gap can be longer in one episode than in another.
    lo = max(0.0, at - 6)
    at -= black_before(grab(path, lo, at - lo)) / FPS
    return at, [(f, shift) for f, shift, _ in pairs]

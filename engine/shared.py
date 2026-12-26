"""Where the opening and the closing sequence begin, from the picture they share with the neighbour episodes.

The closing sequence shows the same pictures in every episode of a season; the story never does. Two episodes are lined up by the
end music they share, and the first moment from which their pictures stay equal is the end of the story. This tells a real closing
card from a sign, a screen or a programme logo inside the last scene.
"""
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import media
from intro import STEP, compare
from refine import lettered

FPS, W, H = 5, 64, 36
PLAY = 2                         # frames of play when lining up two episodes (one audio step is 0.12 s)
GAP = 5                          # unequal frames bridged inside one equal stretch
HOLD = 3.0                       # seconds the pictures must stay equal
LEAD = 15                        # seconds looked at before the shared music starts
LONGEST = 240                    # seconds of picture read at most
FLAT = 4.0                       # grey spread below which a frame is plain (black)
PARTNERS = 3
OPEN_FPS = 10                    # openings are cut faster than closing titles, so they are read more often


def grab(path, start, length, fps=FPS):
    fs = list(media.frames(path, start, length, fps, W, H, gray=True, bars=True))
    return np.stack(fs) if fs else np.zeros((0, H, W), np.uint8)


def soften(a):
    """Half the size: thin moving shapes that are a fraction of a frame apart in two episodes still count as the same picture."""
    return a.reshape(len(a), a.shape[1] // 2, 2, a.shape[2] // 2, 2).mean(axis=(2, 4))


def alike(a, b, any_tone=False):
    """Frame by frame: the same picture? Uses the pattern, so two dark scenes are not equal just for being dark.
    any_tone: a nearly perfect pattern counts at any brightness (one episode in HDR, the next one not)."""
    a, b = (x.reshape(len(x), -1).astype(np.float32) for x in (a, b))
    ma, mb, sa, sb = a.mean(1), b.mean(1), a.std(1), b.std(1)
    corr = ((a - ma[:, None]) * (b - mb[:, None])).mean(1) / np.maximum(sa * sb, 1e-6)
    near = np.abs(ma - mb) <= 12
    same = near & np.where((sa < FLAT) & (sb < FLAT), True, corr >= 0.85)
    return same | ((sa >= FLAT) & (sb >= FLAT) & (corr >= 0.97)) if any_tone else same


def first_equal(same, fps=FPS):
    """Index where the first equal stretch of at least HOLD seconds begins, or None. A stretch open at index 0 has no known start."""
    hit = np.nonzero(same)[0]
    if not len(hit):
        return None
    for part in np.split(hit, np.nonzero(np.diff(hit) > GAP * fps // FPS)[0] + 1):
        length = part[-1] - part[0] + 1
        if length >= HOLD * fps and len(part) >= 0.8 * length:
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


def equal_frames(path, pairs, lo, length, fps=FPS, soft=False):
    """For each (file, shift): which frames from `lo` on show the same picture in both episodes."""
    play = PLAY * fps // FPS
    ready = soften if soft else np.asarray
    wanted = [(path, lo, length)] + [(f, lo + shift - PLAY / FPS, length + 2 * PLAY / FPS) for f, shift in pairs if lo + shift - PLAY / FPS >= 0]
    with ThreadPoolExecutor(len(wanted)) as pool:          # all episodes are read side by side
        mine, *others = pool.map(lambda w: ready(grab(*w, fps)), wanted)
    out = []
    for other in others:
        n = min(len(mine), len(other) - 2 * play)
        if n >= HOLD * fps:
            out.append(np.any([alike(mine[:n], other[p:p + n], any_tone=soft) for p in range(2 * play + 1)], axis=0))
    return out


def opening_pairs(a, near, at):
    """[(file, shift)] for the neighbours that share the sound around second `at`. near: (file, fingerprint)."""
    out = []
    for f, b in near:
        fit = [(e - s, s2 - s) for (s, e), (s2, _) in zip(*compare(a, b)) if s * STEP - 4 <= at <= e * STEP + 4]
        if fit:
            out.append((f, max(fit)[1] * STEP))
        if len(out) == PARTNERS:
            break
    return out


def agreed(votes, asked):
    """The common answer, or None when fewer than two or fewer than half of the neighbours have one, or they do not agree."""
    if len(votes) < 2 or 2 * len(votes) < asked:
        return None
    at = float(np.median(votes))
    return at if sum(abs(v - at) <= 1.0 for v in votes) >= min(2, len(votes)) else None


def opening_start(path, at, pairs):
    """First second from which the picture is the same in every episode, near the start of the shared sound, or None.
    The sound alone can begin a little inside the story (a hum, a last note) or a little after the first title."""
    lo = max(0.0, at - 8)
    firsts = [first_equal(same, OPEN_FPS) for same in equal_frames(path, pairs, lo, at + 10 - lo, OPEN_FPS, soft=True)]
    found = agreed([lo + k / OPEN_FPS for k in firsts if k is not None], len(pairs))
    return found if found is not None and found <= at + 4.5 else None


def last_equal(same, fps=FPS, near=None):
    """Index just after the equal stretch (at least HOLD seconds) around `near`, or None.
    Pictures that are equal again after a scene of their own are not followed: that scene is story."""
    hit = np.nonzero(same)[0]
    if not len(hit):
        return None
    parts = []
    for part in np.split(hit, np.nonzero(np.diff(hit) > GAP * fps // FPS)[0] + 1):
        length = part[-1] - part[0] + 1
        if length >= HOLD * fps and len(part) >= 0.8 * length:
            parts.append((int(part[0]), int(part[-1]) + 1))
    if near is not None:                                   # start with the stretch that was running at `near`
        begun = [k for k, p in enumerate(parts) if p[0] <= near]
        parts = parts[begun[-1]:] if begun else [p for p in parts if p[0] <= near + 1.5 * fps][:1] + parts[1:]
        if parts and not begun and parts[0][0] > near + 1.5 * fps:
            return None
    end = None
    for first, last in parts:
        if end is not None and first > end + 1.5 * fps:
            break
        end = last
    return end


def opening_last(path, at, pairs):
    """Last second at which the picture is still the same in every episode, from the end of the shared sound on, or None.
    The titles can go on long after the sound differs (a song with other words in every episode), so it reads on while they do."""
    lo, hi, found, wide = max(0.0, at - 10), at + 8, None, False
    while hi - at <= LONGEST:
        near = ((at if found is None else found) - lo) * OPEN_FPS
        lasts = [last_equal(same, OPEN_FPS, near) for same in equal_frames(path, pairs, lo, hi - lo, OPEN_FPS, soft=True)]
        now = agreed([lo + k / OPEN_FPS for k in lasts if k is not None], len(pairs))
        if now is None:
            if found is None and not wide:             # the music may have run on over the first scene: look further back
                lo, wide = max(0.0, at - 20), True
                continue
            break
        found = now
        if found < hi - 1.5:
            break
        lo, hi = hi - 5, hi + 30
    if found is None:
        return None
    # Black is the same in every episode too, but it is not a title: go back to the last lettering or picture they share.
    lo = max(0.0, min(at, found) - 10)
    wanted = [(path, lo)] + [(f, lo + shift) for f, shift in pairs if lo + shift >= 0]
    with ThreadPoolExecutor(len(wanted)) as pool:
        mine, *others = pool.map(lambda w: lettered(*w, found - lo, FPS), wanted)
    votes = np.zeros(len(mine), dtype=int)
    for o in others:
        if len(o):
            o = np.convolve(o > 0, np.ones(2 * PLAY + 1), "same") > 0
            n = min(len(o), len(votes))
            votes[:n] += o[:n]
    alone = (mine == 1) & (votes < 2)                      # lettering on black that only this episode has ("July 1945") is story
    for k in range(int((at - lo) * FPS), len(mine) - 2):
        if alone[k:k + 3].all():
            mine = mine[:k]
            break
    both = np.nonzero((mine > 0) & (votes[:len(mine)] >= 2))[0]
    return min(found, lo + (both[-1] + 1) / FPS) if len(both) else None


def own_picture(path, start, end):
    """Does this episode show pictures for a second or more between the last shared one and `end`? Then the music plays over story."""
    return end - start > 1 and int((lettered(path, start, end - start, FPS) == 2).sum()) >= FPS


def black_until(path, start, end):
    """No picture between the end of the music and `end`: the opening went out with the music and only black follows."""
    return int((lettered(path, start + 0.3, end - start - 0.3, FPS) == 2).sum()) <= 1


def same_opening(path, start, end, pairs):
    """Does the shared sound come with the same picture? Music that returns under a different scene in every episode is story."""
    half = min(end - start, 40.0) / 2
    middle = (start + end) / 2
    shares = [float(same.mean()) for same in equal_frames(path, pairs, middle - half, 2 * half, soft=True)]
    return sum(v >= 0.25 for v in shares) >= 2


def shared_start(path, dur, me, near, guess):
    """(start in seconds, [(file, shift)]) or None when fewer than two neighbours agree."""
    pairs = line_up(me, near, guess)
    if len(pairs) < 2:
        return None
    music = float(np.median([m for _, _, m in pairs]))
    hi = min(dur, max(guess + 10, music + 45))
    lo = max(0.0, music - LEAD, hi - LONGEST)
    firsts = [first_equal(same) for same in equal_frames(path, [(f, shift) for f, shift, _ in pairs], lo, hi - lo)]
    votes = [lo + k / FPS for k in firsts if k is not None]
    if len(votes) < 2:
        return None
    at = float(np.median(votes))
    if sum(abs(v - at) <= 1.0 for v in votes) < 2:
        return None
    # The story ends where the picture goes black, and that gap can be longer in one episode than in another.
    lo = max(0.0, at - 6)
    at -= black_before(grab(path, lo, at - lo)) / FPS
    return at, [(f, shift) for f, shift, _ in pairs]

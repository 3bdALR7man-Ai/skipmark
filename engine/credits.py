"""End credits.

find_credits() returns what plex_credits.detect() finds, unchanged: the same method Plex uses, and no marker when it finds none.

refined_credits() is optional (--refine) and goes further than Plex:
1. it starts from the same answer, or from the closing music when there is none;
2. around that point the picture is read again once per second and the start is moved to the first real credit card:
   - text that also sits in the same place in the middle of the episode is a channel logo and is ignored;
   - a small, weak patch of "text" is ignored (clothes, walls, props);
   - the walk goes over short gaps between cards, and stops at story.
3. shared.shared_start() checks that against the neighbours: the closing sequence shows the same picture in every episode;
4. refine.snap() puts the result on the cut or on the black gap.
"""
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np

import media
from plex_credits import detect, scores
from refine import snap
from shared import shared_start

W, H = 640, 360
MAP_W, MAP_H = 160, 88           # size of the text map
PICTURE = int(MAP_H * 0.76)      # rows below this belong to subtitles
CARD = 24                        # text cells that make a frame a credit card
FAINT = 6                        # fewer cells still count next to a card (first name scrolling in)
CARD_ENT = 0.45                  # below this the frame is a plain card or black
BLACK_ENT = 0.1                  # below this the frame is black
BRIDGE = 12                      # seconds allowed between two cards
CUT = 20                         # picture change (0-255) that counts as a hard cut
MAX_CUTS = 2                     # more cuts than this between two texts: the earlier one is a sign in the story
MAX_BACK = 600.0
ROLL = 8                         # seconds: shorter text with a scene after it may be a sign in the story
CHUNK = 20                       # seconds read at a time


def entropy(img):
    p = np.bincount(img.ravel(), minlength=256).astype(np.float64)
    p = p[p > 0] / p.sum()
    return float(-(p * np.log(p)).sum() / np.log(256))


def text_map(img):
    """Boolean map of where the picture holds text, subtitles excluded."""
    m = scores(cv2.dnn.blobFromImage(img, 1.0, (W, 352), (123.68, 116.78, 103.94), True, False)) >= 0.9
    m[PICTURE:] = False
    return m


def logo_mask(path, dur, samples=16):
    """Places that hold text again and again through the body of the episode: channel logos and watermarks."""
    seen = np.zeros((MAP_H, MAP_W), dtype=np.int32)
    with ThreadPoolExecutor(4) as pool:                    # reading side by side, the text model one picture at a time
        for f in pool.map(lambda q: next(iter(media.frames(path, dur * q, 1.0, 1, W, H)), None), np.linspace(0.15, 0.75, samples)):
            if f is not None:
                seen += text_map(f)
    return grow(seen >= max(3, samples // 5), 3)


def grow(mask, by):
    return cv2.dilate(mask.astype(np.uint8), np.ones((2 * by + 1, 2 * by + 1), np.uint8)).astype(bool) if mask.any() else mask


class Tape:
    """One reading per second (text cells, entropy, change since the previous second), fetched in chunks and kept."""

    def __init__(self, path, dur, logo):
        self.path, self.dur, self.logo, self.data = path, dur, logo, {}

    def read(self, lo, hi):
        """{second: reading} for the seconds that are not known yet."""
        lo, hi = max(0, int(lo)), int(min(hi, self.dur))
        got, before = {}, None
        if all(t in self.data for t in range(lo, hi)):
            return got
        for k, f in enumerate(media.frames(self.path, max(0, lo - 1), hi - max(0, lo - 1), 1, W, H)):
            t = max(0, lo - 1) + k
            small = cv2.resize(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), (64, 36), interpolation=cv2.INTER_AREA).astype(np.int16)
            if t >= lo and t not in self.data:
                jump = 0.0 if before is None else float(np.abs(small - before).mean())
                got[t] = (int((text_map(f) & ~self.logo).sum()), entropy(f), jump)
            before = small
        return got

    def load(self, lo, hi):
        self.data.update(self.read(lo, hi))

    def at(self, t):
        if t not in self.data and 0 <= t < self.dur:
            block = t // CHUNK * CHUNK
            self.load(block, block + CHUNK)
        return self.data.get(t, (0, 1.0, 0.0))

    def fetch(self, lo, hi):
        """Read a long stretch side by side: the same chunks at() would read one after the other, kept in the same order.
        A chunk can deliver one second too many, and then the earlier chunk counts, so the readings are the same.
        After a chunk that fails nothing more is started, and everything from there on is left to at(): it reads one chunk after
        the other, only what is really needed, and reports the fault. So a damaged file or a lost drive is not tried chunk by chunk."""
        failed = []

        def attempt(block):
            try:
                return None if failed else self.read(block, block + CHUNK)
            except Exception:
                failed.append(block)
                return None
        blocks = sorted({t // CHUNK * CHUNK for t in range(int(lo), int(hi)) if t not in self.data and 0 <= t < self.dur})
        with ThreadPoolExecutor(4) as pool:
            for got in list(pool.map(attempt, blocks)):
                if got is None:
                    break
                for t, reading in got.items():
                    self.data.setdefault(t, reading)


def walk_back(path, start):
    """Small dense rolls on a plain card start long before the first detector notices them: follow the plain cards back."""
    seen, t, stop = [], start, False
    while not stop and start - t < MAX_BACK and t > 0:
        lo = max(0.0, t - 60)
        fs = [f for f in media.frames(path, lo, t - lo, 0.5, W, H)]
        if not fs:
            break
        for k in range(len(fs) - 1, -1, -1):
            seen.append((lo + k * 2.0, fs[k].copy() if entropy(fs[k]) <= CARD_ENT else None))
            if len(seen) >= 3 and all(f is None for _, f in seen[-3:]):      # 6 s of story ends the walk
                stop = True
                break
        t = lo
    cards = [(at, f) for at, f in seen if f is not None]
    if len(cards) < 3:
        return start
    sample = cards[::max(1, len(cards) // 40)]
    texty = [at for at, f in sample if text_map(f).sum() >= 4]
    if len(texty) < 2 or len(texty) < 0.3 * len(sample):
        return start                                   # a dark scene, not a roll
    first = lead = min(texty)
    for at, f in seen:                                 # include the black gap that leads into the first card
        if at < lead and lead - at <= 2.1 and f is not None and first - at <= 6:
            lead = at
    return lead


def steady(tape, t):
    """A credit card stays for more than one reading; a flicker of text on a face or a prop does not."""
    return tape.at(t)[0] >= CARD and max(tape.at(t - 1)[0], tape.at(t + 1)[0]) >= CARD


def has_card(tape, a, b, need=3):
    """Names that keep coming: `need` readings with text on a plain card within 20 seconds, or twice as many over a picture,
    because a sign in the story stays for some seconds too. Black, a dark shot or music alone prove nothing."""
    hits = [t for t in range(int(a), int(b)) if steady(tape, t)]
    for k, t in enumerate(hits):
        near = [x for x in hits[k:] if x < t + 20]
        if len(near) >= 2 * need or sum(tape.at(x)[1] <= CARD_ENT for x in near) >= need:
            return True
    return False


def story_cut(tape, t):
    """A hard cut to a full picture without any text. Names over a montage keep some text on screen between the cuts."""
    cells, ent, jump = tape.at(t)
    return jump >= CUT and ent > CARD_ENT and cells < FAINT


def follow_music(tape, card, runs):
    """Text inside a scene (a map, a letter) can look like credits. When the closing music shared with the neighbours starts
    a little later and the story clearly goes on until then, use the card that belongs to the music."""
    if any(abs(a - card) <= 20 or a <= card <= b for a, b, _ in runs):
        return card
    music = next((a for a, _, share in runs if share >= 0.6 and 20 < a - card <= 120), None)
    if music is None:
        return card
    later = first_card(tape, music, max_cuts=0)        # the music marks the place, so the first story cut ends the walk
    if not has_card(tape, later, later + 40, need=6):
        return card                                    # only music there, no credits
    cuts = sum(story_cut(tape, t) for t in range(int(card) + 1, int(later)))
    return later if later > card and cuts >= 2 else card


def shot_start(tape, first, limit=6):
    """The title often fades in over its own background: go back to the cut that opened that shot."""
    calm = []
    for t in range(first, max(0, first - limit) - 1, -1):
        jump = tape.at(t)[2]
        if jump >= 15 and jump >= 2.5 * (np.median(calm) if calm else 0):
            return t
        calm.append(jump)
    return first


def first_card(tape, start, reach=40, max_cuts=MAX_CUTS):
    """Second of the first credit card in the sequence around `start`.

    reach: how far ahead the first card may be. max_cuts: story cuts allowed between two cards of one sequence.
    """
    begin = int(start)
    # The first detector can fire a little early on a prop or a logo: move on to the first real card.
    # A plain card right there is already the start, even when its lettering is too unusual for the text model.
    ahead = next((t for t in range(begin, begin + 3) if tape.at(t)[1] <= CARD_ENT), None)
    if ahead is None:
        ahead = next((t for t in range(begin, begin + reach) if steady(tape, t)), None)
    if ahead is None:
        return start
    first, t, black, story, cuts = ahead, ahead - 1, 0, 0, 0
    while t >= max(0, start - MAX_BACK):
        ent = tape.at(t)[1]
        if steady(tape, t):
            if cuts > max_cuts:
                break
            first, black, story, cuts = t, 0, 0, 0
        elif ent <= BLACK_ENT:
            black += 1
        else:
            story += 1
            cuts += story_cut(tape, t)
        # Story on the far side of a black gap is the end of the episode, so signs in it are not followed.
        if first - t > BRIDGE or (black >= 2 and story > 2):
            break
        t -= 1
    # The first name fades or scrolls in: follow the faint text that touches the first card.
    t = touch = first - 1
    while t >= 0 and touch - t < 3 and tape.at(t)[0] >= FAINT:
        first = t
        t -= 1
    if tape.at(first)[1] > CARD_ENT:                   # a card on black has no background shot of its own
        first = shot_start(tape, first)
    # The plain or black gap that leads into the card belongs to the credits.
    t = touch = first - 1
    while t >= 0 and touch - t < BRIDGE and tape.at(t)[1] <= (CARD_ENT if touch - t < 3 else BLACK_ENT):
        first = t
        t -= 1
    return float(first)


def find_credits(path, dur):
    segments = detect(path, dur)["segments"]
    if not segments:
        return None
    start, end = segments[-1]                          # a scene after the credits gives two; the last one ends the video
    return {"start": round(float(start), 3), "end": round(float(end), 3), "confidence": "high", "method": "plex-style",
            "segments": [[round(float(a), 3), round(float(b), 3)] for a, b in segments]}


def same_text(path, at, partners, logo):
    """Do at least half of the neighbours show text in the same places at the same moment? Then the card is a real one
    (a title over the last picture of each episode), not a sign in the story."""
    agree = 0
    mine = [text_map(f) & ~logo for f in media.frames(path, at + 0.5, 3.0, 1, W, H)]
    for f, shift in partners:
        theirs = [grow(text_map(x), 2) for x in media.frames(f, at + shift + 0.5, 3.0, 1, W, H)]
        agree += any(m.sum() >= CARD and (m & t).sum() >= 0.5 * m.sum() for m, t in zip(mine, theirs))
    return agree >= max(2, len(partners) / 2)


def only_cards(tape, card, at):
    """Nothing but plain cards or black between the two times: the credits already run, and the shared picture is just the
    first card that is the same in every episode (the cast before it changes)."""
    span = range(int(card) + 1, int(at))
    return len(span) > 0 and all(tape.at(t)[1] <= CARD_ENT for t in span)


def closing_picture(path, dur, me, near, guess, card, logo):
    """Start of the shared closing sequence when it is a better answer than `card`, else None."""
    found = shared_start(path, dur, me, near, guess)
    if found is None:
        return None
    at, partners = found
    if at > card + 0.5 and (only_cards(Tape(path, dur, logo), card, at) or same_text(path, card, partners, logo)):
        return None
    t, _ = snap(path, at, "start", dur)
    return t if abs(t - at) <= 0.6 else at


def story(tape, t):
    return tape.at(t)[0] < FAINT and tape.at(t)[1] > CARD_ENT


def written(tape, t):
    """Text in two readings running, also when it is hard to read."""
    return min(tape.at(t)[0], max(tape.at(t - 1)[0], tape.at(t + 1)[0])) >= FAINT


def next_card(tape, start, end):
    """First name after a scene, or None. Names that are never clear count from ROLL seconds on; less may be a sign in the story."""
    clear = next((t for t in range(int(start), int(end)) if steady(tape, t)), None)
    faint = [t for t in range(int(start), int(end) if clear is None else clear) if written(tape, t)]
    return faint[0] if len(faint) >= ROLL else clear


def first_scene(tape, start, end, dur, weak=1, least=6):
    """First second of a scene after the first name, or None: `least` seconds of picture without text, 4 when no text comes after it.
    `weak` readings in it may say something else (a flicker of text, a dim picture). A pause between two names can look the same.
    The marker stops there too: then some names stay on screen, but no story is skipped."""
    closing = end >= dur - 1
    if closing:                                        # up to the last picture that could be read, without the black that closes the file
        tape.at(int(dur) - 1)
        end = max((t for t in tape.data if t >= dur - CHUNK), default=int(end) - 1) + 1
        while end - 1 > start and tape.at(end - 1)[0] < FAINT and tape.at(end - 1)[1] <= BLACK_ENT:
            end -= 1
    span = range(int(start), int(end))
    tape.fetch(span.start, span.stop)                  # all of it is needed in the next line
    text = max((t for t in span if tape.at(t)[0] >= FAINT), default=-1)
    begin, run = span.start, 0
    for t in span:                                     # a picture before the first name is its background; plain cards may be unreadable names
        run = 0 if story(tape, t) else run + 1
        if written(tape, t) or run == ROLL:
            begin = t
            break
    first, misses = None, []
    for t in range(begin, span.stop):
        if steady(tape, t):
            if first is not None and t - first >= least:      # the weak reading was the last one of the scene
                return float(first)
            first, misses = None, []
            continue
        if story(tape, t):
            first = t if first is None else first
        elif first is not None:
            misses.append(t)
            if len(misses) > weak:                     # one too many: the scene can only have begun after the oldest of them
                first = misses.pop(0) + 1
                while misses and misses[0] == first:
                    first = misses.pop(0) + 1
                first = first if first <= t else None
        last = closing and t == span.stop - 1
        if first is not None and (last or story(tape, t)) and t - first + 1 >= (4 if last or t > text else least):
            return float(first)
    return None


def refined_credits(path, dur, runs, me=None, near=()):
    """runs: stretches of end audio shared with the neighbours, as (start, end, share).
    me: (offset, fingerprint) of this file's end audio. near: (file, offset, fingerprint) of each neighbour."""
    base = detect(path, dur)
    raw, end, method, music = None, dur, "picture", 0.0
    if base["segments"]:
        raw, end = base["segments"][-1]
        start = walk_back(path, raw)
        if start < raw:
            method += "+walk-back"
    else:
        late = [r for r in runs if r[2] >= 0.6 and r[0] > dur * 0.8]
        if not late:
            return None
        start, music, _ = late[-1]
        method, end = "audio", dur if dur - music < 15 else music
    logo = logo_mask(path, dur)
    tape = Tape(path, dur, logo)
    card = first_card(tape, start, 40 if raw is not None else 90)
    if raw is None:                                    # a dark shot where the music starts is not the card
        text = next((t for t in range(int(card), int(music) + 3) if steady(tape, t)), None)
        if text is not None and text - card > BRIDGE:
            card = first_card(tape, text)
    if abs(card - start) > 1:
        method += "+cards"

    def finish(card, method, end, alone=False):
        """alone: only the music speaks for this place, so without a shared picture it takes a real roll of names."""
        shared = closing_picture(path, dur, me, near, raw if raw is not None else start, card, logo) if me and len(near) >= 2 else None
        alone = alone and shared is None
        if raw is None and alone and card > music:
            return None
        t, why = snap(path, card, "start", dur) if shared is None else (shared, "shared picture")
        if end - t < 3 and has_card(tape, t, t + 20):
            end = dur
        begin = t, why
        for weak in (1, 0):                            # names that are hard to read look like a scene with weak readings: look again
            parts, (t, why) = [], begin
            while True:                                # a sign, or one name before a long pause: go on to the next card
                scene = first_scene(tape, t, end, dur, weak)
                stop = end if scene is None else scene
                parts.append((stop - t, t, stop, why))
                after = None if scene is None or stop - t >= ROLL else next_card(tape, scene, end)
                if after is None:
                    break
                t, why = snap(path, after, "start", dur)
                t = max(t, scene)
            length, t, stop, why = max(parts, key=lambda p: p[0])
            if length >= 3 or alone:
                break
        if length < (ROLL if alone else 3):
            return None                                # a card of a moment with the story going on after it
        if alone:                                      # the same music may play under a scene with a sign or two
            span = range(int(t), int(stop))
            names = sum(steady(tape, x) for x in span)
            if names < ROLL or sum(steady(tape, x) or tape.at(x)[1] <= CARD_ENT for x in span) < 0.6 * len(span):
                return None
        agree = any(abs(r[0] - t) <= 20 or r[0] <= t <= r[1] for r in runs)
        return {"start": round(float(t), 3), "end": round(float(stop), 3),
                "confidence": "high" if agree and raw is not None and len(parts) == 1 else "medium",
                "method": f"{method}+{why}", "plex_style": raw}

    later = follow_music(tape, card, runs) if raw is not None else card
    got = (later > card and finish(later, method + "+music", dur, alone=True)) or finish(card, method, end, alone=raw is None)
    return got or (finish(float(raw), "picture", end) if raw is not None and card < raw - 1 else None)

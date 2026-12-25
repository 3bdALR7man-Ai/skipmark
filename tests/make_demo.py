"""Make a small invented season (drawn pictures, generated sound) for trying SkipMark without real episodes.

Usage: python make_demo.py <folder>
Writes <folder>/Sand City/Season 01/Sand City S01E01..04.mkv and <folder>/truth.json with the exact times.
Needs an ffmpeg with drawtext (set FFMPEG if the first one found has none).
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import wave
from concurrent.futures import ProcessPoolExecutor

import cv2
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "engine"))
from media import FFMPEG  # noqa: E402

W, H, FPS, RATE = 768, 432, 10, 22050
INTRO, CREDITS, TOTAL = 40, 44, 420
FONTS = [os.environ.get("DEMO_FONT"), r"C:\Windows\Fonts\tahomabd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
TITLE = [("مدينة الرمال", 74, "0xE8B45A", 150), ("مسلسل تجريبي", 28, "white", 265)]
CARDS = [TITLE,
         [("تأليف", 26, "0xE8B45A", 150), ("فلان الفلاني", 48, "white", 200)],
         [("إخراج", 26, "0xE8B45A", 150), ("علّان العلاني", 48, "white", 200)],
         [("تصوير", 24, "0xE8B45A", 70), ("فلان بن فلان", 36, "white", 105), ("مونتاج", 24, "0xE8B45A", 185),
          ("علّان بن علّان", 36, "white", 220), ("موسيقى", 24, "0xE8B45A", 300), ("فلان الثاني", 36, "white", 335)]]


def card(lines, folder):
    """White-on-black picture of the lines; ffmpeg shapes the Arabic letters."""
    draw = []
    for k, (text, size, color, y) in enumerate(lines):
        with open(os.path.join(folder, f"{k}.txt"), "w", encoding="utf-8", newline="") as f:
            f.write(text)
        draw.append(f"drawtext=fontfile=font.ttf:textfile={k}.txt:fontsize={size}:fontcolor={color}:x=(w-text_w)/2:y={y}")
    r = subprocess.run([FFMPEG, "-v", "error", "-y", "-f", "lavfi", "-i", f"color=black:s={W}x{H}:d=1:r=1", "-vf", ",".join(draw),
                        "-frames:v", "1", "card.png"], cwd=folder, capture_output=True, text=True)
    img = cv2.imdecode(np.fromfile(os.path.join(folder, "card.png"), np.uint8), cv2.IMREAD_COLOR) if not r.returncode else None
    if img is None:
        raise RuntimeError("drawtext failed: " + r.stderr[-300:])
    return img


class Scene:
    """Night or dusk desert with moving dunes."""

    def __init__(self, seed):
        r = np.random.default_rng(seed)
        top, low = r.integers(10, 90, 3), r.integers(70, 230, 3)
        ramp = np.linspace(0, 1, H)[:, None, None]
        self.sky = np.repeat(top * (1 - ramp) + low * ramp, W, axis=1) + r.normal(0, 5, (H, W, 1))
        cv2.circle(self.sky, (int(r.integers(80, W - 80)), int(r.integers(50, 140))), int(r.integers(18, 42)), (215, 235, 250), -1)
        x = np.arange(4 * W)
        self.dunes = []
        for k in range(3):
            line = H * (0.55 + 0.14 * k) + sum(r.uniform(6, 26) * np.sin(x / r.uniform(60, 260) + r.uniform(0, 6)) for _ in range(3))
            self.dunes.append((line, low * (0.62 - 0.17 * k), r.uniform(8, 26) * (k + 1)))
        self.grain = r.normal(0, 4, (H, W, 1))

    def draw(self, t):
        img = self.sky.copy()
        rows = np.arange(H)[:, None]
        for line, color, speed in self.dunes:
            a = int(t * speed) % (3 * W)
            img[rows >= line[a:a + W][None, :]] = color
        return np.clip(img + self.grain, 0, 255).astype(np.uint8)


def tune(seed, seconds):
    r = np.random.default_rng(seed)
    out = np.zeros(int(seconds * RATE), np.float32)
    scale = 220 * 2 ** (np.array([0, 1, 4, 5, 7, 8, 11, 12, 13, 16]) / 12)
    n = int(0.3 * RATE)
    t = np.arange(n) / RATE
    for k in range(0, len(out) - n, n):
        for f in r.choice(scale, 2, replace=False):
            out[k:k + n] += (np.sin(2 * np.pi * f * t) + 0.4 * np.sin(4 * np.pi * f * t)) * np.exp(-3 * t) * 0.22
    return out


def episode(job):
    number, folder = job
    start = 18 + 9 * number                    # the opening sits at a different time in every episode
    end, roll = start + INTRO, TOTAL - CREDITS
    tmp = tempfile.mkdtemp(prefix="demo-", dir=os.environ.get("TMPDIR"))
    try:
        shutil.copy(next(f for f in FONTS if f and os.path.isfile(f)), os.path.join(tmp, "font.ttf"))
        cards = [card(c, tmp) for c in CARDS]
        sound = np.concatenate([tune(100 + number, start), tune(1, INTRO), tune(200 + number, roll - end), tune(2, CREDITS)])
        with wave.open(os.path.join(tmp, "a.wav"), "wb") as f:
            f.setnchannels(1)
            f.setsampwidth(2)
            f.setframerate(RATE)
            f.writeframes((np.clip(sound, -1, 1) * 30000).astype("<i2").tobytes())
        out = os.path.join(folder, f"Sand City S01E{number:02d}.mkv")
        p = subprocess.Popen([FFMPEG, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                              "-i", os.path.join(tmp, "a.wav"), "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-pix_fmt", "yuv420p",
                              "-g", "20", "-c:a", "aac", "-b:a", "96k", "-shortest", out], stdin=subprocess.PIPE)
        now, scene = None, None
        for i in range(TOTAL * FPS):
            t = i / FPS
            if t >= roll:
                img = cards[min(len(cards) - 1, int((t - roll) / (CREDITS / len(cards))))]
            else:
                opening = start <= t < end
                key = (7, int((t - start) // 5)) if opening else (1000 * number, int(t // 7), t >= end)
                if key != now:
                    now, scene = key, Scene(abs(hash(key)) % 2**32)
                img = scene.draw(t - start if opening else t)
                if opening and t - start > INTRO - 9:
                    img = cv2.add((img * 0.45).astype(np.uint8), cards[0])
            p.stdin.write(img.tobytes())
        p.stdin.close()
        if p.wait():
            raise RuntimeError("encoding failed")
        return {"file": os.path.basename(out), "intro": [start, end], "credits": roll}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    root = os.path.abspath(sys.argv[1])
    season = os.path.join(root, "Sand City", "Season 01")
    os.makedirs(season, exist_ok=True)
    with ProcessPoolExecutor(4) as pool:
        truth = list(pool.map(episode, [(n, season) for n in range(1, 5)]))
    with open(os.path.join(root, "truth.json"), "w", encoding="utf-8") as f:
        json.dump(truth, f, indent=1)
    print(json.dumps(truth))

"""ffmpeg access: locate the programs, read durations, decode small frames."""
import os
import re
import shutil
import subprocess
import threading

import numpy as np


def _find_ffmpeg():
    """FFMPEG variable, then the copy shipped with Emby or Jellyfin, then PATH."""
    places = [os.environ.get("FFMPEG")]
    if os.name == "nt":
        places += [os.path.expandvars(r"%APPDATA%\Emby-Server\system\ffmpeg.exe"),
                   os.path.expandvars(r"%ProgramFiles%\Jellyfin\Server\ffmpeg.exe")]
    else:
        places += ["/usr/lib/jellyfin-ffmpeg/ffmpeg"]
    return next((p for p in places if p and os.path.isfile(p)), None) or shutil.which("ffmpeg") or "ffmpeg"


FFMPEG = _find_ffmpeg()
QUIET = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}      # no console window per call on Windows
_beside = os.path.join(os.path.dirname(FFMPEG), "ffprobe" + (".exe" if os.name == "nt" else ""))
FFPROBE = os.environ.get("FFPROBE") or (_beside if os.path.isfile(_beside) else shutil.which("ffprobe") or "ffprobe")


def ffmpeg_problem():
    """What is wrong with ffmpeg on this computer: "missing", "no chromaprint" (cannot find intros), or None."""
    try:
        for tool in (FFPROBE, FFMPEG):
            r = subprocess.run([tool, "-hide_banner", "-muxers"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, **QUIET)
    except OSError:
        return "missing"
    return None if re.search(r"\bchromaprint\b", r.stdout) else "no chromaprint"


def duration_of(path):
    try:
        return _duration(path)
    except FileNotFoundError:
        raise RuntimeError("ffmpeg was not found: install it (or Emby or Jellyfin) and start the engine again") from None


def _duration(path):
    r = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120, **QUIET)
    try:
        return float(r.stdout.strip())
    except ValueError:
        raise RuntimeError("cannot read duration: " + (r.stderr.strip()[-200:] or "ffprobe gave no answer")) from None


def frames(path, start, length, fps, width, height, gray=False, bars=False):
    """Yield frames (height x width [x 3 BGR]) one at a time. GPU decoding first, then CPU.
    bars: keep the shape of the picture and fill up with black, so a cropped file looks like one with black bars."""
    size = width * height * (1 if gray else 3)
    shape = (height, width) if gray else (height, width, 3)
    fit = (f"scale={width}:{height}" if gray and not bars else
           f"scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2")
    sent = 0
    for hw in (["-hwaccel", "auto"], []):
        p = subprocess.Popen([FFMPEG, "-nostdin", "-v", "error", *hw, "-ss", f"{max(0.0, start):.3f}", "-t", f"{length:.3f}",
                              "-i", path, "-map", "0:v:0", "-an", "-sn", "-vf", f"fps={fps},{fit}",
                              "-pix_fmt", "gray" if gray else "bgr24", "-f", "rawvideo", "-"],
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **QUIET)
        got, stuck, ended = 0, [], False
        # a network drive that went away must not hold the engine forever
        late = threading.Timer(300 + 10 * length, lambda p=p, stuck=stuck: (stuck.append(True), p.kill()))
        late.daemon = True
        late.start()
        try:
            while True:
                raw = p.stdout.read(size)
                if len(raw) < size:
                    ended = True
                    break
                got += 1
                if got > sent:                 # the second reading goes on where the first one broke off
                    sent = got
                    yield np.frombuffer(raw, np.uint8).reshape(shape)
        finally:
            p.stdout.close()
            if not ended:
                p.kill()
            p.wait()
            late.cancel()
        if stuck:
            raise RuntimeError("reading the video took too long")
        if got and not p.returncode:
            return
    if p.returncode:
        raise RuntimeError("the video cannot be read, the file may be damaged")

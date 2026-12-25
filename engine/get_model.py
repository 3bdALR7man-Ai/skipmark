"""Download the public EAST text-detection model once (97 MB) and check its fingerprint."""
import hashlib
import os
import sys
import time
import urllib.request

URL = "https://raw.githubusercontent.com/oyyd/frozen_east_text_detection.pb/master/frozen_east_text_detection.pb"
SHA256 = "9b486f3c3eee77b4c8cc91a83892c37026cca7d29b79bf3b93772ccd2db58454"
MODEL = os.environ.get("EAST_MODEL") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "east_public.pb")


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main():
    if os.path.isfile(MODEL) and digest(MODEL) == SHA256:
        print("model: ready")
        return 0
    part = MODEL + ".part"
    print("model: downloading 97 MB ...", flush=True)
    for attempt in range(1, 6):               # the public server is sometimes busy
        try:
            with urllib.request.urlopen(URL, timeout=60) as r, open(part, "wb") as f:
                for block in iter(lambda: r.read(1 << 20), b""):
                    f.write(block)
            break
        except OSError as exc:
            print(f"model: attempt {attempt} failed: {exc}", file=sys.stderr, flush=True)
            if attempt == 5:
                return 1
            time.sleep(3 * attempt)
    if digest(part) != SHA256:
        os.remove(part)
        print("model: wrong fingerprint, file discarded", file=sys.stderr)
        return 1
    os.replace(part, MODEL)
    print("model: ready")
    return 0


if __name__ == "__main__":
    sys.exit(main())

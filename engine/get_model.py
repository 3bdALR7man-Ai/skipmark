"""Download the public EAST text-detection model once (97 MB) and check its fingerprint."""
import hashlib
import http.client
import os
import sys
import time
import urllib.request

# The same file on two servers, taken in turns. installer/skipmark.iss holds the same two addresses.
URLS = ("https://raw.githubusercontent.com/oyyd/frozen_east_text_detection.pb/master/frozen_east_text_detection.pb",
        "https://huggingface.co/aglaia-models/east-text-detection/resolve/cff903006557e88b3b556217b95ef31726015557/frozen_east_text_detection.pb")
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
    for attempt in range(1, 9):               # a public server is sometimes busy
        try:
            with urllib.request.urlopen(URLS[(attempt - 1) % len(URLS)], timeout=60) as r, open(part, "wb") as f:
                for block in iter(lambda: r.read(1 << 20), b""):
                    f.write(block)
            if digest(part) == SHA256:
                os.replace(part, MODEL)
                print("model: ready")
                return 0
            os.remove(part)
            problem = "wrong fingerprint, file discarded"
        except (OSError, http.client.HTTPException) as exc:
            problem = exc
        print(f"model: attempt {attempt} failed: {problem}", file=sys.stderr, flush=True)
        if attempt < 8:
            time.sleep(2 * attempt)
    return 1


if __name__ == "__main__":
    sys.exit(main())

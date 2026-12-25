"""Build SkipMark-Setup.exe on Windows.

Usage: python installer/build.py --version 0.4.0 --plugins <folder with both SkipMark DLLs>
Downloads the embeddable Python and the Inno Setup compiler once, and checks both by fingerprint.
"""
import argparse
import glob
import hashlib
import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PYTHON = ("python.zip", "https://www.python.org/ftp/python/3.13.11/python-3.13.11-embed-amd64.zip", "1ec066fb61ba5e8c73e29e048cd07c26850f74585e3a116005135b31b8004890")
INNO = ("inno.zip", "https://api.nuget.org/v3-flatcontainer/tools.innosetup/6.7.3/tools.innosetup.6.7.3.nupkg", "f780898e402ff80612cc8d9fcb8c6e02932bd1cb4c900ffdaa31f9341cfb49f4")
PLUGINS = ("SkipMark.Emby.dll", "SkipMark.Jellyfin.dll")


def fetch(item, folder):
    name, url, sha = item
    path = os.path.join(folder, name)
    if not os.path.isfile(path):
        os.makedirs(folder, exist_ok=True)
        with urllib.request.urlopen(url, timeout=120) as r, open(path + ".part", "wb") as f:
            shutil.copyfileobj(r, f)
        os.replace(path + ".part", path)
    with open(path, "rb") as f:
        got = hashlib.sha256(f.read()).hexdigest()
    if got != sha:
        raise SystemExit(f"{name}: wrong fingerprint {got}")
    return path


def payload(out, downloads, plugins):
    shutil.rmtree(out, ignore_errors=True)
    python, engine = os.path.join(out, "app", "python"), os.path.join(out, "app", "engine")
    os.makedirs(engine)
    with zipfile.ZipFile(fetch(PYTHON, downloads)) as z:
        z.extractall(python)
    packages = os.path.join(python, "Lib", "site-packages")
    subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "-q", "--no-compile", "--target", packages,
                    "--platform", "win_amd64", "--python-version", "3.13", "--only-binary", ":all:",
                    "-r", os.path.join(ROOT, "requirements.txt")], check=True)
    # compiled files carry the path of the build computer, and the test suites are not needed to run
    for d, subs, _ in os.walk(packages, topdown=False):
        for name in subs:
            if name in ("__pycache__", "tests"):
                shutil.rmtree(os.path.join(d, name))
    shutil.rmtree(os.path.join(packages, "bin"), ignore_errors=True)
    with open(os.path.join(python, "python313._pth"), "w", encoding="ascii", newline="\r\n") as f:
        f.write("python313.zip\n.\nLib\\site-packages\n..\\engine\n")
    for f in glob.glob(os.path.join(ROOT, "engine", "*.py")):
        shutil.copy(f, engine)
    shutil.copy(os.path.join(ROOT, "LICENSE"), os.path.join(out, "app"))
    for name in PLUGINS:
        shutil.copy(os.path.join(plugins, name), out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", required=True)
    ap.add_argument("--plugins", required=True)
    ap.add_argument("--out", default=os.path.join(ROOT, "out"))
    ap.add_argument("--downloads", default=os.path.join(ROOT, "out", "downloads"))
    a = ap.parse_args()
    out = os.path.abspath(a.out)
    payload(os.path.join(out, "payload"), a.downloads, a.plugins)
    inno = os.path.join(out, "inno")
    if not os.path.isdir(inno):
        with zipfile.ZipFile(fetch(INNO, a.downloads)) as z:
            z.extractall(inno)
    subprocess.run([os.path.join(inno, "tools", "ISCC.exe"), "/Qp", f"/DAppVer={a.version}", f"/DPayload={os.path.join(out, 'payload')}",
                    f"/O{out}", os.path.join(HERE, "skipmark.iss")], check=True)
    exe = os.path.join(out, "SkipMark-Setup.exe")
    print(exe, os.path.getsize(exe) >> 20, "MB")


if __name__ == "__main__":
    main()

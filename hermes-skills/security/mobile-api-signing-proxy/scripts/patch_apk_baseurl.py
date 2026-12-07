#!/usr/bin/env python3
"""Repack an APK with same-length byte replacements in libapp.so, then zipalign + sign.

Usage:
  python3 patch_apk_baseurl.py app.apk out.apk \
      'https://api.example.com/v1=http://1.2.3.4/v1' \
      'https://api2.example.com/v1=http://1.2.3.4:80/v1/' \
      --keystore debug.keystore --ks-pass android --alias androiddebugkey

Rules:
  * every OLD and NEW must be the same byte length (Dart AOT strings are
    length-prefixed; changing length corrupts the snapshot).
  * every OLD must exist at least once in lib/*/libapp.so.

The script auto-creates a debug keystore if the path does not exist.
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile


def find_tool(name):
    for pat in (
        "/opt/android-sdk/build-tools/*/" + name,
        os.path.expanduser("~/Android/Sdk/build-tools/*/" + name),
        os.path.expanduser("~/Library/Android/sdk/build-tools/*/" + name),
    ):
        hits = sorted(glob.glob(pat))
        if hits:
            return hits[-1]
    p = shutil.which(name)
    if p:
        return p
    sys.exit(f"{name} not found; install Android SDK build-tools")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("apk")
    ap.add_argument("out")
    ap.add_argument("pairs", nargs="+", help="OLD=NEW (equal byte length)")
    ap.add_argument("--keystore", default="debug.keystore")
    ap.add_argument("--ks-pass", default="android")
    ap.add_argument("--alias", default="androiddebugkey")
    a = ap.parse_args()

    repl = []
    for pair in a.pairs:
        if "=" not in pair:
            sys.exit(f"bad pair (need OLD=NEW): {pair!r}")
        old, new = pair.split("=", 1)
        ob, nb = old.encode(), new.encode()
        if len(ob) != len(nb):
            sys.exit(
                f"length mismatch: {old!r}={len(ob)} bytes vs {new!r}={len(nb)} bytes. "
                "Use a short path alias (e.g. /v) and an nginx rewrite, or leave this URL unpatched."
            )
        repl.append((ob, nb))

    tmp = tempfile.mkdtemp(prefix="apkpatch-")
    with zipfile.ZipFile(a.apk) as z:
        z.extractall(tmp)

    cands = glob.glob(os.path.join(tmp, "lib/*/libapp.so"))
    if not cands:
        sys.exit("libapp.so not found in APK")
    lib = cands[0]
    data = open(lib, "rb").read()

    for ob, nb in repl:
        n = data.count(ob)
        print(f"{ob.decode(errors='replace')!r}: {n} occurrence(s)")
        if n == 0:
            sys.exit(f"pattern not found: {ob!r}")
        data = data.replace(ob, nb)
    open(lib, "wb").write(data)

    meta = os.path.join(tmp, "META-INF")
    for root, _, files in os.walk(meta):
        for f in files:
            if f.upper().endswith((".SF", ".RSA", ".DSA", ".EC", ".MF")):
                os.remove(os.path.join(root, f))

    unsigned = os.path.join(os.path.dirname(tmp), os.path.basename(tmp) + "-unsigned.apk")
    if os.path.exists(unsigned):
        os.remove(unsigned)
    subprocess.run(["zip", "-q", "-r", os.path.abspath(unsigned), "."], cwd=tmp, check=True)

    aligned = os.path.abspath(a.out) + ".aligned"
    subprocess.run([find_tool("zipalign"), "-f", "-p", "4", unsigned, aligned], check=True)

    if not os.path.exists(a.keystore):
        subprocess.run(
            [
                "keytool", "-genkeypair", "-keystore", a.keystore, "-alias", a.alias,
                "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000",
                "-storepass", a.ks_pass, "-keypass", a.ks_pass,
                "-dname", "CN=Android Debug,O=Android,C=US",
            ],
            check=True,
        )

    subprocess.run(
        [
            find_tool("apksigner"), "sign",
            "--ks", a.keystore, "--ks-pass", f"pass:{a.ks_pass}",
            "--key-pass", f"pass:{a.ks_pass}", "--ks-key-alias", a.alias,
            "--out", a.out, aligned,
        ],
        check=True,
    )
    subprocess.run([find_tool("apksigner"), "verify", a.out], check=True)
    print("signed:", a.out)


if __name__ == "__main__":
    main()

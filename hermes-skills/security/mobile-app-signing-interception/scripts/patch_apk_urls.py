#!/usr/bin/env python3
"""Patch same-length URL constants in an APK's libapp.so, then re-sign.

Usage:
  python3 patch_apk_urls.py app.apk app-patched.apk \
      --map https://app.example.com/v1=http://203.0.113.10/v1 \
      --map http://198.51.100.7/v1=http://203.0.113.10/v

Rules:
  * old and new must have identical UTF-8 byte length
  * every occurrence in every lib/*/libapp.so is replaced
  * old META-INF signatures are removed; the APK is re-signed with a debug key
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


def die(message: str) -> None:
    print(f"error: {message}", file=sys.stderr)
    raise SystemExit(1)


def parse_map(spec: str):
    if "=" not in spec:
        die(f"--map needs OLD=NEW, got {spec!r}")
    old, new = spec.split("=", 1)
    ob, nb = old.encode(), new.encode()
    if len(ob) != len(nb):
        die(f"length mismatch: {old!r} is {len(ob)} bytes, {new!r} is {len(nb)} bytes")
    return ob, nb, old, new


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("apk")
    parser.add_argument("out")
    parser.add_argument("--map", action="append", required=True, metavar="OLD=NEW")
    parser.add_argument("--build-tools", default="/opt/android-sdk/build-tools/33.0.2")
    parser.add_argument("--keystore", default="debug.keystore")
    parser.add_argument("--alias", default="androiddebugkey")
    parser.add_argument("--storepass", default="android")
    parser.add_argument("--keypass", default="android")
    args = parser.parse_args()

    maps = [parse_map(item) for item in args.map]
    work = Path(tempfile.mkdtemp(prefix="apkpatch-"))
    unsigned = work.parent / f"{work.name}-unsigned.apk"
    aligned = work.parent / f"{work.name}-aligned.apk"

    try:
        with zipfile.ZipFile(args.apk) as archive:
            archive.extractall(work)

        libapp_files = sorted(work.glob("lib/*/libapp.so"))
        if not libapp_files:
            die("no lib/*/libapp.so found in APK")

        totals = {old: 0 for _, _, old, _ in maps}
        for libapp in libapp_files:
            data = libapp.read_bytes()
            for old_bytes, new_bytes, old_text, _ in maps:
                count = data.count(old_bytes)
                if count:
                    data = data.replace(old_bytes, new_bytes)
                totals[old_text] += count
            libapp.write_bytes(data)

        for old_text, count in totals.items():
            print(f"{old_text}: {count} replacement(s)")
            if count == 0:
                print(f"warning: {old_text!r} not found", file=sys.stderr)

        meta = work / "META-INF"
        if meta.exists():
            for path in meta.iterdir():
                if path.is_file() and path.suffix.upper() in {".SF", ".RSA", ".DSA", ".EC", ".MF"}:
                    path.unlink()

        with zipfile.ZipFile(unsigned, "w", zipfile.ZIP_DEFLATED) as archive:
            for path in work.rglob("*"):
                if path.is_file():
                    archive.write(path, path.relative_to(work))

        build_tools = Path(args.build_tools)
        zipalign = build_tools / "zipalign"
        apksigner = build_tools / "apksigner"
        if not zipalign.exists() or not apksigner.exists():
            die(f"missing zipalign/apksigner under {build_tools}; install build-tools")

        subprocess.run([str(zipalign), "-f", "-p", "4", str(unsigned), str(aligned)], check=True)

        keystore = Path(args.keystore)
        if not keystore.exists():
            subprocess.run(
                [
                    "keytool", "-genkeypair", "-keystore", str(keystore),
                    "-alias", args.alias, "-keyalg", "RSA", "-keysize", "2048",
                    "-validity", "10000", "-storepass", args.storepass,
                    "-keypass", args.keypass, "-dname", "CN=Android Debug,O=Android,C=US",
                ],
                check=True,
            )

        subprocess.run(
            [
                str(apksigner), "sign", "--ks", str(keystore),
                "--ks-pass", f"pass:{args.storepass}",
                "--key-pass", f"pass:{args.keypass}",
                "--out", args.out, str(aligned),
            ],
            check=True,
        )
        subprocess.run([str(apksigner), "verify", args.out], check=True)
        print(f"wrote {args.out}")
    finally:
        shutil.rmtree(work, ignore_errors=True)
        for path in (unsigned, aligned):
            try:
                path.unlink()
            except FileNotFoundError:
                pass


if __name__ == "__main__":
    main()

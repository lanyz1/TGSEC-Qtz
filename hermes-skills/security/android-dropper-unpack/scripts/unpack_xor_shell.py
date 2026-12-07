#!/usr/bin/env python3
"""Unpack an XOR-first-byte-shelled Android dropper payload.

Shell pattern this targets:
  classes.dex is tiny (a few KB) and only contains a LoaderApp that calls
  DexClassLoader; assets/ holds a small pointer file whose entire content is a
  relative path to another asset. That asset is
      [key_byte][ciphertext...]
  and plaintext = ciphertext ^ key_byte, a DEX starting with b"dex\n".

Usage:
    unpack_xor_shell.py <apk-or-unzipped-dir> [--out payload.dex]

Exit codes: 0 ok, 2 no candidate asset, 3 no XOR key produced a DEX.
"""
import argparse
import pathlib
import shutil
import sys
import tempfile
import zipfile


def unzip_to_temp(apk_path: pathlib.Path) -> pathlib.Path:
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="dropper_"))
    with zipfile.ZipFile(apk_path) as z:
        z.extractall(tmp)
    return tmp


def pointer_candidates(assets: pathlib.Path):
    """Small files whose stripped content names an existing sibling asset."""
    found = []
    for f in assets.rglob("*"):
        if not f.is_file() or f.stat().st_size > 512:
            continue
        try:
            txt = f.read_text(errors="ignore").strip()
        except Exception:
            continue
        if not txt or "\n" in txt:
            continue
        target = assets / txt
        if target.is_file():
            found.append(target)
    return found


def big_assets(assets: pathlib.Path, min_size: int = 100_000):
    return [f for f in assets.rglob("*") if f.is_file() and f.stat().st_size >= min_size]


def try_first_byte_xor(data: bytes):
    if len(data) < 16:
        return None
    key = data[0]
    out = bytes(b ^ key for b in data[1:])
    return out if out[:4] == b"dex\n" else None


def try_key_sweep(data: bytes, limit: int = 256):
    """Fallback: brute single-byte XOR (covers 'key not stored at offset 0')."""
    for key in range(limit):
        out = bytes(b ^ key for b in data[:4096])
        if out[:4] == b"dex\n":
            return bytes(b ^ key for b in data)
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("target", help="APK file or already-unzipped directory")
    ap.add_argument("--out", default="payload.dex")
    args = ap.parse_args()

    src = pathlib.Path(args.target)
    tmp = None
    if src.is_file():
        tmp = unzip_to_temp(src)
        root = tmp
    else:
        root = src

    assets = root / "assets"
    if not assets.is_dir():
        print("no assets/ directory", file=sys.stderr)
        return 2

    cands = pointer_candidates(assets)
    if not cands:
        cands = big_assets(assets)
    if not cands:
        print("no candidate payload asset (no pointer target, no >100KB asset)", file=sys.stderr)
        return 2

    for cand in cands:
        data = cand.read_bytes()
        plain = try_first_byte_xor(data) or try_key_sweep(data)
        if plain:
            out = pathlib.Path(args.out)
            out.write_bytes(plain)
            print(f"source      : {cand} ({len(data)} bytes)")
            print(f"method      : single-byte xor")
            print(f"plaintext   : {plain[:8]!r} -> {out} ({len(plain)} bytes)")
            print("next        : jadx -d src --no-res " + str(out))
            if tmp:
                shutil.rmtree(tmp, ignore_errors=True)
            return 0

    print(f"tried {len(cands)} asset(s); none decrypted to a dex "
          "-> payload is zlib or AES, see SKILL.md step 2", file=sys.stderr)
    return 3


if __name__ == "__main__":
    sys.exit(main())

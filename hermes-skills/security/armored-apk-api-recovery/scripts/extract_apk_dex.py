#!/usr/bin/env python3
"""Extract the real .dex from an armored APK, decoy-sibling safe.

Armored APKs ship thousands of decoy entries named classes.dex.png/.xml/.wav
while the real classes*.dex sit at the archive root. `unzip` collides with the
decoy names and writes 0-byte files, so extraction must go through zipfile.

Usage: python3 extract_apk_dex.py <apk> [outdir]
"""
import os
import subprocess
import sys
import zipfile

PREFIXES = ('sys', 'im', 'app', 'api', 'user', 'video', 'asset', 'shop', 'common', 'admin')


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    apk = sys.argv[1]
    out = sys.argv[2] if len(sys.argv) > 2 else 'dexout'
    os.makedirs(out, exist_ok=True)

    z = zipfile.ZipFile(apk)
    real = [i for i in z.infolist()
            if i.filename.endswith('.dex') and '/' not in i.filename and i.file_size > 4096]
    real.sort(key=lambda i: -i.file_size)

    total = 0
    for i in real:
        dst = os.path.join(out, i.filename)
        with z.open(i) as f, open(dst, 'wb') as o:
            o.write(f.read())
        total += i.file_size
        print('%-16s %7.2f MB' % (i.filename, i.file_size / 1048576))
    print('--- %d real dex, %.1f MB -> %s' % (len(real), total / 1048576, out))

    # Point at the dex carrying app endpoints rather than SDK noise.
    for name in sorted(os.listdir(out)):
        if not name.endswith('.dex'):
            continue
        path = os.path.join(out, name)
        try:
            raw = subprocess.run(['strings', '-n', '6', path],
                                 capture_output=True, timeout=180).stdout
        except Exception:
            continue
        hits = 0
        for line in raw.decode('utf-8', 'ignore').splitlines():
            if '/' not in line:
                continue
            head = line.split('/')[0]
            if head in PREFIXES and len(line) < 60:
                hits += 1
        if hits >= 5:
            print('API-carrying dex: %-14s %d endpoint-like strings' % (name, hits))
    return 0


if __name__ == '__main__':
    sys.exit(main())

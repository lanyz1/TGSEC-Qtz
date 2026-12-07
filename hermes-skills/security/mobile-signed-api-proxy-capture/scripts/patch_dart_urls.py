#!/usr/bin/env python3
"""Same-length patch of Dart AOT strings in an APK, then repack.

Usage:
  patch_dart_urls.py in.apk mapping.json out-unsigned.apk

mapping.json: {"https://old.example/v1": "http://1.2.3.4/v1", ...}
Every old/new pair must have identical UTF-8 byte length; the script aborts otherwise.

Does NOT sign. After it runs:
  zipalign -f -p 4 out-unsigned.apk out-aligned.apk
  apksigner sign --ks debug.keystore --ks-pass pass:android --key-pass pass:android --out out.apk out-aligned.apk
  apksigner verify out.apk
"""
import json, os, shutil, sys, tempfile, zipfile


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__ or 'bad args')
    apk, mapping_path, out = sys.argv[1:4]
    mapping = {k.encode(): v.encode() for k, v in json.load(open(mapping_path)).items()}
    for a, b in mapping.items():
        if len(a) != len(b):
            sys.exit(f'length mismatch: {a!r} ({len(a)}) -> {b!r} ({len(b)})')

    work = tempfile.mkdtemp(prefix='dartpatch-')
    try:
        with zipfile.ZipFile(apk) as z:
            z.extractall(work)
            names = z.namelist()
        so_rel = next((n for n in names if n.startswith('lib/arm64-v8a/libapp.so')), None)
        if not so_rel:
            sys.exit('lib/arm64-v8a/libapp.so not found')
        so = os.path.join(work, so_rel)
        data = open(so, 'rb').read()
        for a, b in mapping.items():
            count = data.count(a)
            print(f'{a.decode()}: {count} occurrence(s)')
            data = data.replace(a, b)
        open(so, 'wb').write(data)
        for root, _, files in os.walk(os.path.join(work, 'META-INF')):
            for f in files:
                if f.upper().endswith(('.SF', '.RSA', '.DSA', '.EC', '.MF')):
                    os.remove(os.path.join(root, f))
        with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
            for root, _, files in os.walk(work):
                for f in files:
                    p = os.path.join(root, f)
                    z.write(p, os.path.relpath(p, work))
        print('wrote', out)
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == '__main__':
    main()

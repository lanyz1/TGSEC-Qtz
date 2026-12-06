#!/usr/bin/env python3
"""解压外部 zip 包：反斜杠路径归一 + cp437->gbk 文件名重解 + 条目数对账。

用法:
    python3 extract_pack.py <pack.zip> -d <outdir>

为什么不用 unzip：Windows 打的包条目名是 dir\\file.md，Linux unzip 会静默漏文件
（2026-11-22 实测 64 文件只解出 62，漏的两篇正好是最大的两篇卡）。
"""
import sys
import zipfile
from pathlib import Path


def fix_name(name: str) -> str:
    name = name.replace('\\', '/')
    # zip 未置 UTF-8 标志时，Python 按 cp437 解码；中文包实际是 gbk
    try:
        name = name.encode('cp437').decode('gbk')
    except (UnicodeEncodeError, UnicodeDecodeError):
        pass
    return name


def main() -> int:
    if len(sys.argv) < 2 or '-d' not in sys.argv:
        print(__doc__)
        return 2
    src = Path(sys.argv[1])
    out = Path(sys.argv[sys.argv.index('-d') + 1])
    out.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(src) as z:
        entries = [i for i in z.infolist() if not i.is_dir()]
        n = 0
        for info in entries:
            name = fix_name(info.filename)
            if name.endswith('/'):
                continue
            dest = out / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as f, open(dest, 'wb') as w:
                w.write(f.read())
            n += 1

    print(f"entries={len(entries)} extracted={n} out={out}")
    print("对账: find 出的文件数必须等于 entries") 
    return 0


if __name__ == '__main__':
    sys.exit(main())

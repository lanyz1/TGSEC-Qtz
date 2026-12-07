#!/usr/bin/env python3
"""Rebuild an APK keeping STORED .so entries 4096-byte aligned (extractNativeLibs=false).

Signature mismatch and INSTALL_FAILED_INVALID_APK (Failed to extract native libraries, res=-2)
are almost always alignment/compression, not signature.

Usage:
    python3 repack_apk_aligned.py <src.apk> <dst.apk> [entry_to_patch] [offset:hexbytes ...]

Example:
    python3 repack_apk_aligned.py in.apk out.apk lib/arm64-v8a/libflutter.so 5983724:1f2003d5
"""
import struct, zlib, sys, os


def rebuild(src, dst, patch):
    import zipfile
    zin = zipfile.ZipFile(src)
    out = open(dst, 'wb')
    central = []
    for item in zin.infolist():
        data = zin.read(item.filename)
        if item.filename in patch:
            data = patch[item.filename](data)
        is_so = item.filename.endswith('.so')
        ct = 0 if is_so else item.compress_type          # .so must stay STORED
        if ct == 8:
            c = zlib.compressobj(9, zlib.DEFLATED, -15)
            cdata = c.compress(data) + c.flush()
        else:
            cdata = data
        crc = zlib.crc32(data) & 0xffffffff
        name = item.filename.encode('utf-8')
        align = 4096 if is_so else 4
        base = out.tell()
        hdr = 30 + len(name)
        pad = (align - ((base + hdr) % align)) % align
        if pad >= 4:
            extra = struct.pack('<HH', 0xFFFF, pad - 4) + b'\x00' * (pad - 4)
        else:
            extra = b'\x00' * pad
        if len(extra) > 65535:
            extra = b''
        dt = item.date_time
        dos_time = dt[3] << 11 | dt[4] << 5 | dt[5] // 2
        dos_date = (dt[0] - 1980) << 9 | dt[1] << 5 | dt[2]
        out.write(struct.pack('<IHHHHHIIIHH', 0x04034b50, 20, 0, ct, dos_time, dos_date,
                              crc, len(cdata), len(data), len(name), len(extra)))
        out.write(name); out.write(extra); out.write(cdata)
        central.append((name, extra, ct, crc, len(cdata), len(data), base, item, dos_time, dos_date))
    cd_start = out.tell()
    for name, extra, ct, crc, csz, usz, off, item, dos_time, dos_date in central:
        out.write(struct.pack('<IHHHHHHIIIHHHHHII', 0x02014b50, 20, 20, 0, ct, dos_time, dos_date,
                              crc, csz, usz, len(name), len(extra), 0, 0, 0,
                              item.external_attr, off))
        out.write(name); out.write(extra)
    cd_size = out.tell() - cd_start
    out.write(struct.pack('<IHHHHIIH', 0x06054b50, 0, 0, len(central), len(central), cd_size, cd_start, 0))
    out.close()


def verify(path):
    """Print data offset mod 4096 for every .so - must all be 0."""
    import zipfile
    z = zipfile.ZipFile(path)
    ok = True
    for i in z.infolist():
        if not i.filename.endswith('.so'):
            continue
        f = open(path, 'rb'); f.seek(i.header_offset)
        h = f.read(30)
        n, e = struct.unpack('<HH', h[26:30])
        off = i.header_offset + 30 + n + e
        print(f'{i.filename} compress={i.compress_type} off%4096={off % 4096}')
        ok = ok and (off % 4096 == 0 and i.compress_type == 0)
    return ok


if __name__ == '__main__':
    if len(sys.argv) < 3:
        print(__doc__); sys.exit(1)
    src, dst = sys.argv[1], sys.argv[2]
    patch = {}
    if len(sys.argv) > 3:
        entry = sys.argv[3]
        edits = {}
        for arg in sys.argv[4:]:
            off, hexb = arg.split(':')
            edits[int(off)] = bytes.fromhex(hexb)
        def apply(data, edits=edits):
            b = bytearray(data)
            for off, nb in edits.items():
                b[off:off + len(nb)] = nb
            return bytes(b)
        patch[entry] = apply
    rebuild(src, dst, patch)
    print('written', os.path.getsize(dst))
    print('aligned:', verify(dst))

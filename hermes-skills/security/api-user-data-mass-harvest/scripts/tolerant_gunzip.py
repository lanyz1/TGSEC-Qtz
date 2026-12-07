#!/usr/bin/env python3
"""Tolerant gunzip: recover data from gzip files with truncated members.

Append-mode gzip ('at') creates one member per writer; killing the writer
mid-write leaves a truncated member and `zcat` aborts with
"invalid compressed data--format violated" at that point, hiding every
later member. This decoder walks members with zlib (wbits=31), skips the
broken tail, resynchronises on the next gzip magic and emits everything
that is readable.

Usage:
    python3 tolerant_gunzip.py out.jsonl in1.gz [in2.gz ...]
    python3 tolerant_gunzip.py - in.gz | cut -f2 | sort -u

Stats per input go to stderr; data goes to the output file / stdout.
"""
import sys
import zlib

CH = 1 << 20
MAGIC = b'\x1f\x8b\x08'


def decode(path, out):
    data = open(path, 'rb').read()
    n = len(data)
    pos = 0
    members = bad = total = 0
    while pos < n:
        d = zlib.decompressobj(31)
        p = pos
        buf = []
        try:
            while p < n:
                chunk = data[p:p + CH]
                p += len(chunk)
                buf.append(d.decompress(chunk))
                if d.eof:
                    p -= len(d.unused_data)  # rewind to true member end
                    break
            buf.append(d.flush())
        except Exception:
            bad += 1  # truncated / corrupt member: keep what we got
        blob = b''.join(buf)
        if blob:
            out.write(blob)
            members += 1
            total += len(blob)
        if p <= pos:
            p = pos + 1
        nxt = data.find(MAGIC, p)
        if nxt < 0:
            break
        pos = nxt
    print(f'{path}: members={members} bad={bad} bytes={total}', file=sys.stderr)


def main():
    if len(sys.argv) < 3:
        print(__doc__, file=sys.stderr)
        return 2
    dst, srcs = sys.argv[1], sys.argv[2:]
    out = sys.stdout.buffer if dst == '-' else open(dst, 'wb')
    try:
        for s in srcs:
            decode(s, out)
    finally:
        if out is not sys.stdout.buffer:
            out.close()
    return 0


if __name__ == '__main__':
    sys.exit(main())

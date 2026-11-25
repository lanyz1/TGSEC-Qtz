#!/usr/bin/env python3
"""Scan TTF files or a Minecraft resource pack for SHZ-hijack font traits.

Usage:
  python3 scan_ttf.py font.ttf [font2.ttf ...]
  python3 scan_ttf.py --pack resource-pack.zip
  python3 scan_ttf.py --json font.ttf

Checks (per face):
  - fpgm table size and IDEF registrations (opcode 0x89) with the opcode they bind
  - maxp: maxStorage, maxStackElements, maxInstructionDefs, maxComponentDepth
  - composite glyph instruction streams containing SHZ (0x36)
  - cross-face duplicates: identical fpgm across many same-size faces

Exit code: 0 clean, 1 suspicious (score >= 6), 2 parse error.
"""
import sys, os, json, struct, hashlib, zipfile, collections

SKIP = {0x40, 0x41}

def _tables(data):
    if len(data) < 12:
        raise ValueError("short sfnt")
    num = struct.unpack(">H", data[4:6])[0]
    out = {}
    for i in range(num):
        off = 12 + 16 * i
        tag = data[off:off+4].decode("latin1")
        chk, ofs, ln = struct.unpack(">III", data[off+4:off+16])
        out[tag] = (ofs, ln)
    return out

def _table(data, tables, tag):
    if tag not in tables:
        return b""
    ofs, ln = tables[tag]
    return data[ofs:ofs+ln]

def _decode_ops(code):
    """Yield (offset, opcode, pushed_values) for a TrueType instruction stream."""
    i, n = 0, len(code)
    while i < n:
        op = code[i]; start = i; i += 1
        vals = []
        if op == 0x40:  # NPUSHB
            c = code[i]; i += 1; vals = list(code[i:i+c]); i += c
        elif op == 0x41:  # NPUSHW
            c = code[i]; i += 1
            vals = [struct.unpack(">h", code[i+2*k:i+2*k+2])[0] for k in range(c)]
            i += 2 * c
        elif 0xB0 <= op <= 0xB7:  # PUSHB
            c = op - 0xAF; vals = list(code[i:i+c]); i += c
        elif 0xB8 <= op <= 0xBF:  # PUSHW
            c = op - 0xB7
            vals = [struct.unpack(">h", code[i+2*k:i+2*k+2])[0] for k in range(c)]
            i += 2 * c
        yield start, op, vals

def _idef_ops(fpgm):
    found = []
    last_push = None
    for off, op, vals in _decode_ops(fpgm):
        if op in (0x40, 0x41) or 0xB0 <= op <= 0xBF:
            if vals:
                last_push = vals[-1]
        elif op == 0x89 and last_push is not None:
            found.append(last_push & 0xFF)
    return found

def _glyphs(data, tables):
    head = _table(data, tables, "head")
    if len(head) < 52:
        return []
    locfmt = struct.unpack(">h", head[50:52])[0]
    maxp = _table(data, tables, "maxp")
    ng = struct.unpack(">H", maxp[4:6])[0] if len(maxp) >= 6 else 0
    loca = _table(data, tables, "loca")
    glyf = _table(data, tables, "glyf")
    if locfmt == 0:
        offs = [struct.unpack(">H", loca[2*i:2*i+2])[0] * 2 for i in range(ng + 1)]
    else:
        offs = [struct.unpack(">I", loca[4*i:4*i+4])[0] for i in range(ng + 1)]
    out = []
    for gi in range(ng):
        g = glyf[offs[gi]:offs[gi+1]]
        if len(g) < 10 or struct.unpack(">h", g[:2])[0] >= 0:
            continue
        i = 10
        flags = 0
        while True:
            if i + 4 > len(g):
                break
            flags, gid = struct.unpack(">HH", g[i:i+4]); i += 4
            words = flags & 0x0001; more = flags & 0x0020
            i += 4 if words else 2
            if flags & 0x0008: i += 2
            elif flags & 0x0040: i += 4
            elif flags & 0x0080: i += 8
            if not more:
                break
        instr = b""
        if flags & 0x0100 and i + 2 <= len(g):
            ln = struct.unpack(">H", g[i:i+2])[0]; i += 2
            instr = g[i:i+ln]
        if instr:
            ops = [op for _, op, _ in _decode_ops(instr)]
            out.append({"glyph": gi, "instr_len": len(instr), "shz": ops.count(0x36)})
    return out

def scan_font(data, label=""):
    tables = _tables(data)
    maxp = _table(data, tables, "maxp")
    mp = {}
    if len(maxp) >= 32:
        vals = struct.unpack(">I14H", maxp[:32])
        keys = ["version","numGlyphs","maxPoints","maxContours","maxCompPoints",
                "maxCompContours","maxZones","maxTwilight","maxStorage",
                "maxFunctionDefs","maxInstructionDefs","maxStackElements",
                "maxSizeInstr","maxCompElements","maxCompDepth"]
        mp = dict(zip(keys, vals))
    fpgm = _table(data, tables, "fpgm")
    idefs = _idef_ops(fpgm) if fpgm else []
    comps = _glyphs(data, tables)
    shz = sum(g["shz"] for g in comps)
    score = 0
    if len(fpgm) > 2048: score += 3
    if idefs: score += 3
    if mp.get("maxStorage", 0) > 0: score += 2
    if mp.get("maxStackElements", 0) > 4096: score += 2
    if shz: score += 3
    return {
        "label": label,
        "size": len(data),
        "fpgm_len": len(fpgm),
        "fpgm_md5": hashlib.md5(fpgm).hexdigest() if fpgm else "",
        "idef_ops": idefs,
        "maxp": mp,
        "composite_with_instr": comps,
        "shz_total": shz,
        "score": score,
    }

def scan_zip(path):
    z = zipfile.ZipFile(path)
    fonts, faces = [], []
    meta = None
    if "pack.mcmeta" in z.namelist():
        try: meta = json.loads(z.read("pack.mcmeta").decode("utf-8", "replace"))
        except Exception: meta = None
    for n in z.namelist():
        if n.lower().endswith(".ttf"):
            faces.append(n)
            fonts.append(scan_font(z.read(n), n))
    fm = collections.Counter(f["fpgm_md5"] for f in fonts if f["fpgm_md5"])
    dup_max = max(fm.values()) if fm else 0
    return {"zip": path, "entries": len(z.namelist()), "fonts": len(fonts),
            "pack_mcmeta": meta, "identical_fpgm_max": dup_max, "faces": fonts}

def main(argv):
    if not argv:
        print(__doc__); return 0
    as_json = "--json" in argv
    argv = [a for a in argv if a != "--json"]
    if argv[0] == "--pack":
        rep = scan_zip(argv[1])
        bad = False
        for f in rep["faces"]:
            bad = bad or f["score"] >= 6
        rep["verdict"] = "SUSPICIOUS" if (bad or rep["identical_fpgm_max"] > 8) else "clean"
        if as_json:
            print(json.dumps(rep, ensure_ascii=False, indent=1)); return 1 if rep["verdict"] != "clean" else 0
        print(f"pack: {rep['zip']} entries={rep['entries']} fonts={rep['fonts']} identical_fpgm_max={rep['identical_fpgm_max']}")
        print(f"mcmeta: {json.dumps(rep['pack_mcmeta'], ensure_ascii=False)}")
        for f in rep["faces"][:8]:
            print(f"  [{f['score']:2d}] {f['label']} fpgm={f['fpgm_len']} idef={f['idef_ops']} shz={f['shz_total']} maxStorage={f['maxp'].get('maxStorage')} maxStack={f['maxp'].get('maxStackElements')}")
        if len(rep["faces"]) > 8:
            print(f"  ... {len(rep['faces'])-8} more faces")
        print("VERDICT:", rep["verdict"])
        return 1 if rep["verdict"] != "clean" else 0
    rc = 0
    for p in argv:
        try:
            data = open(p, "rb").read()
            r = scan_font(data, os.path.basename(p))
        except Exception as e:
            print(f"{p}: ERROR {e}"); rc = max(rc, 2); continue
        if as_json:
            print(json.dumps(r, ensure_ascii=False, indent=1))
        else:
            print(f"{p}: size={r['size']} fpgm={r['fpgm_len']} idef={r['idef_ops']} shz={r['shz_total']} "
                  f"maxStorage={r['maxp'].get('maxStorage')} maxStack={r['maxp'].get('maxStackElements')} "
                  f"score={r['score']} -> {'SUSPICIOUS' if r['score'] >= 6 else 'clean'}")
        if r["score"] >= 6:
            rc = max(rc, 1)
    return rc

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

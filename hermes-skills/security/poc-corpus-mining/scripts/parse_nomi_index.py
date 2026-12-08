#!/usr/bin/env python3
"""Parse nomi-sec/PoC-in-GitHub README into CVE -> {date,desc,repos} JSON,
and (optionally) diff against the local vuln.db to list PoC gaps.

Usage:
  python3 parse_nomi_index.py /root/nomi_readme.md /root/nomi_index.json
  python3 parse_nomi_index.py /root/nomi_readme.md /root/nomi_index.json --gap
"""
import json
import os
import re
import sqlite3
import sys
import collections

CVE_RE = re.compile(r'CVE-\d{4}-\d{4,}', re.I)
BLOCK = re.compile(r'^### (CVE-\d{4}-\d{4,}) \(([\d-]+)\)\s*$', re.M)
POC_KINDS = {'poc-file', 'poc-card', 'poc-dir', 'local-poc', 'product-poc'}
DB = os.environ.get('ARSENAL_VULN_DB', '/root/.hermes/arsenal/vuln.db')


def parse(path):
    txt = open(path, encoding='utf-8', errors='replace').read()
    ms = list(BLOCK.finditer(txt))
    data = {}
    for i, m in enumerate(ms):
        cve, date = m.group(1), m.group(2)
        end = ms[i + 1].start() if i + 1 < len(ms) else len(txt)
        body = txt[m.end():end]
        desc = re.search(r'<code>(.*?)</code>', body, re.S)
        repos = re.findall(r'- \[([^\]]+)\]\((https://github\.com/[^)]+)\)', body)
        data[cve] = {
            'date': date,
            'desc': (desc.group(1).strip()[:800] if desc else ''),
            'repos': [r[0] for r in repos],
        }
    return data


def lib_cves(db_path=DB):
    db = sqlite3.connect(db_path)
    db.row_factory = sqlite3.Row
    allcve, poc = set(), set()
    for r in db.execute('select cve, kind, path, dirpath from entries'):
        c = (r['cve'] or '').upper().strip()
        if not re.fullmatch(r'CVE-\d{4}-\d{4,}', c):
            continue
        allcve.add(c)
        if r['kind'] in POC_KINDS and (r['path'] or r['dirpath']):
            poc.add(c)
    return allcve, poc


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 1
    readme, out = sys.argv[1], sys.argv[2]
    data = parse(readme)
    json.dump(data, open(out, 'w'), ensure_ascii=False)
    print(json.dumps({'cves': len(data),
                      'years': dict(sorted(collections.Counter(
                          c.split('-')[1] for c in data).items()))}, ensure_ascii=False))
    if '--gap' in sys.argv:
        allcve, poc = lib_cves()
        miss = allcve - poc
        inter = miss.intersection(data)
        repos = set()
        for c in inter:
            repos.update(data[c]['repos'])
        print(json.dumps({
            'lib_cve': len(allcve), 'have_poc': len(poc), 'missing': len(miss),
            'missing_in_nomi': len(inter), 'missing_no_nomi': len(miss - set(data)),
            'repos_to_clone': len(repos),
        }, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())

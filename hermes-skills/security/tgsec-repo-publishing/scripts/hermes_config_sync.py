#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把目标机 config.yaml 的顶层 `skills:` 段对齐到源配置（只动这一段，其余字节不变）。

    python3 hermes_config_sync.py <dst_config> <src_config>

为什么需要它：Hermes 真正的"启用/归档"开关在 config.yaml 的
`skills.disabled`（不是 skills/.disabled.json，后者只是导出包的 seed）。
远端只带 .disabled.json 时，arsenal_build.py 会报 `enabled ≈ 全库`，
打分加权（enabled *1.15）和门禁口径一起跑偏。

约束：目标机的 config 里还有它自己的 telegram/model 配置，绝不能整份覆盖，
所以只按行替换 `^skills:` 到下一个顶层键之间的块，改前备份 `.bak-<ts>`。
"""
import re
import sys
import shutil
import datetime
import yaml

if len(sys.argv) < 3:
    print("usage: hermes_config_sync.py <dst_config> <src_config>")
    sys.exit(2)
DST, SRC = sys.argv[1], sys.argv[2]


def section(text, key="skills"):
    """返回顶层 key: 段的 (start, end)；end = 下一个顶层键起点。"""
    m = re.search(rf"^{key}:\s*$", text, re.M)
    if not m:
        return None
    nxt = re.search(r"^[A-Za-z_][\w-]*:\s", text[m.end():], re.M)
    end = m.end() + nxt.start() if nxt else len(text)
    return m.start(), end


src_text = open(SRC, encoding="utf-8").read()
dst_text = open(DST, encoding="utf-8").read()
sb, db = section(src_text), section(dst_text)
if not sb or not db:
    print(f"FATAL 找不到 skills 段 src={bool(sb)} dst={bool(db)}")
    sys.exit(1)

new = src_text[sb[0]:sb[1]]
if not new.endswith("\n"):
    new += "\n"
shutil.copy2(DST, DST + ".bak-" + datetime.datetime.now().strftime("%Y%m%d%H%M%S"))
open(DST, "w", encoding="utf-8").write(dst_text[:db[0]] + new + dst_text[db[1]:])

c = yaml.safe_load(open(DST, encoding="utf-8"))
print(f"OK disabled={len((c.get('skills') or {}).get('disabled') or [])} 顶层键={len(c)}")

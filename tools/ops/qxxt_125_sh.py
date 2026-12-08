#!/usr/bin/env python3
"""qxxt 常驻命令通道 — 复用 ruoyi_quartz_rce 建的单个 job，连续下命令。

依赖 /tmp/qxxt_channel.json（由 ruoyi_quartz_rce.py channel/login 写入）。
每条命令 = UPDATE invoke_target + run + HTTP 读回，单条约 1.5–2s。

用法:
  python3 tools/ops/qxxt_125_sh.py "whoami" "hostname" "ipconfig"
  python3 tools/ops/qxxt_125_sh.py --raw "echo aGVsbG8=> D:\\x.txt"
  python3 tools/ops/qxxt_125_sh.py --close          # 删 job + 清通道文件
  python3 tools/ops/qxxt_125_sh.py --status
  python3 tools/ops/qxxt_125_sh.py --dry-run "whoami"
  QXXT_CHANNEL=/path/to/ch.json python3 tools/ops/qxxt_125_sh.py "id"
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ruoyi_quartz_rce import (  # noqa: E402
    LNX_OUT, WIN_OUT, RuoYi, el_exec, load_channel, wrap_whitelist, write_case,
)


def main() -> int:
    ap = argparse.ArgumentParser(description='qxxt 常驻命令通道')
    ap.add_argument('cmds', nargs='*', help='要执行的命令（可多个）')
    ap.add_argument('--raw', help='原样命令（不套 cmd /c 包装）')
    ap.add_argument('--close', action='store_true', help='删 job + 清通道')
    ap.add_argument('--status', action='store_true', help='显示通道状态')
    ap.add_argument('--wait', type=float, default=3.0, help='每条命令后等待秒数')
    ap.add_argument('--case', help='案卷目录')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()

    ch = load_channel()
    if not ch:
        print('[qxxt] 没有通道文件（%s）' % os.environ.get('QXXT_CHANNEL', '/tmp/qxxt_channel.json'))
        print('[qxxt] 先跑: python3 tools/ops/ruoyi_quartz_rce.py channel --base ... --token ... --yes')
        return 2

    base = ch.get('base', '')
    token = ch.get('token', '')
    job_id = ch.get('job_id')
    prefix = ch.get('prefix', 'ryTask')
    os_type = ch.get('os', 'win')
    out_file = WIN_OUT if os_type == 'win' else LNX_OUT

    if a.status:
        age = int(time.time()) - int(ch.get('ts', 0))
        print('[qxxt] base=%s  job_id=%s  prefix=%s  os=%s  age=%ds' % (
            base, job_id, prefix, os_type, age))
        if not job_id:
            print('[qxxt] 通道未建立（只有 login token）→ 先跑 channel 子命令')
        return 0

    ry = RuoYi(base, token, timeout=15.0)

    if a.close:
        if not job_id:
            print('[qxxt] 没有 job_id，无需清理')
            return 0
        if a.dry_run:
            print('[qxxt] 将删 job %s' % job_id)
            return 0
        ry.remove_job(int(job_id))
        p = os.environ.get('QXXT_CHANNEL', '/tmp/qxxt_channel.json')
        if os.path.exists(p):
            os.remove(p)
            print('[qxxt] 已删 %s' % p)
        return 0

    cmds = list(a.cmds)
    if a.raw:
        cmds.append(a.raw)
    if not cmds:
        print('[qxxt] 需要命令或 --raw / --status / --close')
        return 2
    if not job_id:
        print('[qxxt] 通道文件里没有 job_id → 先跑 ruoyi_quartz_rce.py channel')
        return 2

    total = len(cmds)
    for i, cmd in enumerate(cmds, 1):
        el = el_exec(cmd, out_file, os_type == 'win')
        target = wrap_whitelist(el, prefix)
        print('[qxxt %d/%d] %s' % (i, total, cmd))
        if a.dry_run:
            print('   [dry] invokeTarget=%s' % target[:160])
            continue
        ry.update_job(int(job_id), target, 'ch')
        ry.run_job(int(job_id))
        time.sleep(a.wait)
        code, body = ry._call('GET', out_file.replace('\\', '/'))
        txt = body.strip()[:800]
        print('   → %3d  %s' % (code, txt.replace('\n', ' ')[:400] if code else '(读回失败)'))
        if a.case:
            write_case(a.case, {'kind': 'qxxt_cmd', 'cmd': cmd, 'status': code, 'out': txt})
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

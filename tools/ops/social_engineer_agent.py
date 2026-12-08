#!/usr/bin/env python3
"""社工推进代理 — 话术模板生成 / 会话记录 / 代理注册流程。

纯 stdlib。本身不发消息——生成话术、记录进度、给下一步动作；
实际发送走人工或平台客服通道。

用法:
  python3 tools/ops/social_engineer_agent.py templates
  python3 tools/ops/social_engineer_agent.py run -d 授权域 --goal agent_url
  python3 tools/ops/social_engineer_agent.py run -d 授权域 --goal admin_tg --case <案卷>
  python3 tools/ops/social_engineer_agent.py note --case <案卷> --who 客服A --said '要押金'
  python3 tools/ops/social_engineer_agent.py progress --case <案卷>
"""
from __future__ import annotations

import argparse
import json
import os
import time

# goal → 阶段链（每步：目标、话术要点、判据）
PLAYBOOKS: dict[str, list[dict]] = {
    'agent_url': [
        {'stage': '1-身份建立', 'goal': '拿到对方内部称呼与组织结构',
         'say': '朋友介绍的，说你们这边能做{业务}，具体怎么弄？',
         'signal': '给出对接人名字/群/工号'},
        {'stage': '2-业务试探', 'goal': '确认代理层级与后台入口',
         'say': '我这边量不小，能不能给我开个代理号看数据？',
         'signal': '给注册链接/邀请码/后台地址'},
        {'stage': '3-门槛绕过', 'goal': '压掉押金/首充门槛',
         'say': '先试跑一周，出量了再补保证金行不行？',
         'signal': '同意免押/降门槛/给试用号'},
        {'stage': '4-取入口', 'goal': '拿后台 URL + 账号',
         'say': '号给我，我这边运营先登上去看报表',
         'signal': '给 admin/agent 后台地址与初始口令'},
        {'stage': '5-固化', 'goal': '拿更高权或导出权限',
         'say': '能不能把下级列表和流水导出给我对账？',
         'signal': '给导出接口/加白名单/提权'},
    ],
    'admin_tg': [
        {'stage': '1-接触', 'goal': '确认对方是运营方还是代理',
         'say': '你们平台是自营还是白标？后台是你们自己维护吗？',
         'signal': '承认自营/给出技术对接人'},
        {'stage': '2-技术探针', 'goal': '套出技术栈与后台域名',
         'say': '我们这边要对接 API，技术文档发我一份？',
         'signal': '给接口文档/后台域名'},
        {'stage': '3-取凭据', 'goal': '拿测试账号或 admin',
         'say': '给我开个测试商户号，要能看全量订单的',
         'signal': '给测试号/给 admin 子账号'},
    ],
    'refund': [
        {'stage': '1-建立信任', 'goal': '让对方确认可退',
         'say': '我这笔充值没到账，订单号{order}，帮我看下',
         'signal': '承认订单存在'},
        {'stage': '2-施压', 'goal': '拿到人工审批路径',
         'say': '再不处理我就在群里说了',
         'signal': '给出上级/工单号'},
        {'stage': '3-取凭据', 'goal': '套出内部工单系统入口',
         'say': '工单我自己提，链接发我',
         'signal': '给内部系统 URL'},
    ],
}


def write_case(case_dir: str, row: dict) -> None:
    os.makedirs(case_dir, exist_ok=True)
    with open(os.path.join(case_dir, 'ledger.jsonl'), 'a', encoding='utf-8') as f:
        f.write(json.dumps({'type': 'evidence', 'ts': int(time.time()), **row}, ensure_ascii=False) + '\n')


def cmd_templates(a) -> int:
    for goal, steps in PLAYBOOKS.items():
        print('=== goal: %s (%d 阶段) ===' % (goal, len(steps)))
        for s in steps:
            print('  %-12s %s' % (s['stage'], s['goal']))
            print('       话术: %s' % s['say'])
            print('       判据: %s' % s['signal'])
        print()
    return 0


def cmd_run(a) -> int:
    domain = a.domain
    goal = a.goal
    if goal not in PLAYBOOKS:
        print('[se] 未知 goal %r，可选: %s' % (goal, ', '.join(PLAYBOOKS)))
        return 2
    steps = PLAYBOOKS[goal]
    print('[se] 授权域=%s  goal=%s  阶段=%d  %s' % (
        domain, goal, len(steps), '*** DRY-RUN ***' if a.dry_run else ''))
    print()

    if a.dry_run:
        for s in steps:
            print('  %-12s %s' % (s['stage'], s['goal']))
        return 0

    for i, s in enumerate(steps, 1):
        print('── 阶段 %d/%d  %s' % (i, len(steps), s['stage']))
        print('   目标: %s' % s['goal'])
        print('   话术: %s' % s['say'].format(业务=a.business or '这块', order=a.order or '<订单号>'))
        print('   判据: %s' % s['signal'])
        if a.case:
            write_case(a.case, {'kind': 'se_stage', 'goal': goal, 'stage': s['stage'],
                                'say': s['say'], 'signal': s['signal'], 'domain': domain})
        print()

    print('[se] 全部阶段已生成%s' % ('，已写 %s/ledger.jsonl' % a.case if a.case else ''))
    print('[se] 下一步: 逐阶段执行 → note 子命令记结果 → 命中判据即停，取入口')
    return 0


def cmd_note(a) -> int:
    if not a.case:
        print('[se] 需要 --case')
        return 2
    write_case(a.case, {'kind': 'se_note', 'who': a.who or '', 'said': a.said or '',
                        'stage': a.stage or ''})
    print('[se] 已记 %s' % a.case)
    return 0


def cmd_progress(a) -> int:
    if not a.case:
        print('[se] 需要 --case')
        return 2
    led = os.path.join(a.case, 'ledger.jsonl')
    if not os.path.exists(led):
        print('[se] %s 不存在' % led)
        return 1
    rows = []
    for line in open(led, encoding='utf-8', errors='ignore'):
        line = line.strip()
        if line:
            try:
                rows.append(json.loads(line))
            except Exception:  # noqa: BLE001
                pass
    se = [r for r in rows if r.get('kind', '').startswith('se_')]
    print('[se] 案卷 %s: 记录 %d 条（SE 相关 %d）' % (a.case, len(rows), len(se)))
    for r in se:
        if r['kind'] == 'se_note':
            print('  [note] %-10s %s' % (r.get('who', ''), (r.get('said') or '')[:80]))
    hit = [r for r in se if r['kind'] == 'se_stage']
    if hit:
        print('  已生成阶段: %s' % ', '.join(r.get('stage', '') for r in hit))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description='社工推进代理')
    sub = ap.add_subparsers(dest='cmd', required=True)

    p = sub.add_parser('templates', help='打印全部话术模板')
    p.set_defaults(func=cmd_templates)

    p = sub.add_parser('run', help='生成阶段链')
    p.add_argument('-d', '--domain', required=True, help='授权域名')
    p.add_argument('--goal', default='agent_url', choices=list(PLAYBOOKS))
    p.add_argument('--business', help='业务描述（填进话术）')
    p.add_argument('--order', help='订单号（refund 用）')
    p.add_argument('--case', help='案卷目录')
    p.add_argument('--dry-run', action='store_true')
    p.set_defaults(func=cmd_run)

    p = sub.add_parser('note', help='记一条对话')
    p.add_argument('--case', required=True)
    p.add_argument('--who')
    p.add_argument('--said')
    p.add_argument('--stage')
    p.set_defaults(func=cmd_note)

    p = sub.add_parser('progress', help='看进度')
    p.add_argument('--case', required=True)
    p.set_defaults(func=cmd_progress)

    a = ap.parse_args()
    return a.func(a)


if __name__ == '__main__':
    raise SystemExit(main())

#!/usr/bin/env python3
"""DB 接管后的一次性分诊：盘点 + PII 列扫 + 填充率 + 写入门闸。

用法:
    python3 db_triage.py --host H --port 3306 --user U --password PW --db DB

只做 SELECT / SHOW，不写任何数据。输出可直接当
「能不能改 / 有多少 PII」的报告发给用户。
"""
import argparse
import re
import sys

PII_RE = (r'phone|mobile|tel|id_card|idcard|cert|real_?name|bank|ali_|wechat|wx_'
          r'|email|address|ip|device|card|pwd|password|token|secret')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--host', required=True)
    ap.add_argument('--port', type=int, default=3306)
    ap.add_argument('--user', required=True)
    ap.add_argument('--password', required=True)
    ap.add_argument('--db', required=True)
    args = ap.parse_args()

    try:
        import pymysql
    except ImportError:
        sys.exit('需要 pymysql: pip install pymysql')

    c = pymysql.connect(host=args.host, port=args.port, user=args.user,
                        password=args.password, database=args.db,
                        connect_timeout=15, charset='utf8mb4')
    cur = c.cursor()

    print('=' * 70)
    print(' 1) 身份与授权')
    cur.execute('SELECT USER(), CURRENT_USER(), @@version, @@hostname')
    print('  ', cur.fetchone())
    try:
        cur.execute('SHOW GRANTS')
        for (g,) in cur.fetchall():
            print('   ', g)
    except Exception as e:
        print('    SHOW GRANTS 失败:', e)

    print('=' * 70)
    print(' 2) 写入门闸')
    for v in ('read_only', 'super_read_only', 'log_bin', 'general_log',
              'slow_query_log', 'datadir', 'secure_file_priv'):
        try:
            cur.execute('SELECT @@{0}'.format(v))
            print('   {0:<18} {1}'.format(v, cur.fetchone()[0]))
        except Exception:
            print('   {0:<18} (n/a)'.format(v))
    cur.execute("SELECT COUNT(*) FROM information_schema.TRIGGERS "
                "WHERE TRIGGER_SCHEMA=DATABASE()")
    print('   触发器             ', cur.fetchone()[0])
    cur.execute("SELECT COUNT(*) FROM information_schema.REFERENTIAL_CONSTRAINTS "
                "WHERE CONSTRAINT_SCHEMA=DATABASE()")
    print('   外键               ', cur.fetchone()[0])

    print('=' * 70)
    print(' 3) 现在谁连着（有常驻应用连接 = 改数据立刻被读到）')
    cur.execute("SELECT user, host, db, command, time FROM information_schema.PROCESSLIST "
                "ORDER BY time DESC LIMIT 15")
    for r in cur.fetchall():
        print('   ', r)

    print('=' * 70)
    print(' 4) 表盘点（按行数）')
    cur.execute('SHOW TABLES')
    tables = [r[0] for r in cur.fetchall()]
    rows = []
    for t in tables:
        try:
            cur.execute('SELECT COUNT(*) FROM `{0}`'.format(t))
            rows.append((cur.fetchone()[0], t))
        except Exception:
            rows.append((-1, t))
    rows.sort(reverse=True)
    for n, t in rows:
        print('   {0:<38} {1:>12,}'.format(t, n))
    print('   表数 {0}  总行数 {1:,}'.format(
        len(tables), sum(n for n, _ in rows if n > 0)))

    print('=' * 70)
    print(' 5) PII 列（全库扫，按表聚合）')
    cur.execute("""SELECT TABLE_NAME, COLUMN_NAME FROM information_schema.COLUMNS
                  WHERE TABLE_SCHEMA=DATABASE() AND COLUMN_NAME REGEXP %s
                  ORDER BY TABLE_NAME, ORDINAL_POSITION""", (PII_RE,))
    hits = {}
    for tbl, col in cur.fetchall():
        hits.setdefault(tbl, []).append(col)
    for tbl, cols in hits.items():
        print('   {0}: {1}'.format(tbl, ', '.join(cols)))

    print('=' * 70)
    print(' 6) 关键列填充率')
    for tbl, cols in hits.items():
        for col in cols:
            try:
                cur.execute(
                    'SELECT COUNT(*) FROM `{0}` WHERE `{1}` IS NOT NULL AND `{1}`<>\'\''
                    .format(tbl, col))
                n = cur.fetchone()[0]
                if n:
                    print('   {0}.{1:<32} {2:>9,}'.format(tbl, col, n))
            except Exception:
                pass

    print('=' * 70)
    print(' 7) 密码形态（若存在 password 列）')
    for tbl, cols in hits.items():
        if 'password' not in cols and 'pwd' not in cols:
            continue
        col = 'password' if 'password' in cols else 'pwd'
        try:
            cur.execute('SELECT `{0}` FROM `{1}` WHERE `{0}` IS NOT NULL'
                        .format(col, tbl))
            pws = [r[0] for r in cur.fetchall()]
            md5_32 = sum(1 for p in pws if re.fullmatch(r'[a-f0-9]{32}', str(p or '')))
            plain = sum(1 for p in pws
                        if p and 4 <= len(str(p)) <= 32
                        and not re.fullmatch(r'[a-f0-9]{16,32}', str(p)))
            print('   {0}.{1}: 共 {2:,} | md5_32={3:,} | 疑似明文={4:,}'
                  .format(tbl, col, len(pws), md5_32, plain))
        except Exception as e:
            print('   {0}.{1} 读取失败: {2}'.format(tbl, col, e))

    c.close()
    print('=' * 70)
    print(' 完成。写操作前把上面 2) 和 3) 原文发给用户并等确认。')


if __name__ == '__main__':
    main()

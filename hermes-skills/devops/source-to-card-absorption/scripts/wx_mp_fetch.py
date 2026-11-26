#!/usr/bin/env python3
"""抓微信公众号长文正文（mp.weixin.qq.com/s/...）。

数据中心 IP 直接 curl / jina / 无头浏览器通常吃「环境异常，完成验证后即可继续访问」，
唯一稳的路径是伪装成微信内置浏览器的 UA + mp.weixin.qq.com Referer。

用法:
    python3 wx_mp_fetch.py 'https://mp.weixin.qq.com/s/XXXX' [-o /tmp/wx_article.txt]

输出: 标题 + 正文纯文本，并打印 TITLE_LEN / BODY_CHARS / LINES / blocked_marker。
判据: BODY_CHARS > 3000 且 blocked_marker == 0 才算抓成功。
"""
import re, sys, html, argparse, subprocess

UA = ('Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 '
      '(KHTML, like Gecko) Mobile/15E148 MicroMessenger/8.0.49(0x18003128) '
      'NetType/WIFI Language/zh_CN')


def fetch(url: str) -> str:
    p = subprocess.run(['curl', '-sL', '--max-time', '40', '-A', UA,
                        '-H', 'Referer: https://mp.weixin.qq.com/', url],
                       capture_output=True, text=True)
    return p.stdout or ''


def extract(h: str):
    t = re.search(r'<h1[^>]*id="activity-name"[^>]*>(.*?)</h1>', h, re.S)
    title = html.unescape(re.sub('<[^>]+>', '', t.group(1))).strip() if t else ''
    m = re.search(r'<div[^>]*id="js_content"[^>]*>(.*?)</div>\s*<script', h, re.S) \
        or re.search(r'id="js_content"[^>]*>(.*)', h, re.S)
    if not m:
        return title, '', h.count('环境异常')
    body = m.group(1)
    body = re.sub(r'<(script|style)[^>]*>.*?</\1>', '', body, flags=re.S)
    body = re.sub(r'<br\s*/?>', '\n', body)
    body = re.sub(r'</(p|div|section|li|h[1-6]|tr)>', '\n', body)
    body = re.sub(r'<td[^>]*>', ' | ', body)
    body = re.sub(r'<[^>]+>', '', body)
    body = html.unescape(body)
    body = re.sub(r'[ \t\u00a0]+', ' ', body)
    body = re.sub(r'\n{3,}', '\n\n', body).strip()
    return title, body, h.count('环境异常')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('url')
    ap.add_argument('-o', '--out', default='/tmp/wx_article.txt')
    a = ap.parse_args()
    h = fetch(a.url)
    title, body, blocked = extract(h)
    with open(a.out, 'w', encoding='utf-8') as f:
        f.write((title + '\n\n' if title else '') + body + '\n')
    print(f'HTML {len(h)} | TITLE_LEN {len(title)} | BODY_CHARS {len(body)} | '
          f'LINES {body.count(chr(10))} | blocked_marker {blocked} | out {a.out}')
    if len(body) < 500:
        print('WARN: 正文过短，多半是验证页/环境异常壳 — 换出口或改抓归档')


if __name__ == '__main__':
    main()

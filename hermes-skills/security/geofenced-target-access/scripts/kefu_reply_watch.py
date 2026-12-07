#!/usr/bin/env python3
"""
通用「客服是否回话」盯梢（cron no_agent 用：有变化才打印，否则静默）。

前置:
  1) 本机 Chrome 已带 --remote-debugging-port=9222 在跑（脚本连 CDP，不自己拉进程）
  2) 会话 URL 从目标 API 取，例如 GET /v1/serviceurl（普通用户 token 即可）:
     https://kfalv.<saas>/<tenant>/chatlink*.html?phone=<REG_PHONE>&pid=<EID>&userName=<REG_PHONE>

用法:
  python3 kefu_reply_watch.py "<chat_url>" [state_file]
  cron: no_agent=true, script=kefu_reply_watch.py（参数写死在这个文件的 DEFAULTS 里更省事）

判据:
  - body 里出现离线文案（OFFLINE_HINTS）= 客服不在线，静默退出（记 state 但不输出）
  - 在线上且正文相对上次有变化 → 打印全文（cron 会把 stdout 原样推给用户）
"""
import sys, os, time

DEFAULT_URL = ""          # 填进来，或命令行第一个参数传
DEFAULT_STATE = "/tmp/kefu_last.txt"

OFFLINE_HINTS = ["客服忙坏了正在休息", "当前客服不在线", "客服不在线", "offline"]
NOISE = ["More messages", "This conversation has ended", "Continue chatting", "Leave a message",
         "Please leave a message", "Name*", "Telephone", "E-mail", "Message*", "Upload", "Submit",
         "Up to 3 pictures", "在线客服"]


def main():
    url = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_URL
    state = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_STATE
    if not url:
        return 0
    from playwright.sync_api import sync_playwright
    txt = ""
    with sync_playwright() as p:
        b = p.chromium.connect_over_cdp("http://127.0.0.1:9222")
        ctx = b.contexts[0] if b.contexts else b.new_context()
        pg = ctx.new_page()
        try:
            pg.goto(url, wait_until="domcontentloaded", timeout=40000)
            time.sleep(8)
            txt = pg.inner_text("body")
        finally:
            pg.close()

    flat = " ".join(txt.split())
    offline = any(h in flat for h in OFFLINE_HINTS)
    clean = flat
    for n in NOISE:
        clean = clean.replace(n, " ")
    clean = " ".join(clean.split())

    prev = open(state).read().strip() if os.path.exists(state) else ""
    if clean == prev:
        return 0
    open(state, "w").write(clean)
    if offline or len(clean) <= 30:
        return 0
    print("【客服有新消息】")
    print(txt[:1500])
    return 0


if __name__ == "__main__":
    sys.exit(main())

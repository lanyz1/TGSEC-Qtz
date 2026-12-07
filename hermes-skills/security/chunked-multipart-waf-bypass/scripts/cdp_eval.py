#!/usr/bin/env python3
"""Raw CDP driver: evaluate JS in a headless Chrome tab.

Use when the harness cannot attach to a browser. Start Chrome first:
  google-chrome --headless=new --no-sandbox --disable-gpu \
      --remote-debugging-port=9222 --remote-allow-origins=* \
      --user-data-dir=/tmp/chrome-cdp about:blank

Then:
  python3 cdp_eval.py https://target/page "document.title"
  python3 cdp_eval.py https://target/page "document.body.innerText" --wait 6 --ua mobile

Requires: pip install websocket-client requests
"""
import argparse
import json
import time

import requests
import websocket

MOBILE_UA = ('Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) '
             'AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 MicroMessenger/8.0.40')
DESKTOP_UA = ('Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 '
              '(KHTML, like Gecko) Chrome/124.0 Safari/537.36')


def new_tab(url='about:blank'):
    return requests.put(f'http://127.0.0.1:9222/json/new?{url}', timeout=10).json()


def rpc(ws, method, params=None, mid=[0]):
    mid[0] += 1
    ws.send(json.dumps({'id': mid[0], 'method': method, 'params': params or {}}))
    while True:
        m = json.loads(ws.recv())
        if m.get('id') == mid[0]:
            return m


def ev(ws, expr):
    r = rpc(ws, 'Runtime.evaluate', {'expression': expr, 'returnByValue': True, 'awaitPromise': True})
    return r.get('result', {}).get('result', {}).get('value')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('url')
    ap.add_argument('expr')
    ap.add_argument('--wait', type=float, default=5)
    ap.add_argument('--ua', choices=['desktop', 'mobile'], default='mobile')
    a = ap.parse_args()

    tab = new_tab('about:blank')
    ws = websocket.create_connection(tab['webSocketDebuggerUrl'], timeout=20)
    rpc(ws, 'Page.enable')
    rpc(ws, 'Network.setUserAgentOverride', {'userAgent': MOBILE_UA if a.ua == 'mobile' else DESKTOP_UA})
    rpc(ws, 'Page.navigate', {'url': a.url})
    time.sleep(a.wait)
    print(ev(ws, a.expr))
    ws.close()


if __name__ == '__main__':
    main()

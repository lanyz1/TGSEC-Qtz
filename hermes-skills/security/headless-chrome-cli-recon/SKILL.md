---
name: headless-chrome-cli-recon
aliases: ["不开devtools怎么抓xhr", "无头浏览器抓接口", "js页面接口怎么全抓下来"]
description: Use when a JS page's XHRs must be captured without CDP.
---

# Headless Chrome from the CLI: render, capture, replay

When a page assembles its API calls at runtime (obfuscated bundles, chat widgets, polled endpoints) static grep of the JS yields nothing useful. Drive a headless browser directly from the shell — no Playwright bindings, no CDP client — and read the traffic it produces. This is faster to stand up than any automation stack and enough for recon.

## Find a browser binary

```bash
ls ~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome 2>/dev/null | head -1
# or: which google-chrome chromium 2>/dev/null
```

Some installs place the binary under `chrome-linux64/` while tools hardcode `chrome-linux/`. A symlink fixes those without reinstalling:

```bash
cd ~/.cache/ms-playwright/chromium-*/ && ln -sfn chrome-linux64 chrome-linux
```

## Render a page (post-JS DOM)

```bash
CHROME=$(ls ~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome | head -1)
$CHROME --headless --no-sandbox --disable-gpu --disable-dev-shm-usage \
  --virtual-time-budget=15000 --dump-dom "https://target/page" > /tmp/page.html
```

`--virtual-time-budget` is the wait clock. Give chat widgets and polled pages 10–15 s; a smaller value dumps the shell before any XHR fires and you conclude wrongly that the page is static.

Screenshot instead of DOM: `--screenshot=/tmp/shot.png --window-size=1280,2000`.

## Capture every request the page makes

```bash
$CHROME --headless --no-sandbox --disable-gpu --disable-dev-shm-usage \
  --log-net-log=/tmp/netlog.json --net-log-capture-mode=IncludeSensitive \
  --virtual-time-budget=15000 --dump-dom "https://target/page" > /dev/null
```

The NetLog is Chrome's own event graph: every request appears as a `url` string somewhere in a deep tree. Walk it, dedupe, filter:

```python
import json
d = json.load(open('/tmp/netlog.json'))
urls = set()
def walk(o):
    if isinstance(o, dict):
        for k, v in o.items():
            if k in ('url', 'URL') and isinstance(v, str):
                urls.add(v)
            walk(v)
    elif isinstance(o, list):
        for x in o: walk(x)
walk(d)
for u in sorted(urls):
    if 'api' in u or 'chat' in u or 'tenant' in u:
        print(u)
```

This is the reliable way to recover endpoints assembled inside an obfuscated bundle (`_0x…` identifiers, string arrays). Do not try to deobfuscate — capture at runtime, then replay the discovered URLs with `curl`.

## After capture

- Replay each endpoint with `curl` and vary one parameter at a time; the browser was only needed to learn the URL shape and headers (`Referer`, `X-Requested-With`, custom UA string).
- Many APIs want POST with an empty body: send `-H 'Content-Length: 0' -d ''`, otherwise the server answers 411.
- Copy the `Referer` from the netlog entry — several widget backends check it.

## Pitfalls

- **`--dump-dom` covers only the top document.** Widget/chat content usually lives in an iframe, which is a separate document; the iframe's URL appears in the netlog — fetch that URL directly, or the DOM you get will look empty.
- **`--virtual-time-budget` too low** → XHR never fires, page looks static. Raise it before concluding anything about the app.
- **Obfuscated bundles**: grep finds nothing because paths are concatenated at runtime. NetLog is the answer, not prettier.
- **A successful `--dump-dom` does not prove a headless automation library will work** — the CLI path is independent and is often the quickest way to unblock.

## Related pattern: hosted chat/widget tenants

Support-chat SaaS widgets load from a tenant id embedded in the loader URL (`chatlink.html?cptid=…`). Once captured, `api/chat/init`, `api/chat/start`, `api/chat/send`, `api/chat/polling` are typical. A tenant-config endpoint called as `POST /api/chat/init?cptid=<id>` with an empty body often returns operator identity for free: display name, account id, logo URL and the object-storage domain. That is OSINT-grade attribution, not an exploit — collect it and move on; do not attack the SaaS itself, other tenants share it.

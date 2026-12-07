# 无头 Chromium 抓落地页 Network（最小可用）

落地页的配置请求只在 JS 初始化时发出，`curl` 静态取 HTML 看不到。用 CDP 跑一遍真浏览器最省事。

## 启动

```python
proc = subprocess.Popen([CHROME, "--headless=new", "--no-sandbox", "--disable-gpu",
    "--remote-debugging-port=9333", "--window-size=430,900",
    "--user-agent=Mozilla/5.0 (Linux; Android 13; Pixel 7) ... Chrome/120 Mobile Safari/537.36",
    "--disable-blink-features=AutomationControlled", "about:blank"])
```

`CHROME` = `/root/.cache/ms-playwright/chromium-*/chrome-linux64/chrome`（注意是 `chrome-linux64`，
不是老的 `chrome-linux`）。

## WebSocket 403 的修法（必踩）

连 CDP 会报：

```
Handshake status 403 Forbidden — Rejected an incoming WebSocket connection from the http://127.0.0.1:9333 origin.
```

`--remote-allow-origins=*` 经常不管用。直接让客户端不发 Origin：

```python
ws = websocket.create_connection(ws_url, timeout=30, suppress_origin=True)
```

这一条是稳定解法。

## 抓什么

```python
send("Network.enable"); send("Page.enable")
send("Page.navigate", {"url": URL})
# 循环 recv：
#   Network.requestWillBeSent  → url / method / postData
#   Network.responseReceived   → 对含 /api/ /download/ config json 的 URL 记 requestId
# 结束后 Network.getResponseBody(requestId=...) 取明文响应体
```

看三样东西：
1. 配置接口的完整 query（`aff_code`、`tpl`、`channel`）—— 直接拿去 curl 复现；
2. 回传域（`batchReport.json`）有几个，是不是带裸 IP:端口；
3. 加载了哪些 SDK（`landing-sdk*.js` / `crypto-js.min.js`）—— 那就是下一步要读的硬编码 key 所在。

## 别把浏览器留在那里

the process 不会自己退：结束时 `pkill -x chrome`（用 `-x` 精确匹配进程名，
不要用 `pkill -f` —— 模式串出现在自己这条命令里会把当前 shell 一起杀掉）。

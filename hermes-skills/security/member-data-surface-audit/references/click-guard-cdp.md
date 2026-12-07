# `_guard` / botion 点选验证码全链(2026-11 如意 CDN 实测通关)

> 结论先放前面:这套 guard **技术上是可完全打通的**(PoW 秒解 + vision 识别点选 + CDP 真实点击),但<目标IM>案里过完之后回 **530「域名未配置」** —— CDN 侧没配回源,整条是空壳。**啃之前先验后端活不活。**

## 三层结构

```
/_guard/html.js?js=click_html   → 53 B 桩,拉完整 JS
/_guard/pow.js?v=8              → gzip
/_guard/click.js                → gzip
```

`curl` 回来的 `.js` 直接读会是二进制 —— 是 gzip,`gzip -dc x.js > x_raw.js` 再读。

## 第一层:17-bit PoW

```
GET /_guard/pow.json  →  {"salt":"...", "id":"...", "difficulty":17}
解 = SHA256(salt + id + nonce) 前 17 bit 全为 0
```

≈13 万次哈希,秒级。

```python
h = hashlib.sha256(f"{salt}{cid}{nonce}".encode()).digest()
if int.from_bytes(h[:4], 'big') >> (32 - difficulty) == 0:
    hit
```

`POST /_guard/pow.verify {id, nonce}` → 拿 `_pow_` cookie。**之后所有 guard 请求都要带它**,否则 `click.jpg` 回 `pow_required`。

## 第二层:点选图

`GET /_guard/click.jpg`(带 `_pow_`)→ 340x2xx JPEG。但这张**不是点选图**,是干扰项。

真正的图在 DOM 里:

```
.clickableImg  是个空容器,图在 background-image 的 base64 里
.word          是顺序提示图标(base64)
容器 340x191 但图 340x244 → background-size:auto + position:50% 0% → 底部被裁
```

每次以 `file main_img.png` 实测尺寸 + vision 重新定坐标,别复用上次的。

## 第三层:提交是客户端加密

`click.js` 是 javascript-obfuscator 混淆(字符串数组 + base64 自定义字母表 + 索引偏移),解开后确认:**提交体是 `btoa(RC4(坐标))`,前端只用 canvas 记坐标,没有明文提交端点**。

→ 不要在 Python 里复刻加密。**直接上 CDP 打真实鼠标事件。**

```python
# Input.dispatchMouseEvent: mousePressed → mouseReleased,逐点打
```

## CDP 证书坑(踩过两次)

- `Security.setIgnoreCertificateErrors` 是 **page 级**,导航后失效 → 新页面又冒证书错误
- 正确做法:**起独立 Chrome 实例**

```bash
--headless=new --remote-debugging-port=9333 \
--user-data-dir=/tmp/chrome-guard \
--ignore-certificate-errors --no-sandbox
```

## 判定出口

- 过完 guard 回 `530` / `520` /「域名未配置」→ **后端不存在,收手**
- 过完 guard 回正常 200 → 后端活着,再往下打业务

---
name: self-hosted-cdn-js-challenge-bypass
aliases: ["自建CDN验证过不去", "滑块卡住进不去", "算力验证怎么过", "前端挑战一直转圈"]
description: Use when a CDN gates you with PoW or slider captcha.
version: 1.0.0
license: MIT
platforms: [linux]
tags: [cdn, waf, proof-of-work, captcha, slider, opencv, node, bypass]
---

# 自建 CDN 的 PoW + 滑块挑战绕过

> 适用：访问目标返回的不是应用页，而是一个 `<title>Security</title>` 的挑战页。
> 常见于国产自建 CDN（`Server: Fastcdn-190`）、腾讯 EdgeOne（`eo-log-uuid`、`eo-cache-status`）
> 以及各类白牌盘口自研 WAF。
>
> 两道闸串联：**PoW 算力题 → 滑块验证码**，过了才发 cookie 放行到源站。

## 识别

```bash
curl -sk -o /tmp/c.html -w '%{http_code} %{size_download}\n' "https://target/path" -X POST -d "d=$(echo -n 'web.example.com'|base64)"
grep -oE '<title>[^<]*</title>' /tmp/c.html      # <title>Security</title> = 挑战页
```

自研盘口常见前置：先请求一个「前哨页」（`var _d="..."` + `var _k=...`），
base64 + 双段 XOR 解出真实域名 + 路径 + 端口（端口常递增，如 44698–44705）。

```python
A = base64.b64decode(seg1); B = base64.b64decode(seg2)
plain = bytes(A[i] ^ B[i % len(B)] for i in range(len(A)))
```

## 第一闸：PoW

挑战页里两段 `atob('...'+'...')`，XOR 解出配置：`{"t":1000,"s":153615,"d":10000}`
（最小耗时 ms / seed / 迭代次数）。

**坑：变量名和算法常量每次都随机化。** 实测同一天两次抓到：
`*71` / `*79` 换 `+53437 >>> 3 ^ i`，硬编码必失败，通用正则也追不上。

**正解：把页面里的原始循环体抠出来交给 node 执行**，自己只负责注入 seed 和打印结果。

```python
m = re.search(r"for\(var i=0;i<(_\w+);i\+\+\)\{(.*?)\}var (_\w+)=_\w+\.toString\(16\)", html, re.S)
iv, body, acc = m.group(1), m.group(2), re.search(r"(_\w+)\s*=", m.group(2)).group(1)
js  = f"var {iv}={cfg['d']};var {acc}=0;"
for v in set(re.findall(r"_\w+", body)) - {acc, 'i'}:
    js += f"var {v}={cfg['s']};"      # 其余变量都填 seed
js += f"for(var i=0;i<{iv};i++){{{body}}}console.log({acc}.toString(16));"
subprocess.run(['node', p], capture_output=True, text=True)
```

**提交太快会被判机器人**（配置要求最小耗时 `t=1000`）→ 提交前 `sleep(cfg['t']/1000 + 0.2)`。

PoW 通过后服务端返回 `{"need_captcha":true,"cr":"<base64 的真实 URL>"}`。

## 第二闸：滑块

### 必须固定 CDN 节点，否则永远「验证已过期」

验证码 token 存在**单个 CDN 节点的内存**里。域名有多个 A 记录时，取图请求落到节点 A、
verify 请求落到节点 B → 服务端找不到 token → `{"need_refresh":true,"message":"验证已过期"}`。

```python
import socket
IP = "4.190.169.73"          # 从 dig 里挑一个
orig = socket.getaddrinfo
def patched(host, port, *a, **k):
    if isinstance(host, str) and host.endswith('.target.app'):
        return orig(IP, port, *a, **k)
    return orig(host, port, *a, **k)
socket.getaddrinfo = patched
```

换节点就重新抓一遍图。**这是本题最耗时的坑，先做这一步再调识别算法。**

### 验证码页必须带 `t` 参数

直接拼 `/__captcha/show?site_id=...&host=...` 拿到的页**能出图**，但 token 是临时的、提交即「已过期」。
正路：GET 服务端给的 `cr` URL，它会 302 到带 `t=<加密串>.<hash>` 的地址，跟随重定向后拿到的 token 才有效。

### 缺口定位：matchTemplate 必须限制 y 行

拼图块是 40×40，配置里有 `_params={"py":24,...}`（拼图块所在行）。
**不限制 y 就会匹配到背景图里另一处相似纹理**，score 看着很高（0.94）但位置是错的。

```python
y0, y1 = max(0, py-4), min(bg.shape[0], piece_h+py+4)
res = cv2.matchTemplate(bg[y0:y1, :], tmpl, cv2.TM_CCOEFF_NORMED, mask=alpha)
_, score, _, loc = cv2.minMaxLoc(res)
gap_x = loc[0]; gap_y = loc[1] + y0
```

提交值 = `gap_x + 拼图半宽`（`_hco = puzzle_size/2`），不是 `gap_x`。

### 轨迹

```python
trace = [{"x": round((1-(1-f)**3)*trackW, 2),          # 缓出曲线
          "y": random.choice([0,0,0,1,-1]),             # 轻微抖动
          "t": int(dur*f)} for f in (i/steps for i in range(1, steps+1))]
```

`steps` 30–45、`dur` 900–1500ms，末点强制等于 `trackW`。实测 `human_score: 80` 通过。

## 成功后

响应带 `{"success":true,"human_score":80,"c":"_u=atob('...')"}` 和 `Set-Cookie: _cdn_v=...`。
带上 cookie + 回到原路径即拿到源站页面。

**注意**：过了挑战只代表能访问源站，**不代表源站有业务** —— 实测多个前哨域名源站是空的
宝塔默认页（`恭喜，站点创建成功！`，808 字节）。先看响应再谈下一步。

## Pitfalls

- 把 PoW 变量名/常量硬编码 → 每次改版必挂。扣原始循环体交 node 是唯一稳的
- 不固定 CDN 节点就调滑块算法 → 会误以为是识别不准，其实是 session 丢了
- 直接拼 `/__captcha/show` 不带 `t` → token 永远无效
- matchTemplate 不限 y → 高分错位
- 提交前不 sleep 到 `cfg['t']` → 判机器人
- 挑战页 body 里 `_params` 的 `r`/`puzzle_size` 不是缺口坐标，别拿它当答案

## 参考

- 输出验证码 SDK 的站：`/p/controller/yzm.js` 一类文件里能直接读 `apiEndpoint`、
  `captcha_id`/`offset`/`duration`/`trail` 提交字段
- 关联：`waf-js-challenge-bypass`、`acw-js-challenge-waf-bypass`、`captcha-ocr`、`gocaptcha-automation`

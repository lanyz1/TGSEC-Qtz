---
name: selfbuilt-cdn-pow-slider-bypass
aliases: ["自建CDN又是算力又是滑块", "滑块加算力怎么过", "验证码拼图过不去", "两层校验卡死了"]
description: Use when a self-built CDN gates with PoW plus slider.
category: security
---

# 自研 CDN PoW + 滑块验证码 bypass

## 识别特征
- 响应 `<title>Security</title>`，页面含 canvas/webgl/audio 指纹、`debugger` 反调试、`atob(...)` 混淆配置
- 挑战页需 POST，body 形如 `d=<base64(host)>`
- 相关端点：`/.cdn/challenge/verify`、`/__captcha/show`、`/__captcha/verify`

## 头号坑：验证码 token 存在单个 CDN 节点内存
域名泛解析到 5+ 节点，若 `/__captcha/show` 与 `/__captcha/verify` 落到不同节点 →
`{"need_refresh":true,"message":"验证已过期，请刷新页面"}`。
**必须全程固定一个节点 IP**（monkeypatch DNS，别改 hosts）：

```python
import socket
IP = "4.190.169.73"      # 先 getent hosts <随机子域>.<域名> 取一个
dom = ".zzins.app"        # 目标泛域名
orig = socket.getaddrinfo
socket.getaddrinfo = lambda h, p, *a, **k: (
    orig(IP, p, *a, **k) if isinstance(h, str) and h.endswith(dom) else orig(h, p, *a, **k))
```

## 步骤

### 1. 拿混淆配置
POST 挑战页（`d=base64(目标域名)`），页内两段 `atob('a'+'b'...)` 拼接 base64 后按位 XOR：

```python
calls = re.findall(r"atob\(((?:'[^']*'\s*\+?\s*)+)\)", html)
b64 = lambda e: ''.join(re.findall(r"'([^']*)'", e))
A, B = base64.b64decode(b64(calls[0])), base64.b64decode(b64(calls[1]))
cfg = json.loads(bytes(A[i] ^ B[i % len(B)] for i in range(len(A))).decode())
# -> {"t": 1000(最小耗时ms), "s": 153615(seed), "d": 10000(迭代次数)}
```

### 2. PoW：不要手工复刻算法
变量名与常量每次都随机（`*71` vs `*79`、`+53437 >>>3 ^i`），硬编码必失败。
正则抠出页面**原始循环体**，拼成 JS 丢给 node 跑：

```python
m = re.search(r"for\(var i=0;i<(_\w+);i\+\+\)\{(.*?)\}var (_\w+)=_\w+\.toString\(16\)", html, re.S)
iv, body = m.group(1), m.group(2)
acc = re.search(r"(_\w+)\s*=", body).group(1)
js = f"var {iv}={cfg['d']};var {acc}=0;"
for sv in set(re.findall(r"_\w+", body)) - {acc, 'i'}:
    js += f"var {sv}={cfg['s']};"
js += f"for(var i=0;i<{iv};i++){{{body}}}console.log({acc}.toString(16));"
# subprocess.run(['node', tmpfile]) 取 stdout
```

### 3. 提交 PoW + 拿验证码页
- `time.sleep(cfg['t']/1000 + 0.2)` —— 提交过快会被判机器人
- POST `/.cdn/challenge/verify`：`answer/seed/ts/site_id/fingerprint/fp_data/bot_flags/challenge_token`
- 返回的 `cr` 是 base64 真实 URL；`site_id` 从挑战页正则取
- GET `/__captcha/show?site_id=&redirect=&host=&port=&scheme=` —— **参数一个都不能少**，自己拼 URL 少参数 → token 无效，现象同样是「验证已过期」

### 4. 滑块缺口定位（OpenCV）
页内 `bgImg.src` / `pieceImg.src` 是 base64 PNG（背景 300x150，拼图 40x40 带 alpha）。
**必须用 alpha 做 mask，并把搜索行限制在 `_params.py`（拼图块 y）±4**，否则会错配到别的行（分数照样 0.9+ 但位置错）：

```python
res = cv2.matchTemplate(bg[y0:y1, :], tmpl, cv2.TM_CCOEFF_NORMED, mask=alpha)
_, score, _, loc = cv2.minMaxLoc(res)
gap_x = loc[0]
```

### 5. 提交滑块
- `x = gap_x + puzzle_size/2`（拼图**中心**，不是左边缘）
- `time` 900–1500ms
- `trace`：ease-out 三次曲线 30–45 点，y 抖动 ±1，t 线性分布
- `submit_nonce` 32 hex，`fp` 传 `"0"`
- 成功返回 `human_score`（70–90 正常）、`_cdn_v` cookie、`c` 字段里 `atob('真实URL')`

### 6. 带 cookie 访问真实站点
cookie 绑定刚才那个随机子域 + 端口，用同一 opener + 同一固定 IP 访问。

## 过完之后的判读（省时间）
真实页面若为 808B 的「恭喜，站点创建成功！」= **宝塔默认页 / 空站点**，说明这批前哨域名只是导流跳板，无业务面。别继续投时间，转去打同一台宝塔的其他站点或换目标。

## 常见假信号
- `PUT /shell.php` 404、`/phpinfo.php` 404：纯静态宝塔默认站，无 PHP 解析
- CDN 只转发业务端口（如 44698），面板 8888/8443/21 一律不可达
- Host 头改 `127.0.0.1:8888` → TLS/SNI 不匹配直接 000，不是绕过成功

## 参考实现
`/root/engagements/hwzbinfo/{cdn_pow.py, solve_v4.py, bt_put.py, batch_front.py}`

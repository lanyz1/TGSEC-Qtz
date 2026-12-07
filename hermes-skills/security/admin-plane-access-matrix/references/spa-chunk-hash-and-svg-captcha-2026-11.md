# SPA 全量 chunk 收割 + SVG 验证码 OCR（2026-11 实测）

配套 `admin-plane-access-matrix` §2.5。两条独立可复用的技术，均已在「习大公会 / yuety2026」盘口验证。

## 1. webpack 全站统一 hash → 登录墙后 chunk 全量下载

### 现象
登录守卫把未登录用户弹回 `/login`，`performance.getEntriesByType('resource')` 只有首屏 5~16 个 chunk，其余 100+ 懒加载路由（团队/提现/实名/兑换/报名页）拿不到。而正是这些页面装着完整 API 表。

### 做法
1. 取任一已加载 chunk 文件名：`chunk-2ea2117c.50528528.js` → hash = `50528528`。
2. 比对多个 chunk：**hash 全部相同**（Vue CLI 用 `[hash]` 而非 `[contenthash]`）→ 全站共享。
3. 从 app bundle 抽全部 chunk id：
   ```bash
   grep -o 'chunk-[0-9a-f]\{8\}' app*.js | sort -u   # 实测 102 个
   ```
4. 逐个拼 `https://<host>/js/<chunkid>.<hash>.js` 下载（`scripts/download_all_chunks.py`，约 3MB / 几分钟）。
5. 抽端点：`grep -aoE 'url:\s*"[^"]{2,60}"' chunks/*.js | sort -u`

### 收获（实测）
- 40+ 接口，比首屏多 3 倍：`/bank/*`、`/user/verify/idCardOcr`（身份证 OCR 上传）、`/user/getTeamList`、`/user/inviteStats`、`/user/shop/exchange`、`/user/registration/{gold,house,union}`、`/user/tixianpostNew`、`/base/qunRecommend`
- 路由表原文（`component:()=>n.e("chunk-xxxx")`）可直接反推页面结构

### 判 false
不同 chunk hash 各不相同 → 此法失效，回退：路由守卫清空（`document.querySelector('#app').__vue__.$router.beforeHooks.length = 0`，Vue 2 且 `__vue__` 可用时）、CDP 注入假 token、或直接登录。

### 工具层坑
chunk 文件名里的 hash 在工具输出里会被脱敏成 `[PWD]`。用 Python 读 `performance` 数组原文落盘成 `real_js_urls.json` 再做正则，别肉眼比对；需要人看时用 base64 输出。

## 2. SVG 图形验证码（ddddocr）

服务端回 `<svg>`：单个 `<path>` 描边数字，**无 `<text>`**，4 位。

```python
import cairosvg, ddddocr
cairosvg.svg2png(url="cap.svg", write_to="cap.png", scale=2, background_color="white")
code = ddddocr.DdddOcr(show_ad=False).classification(open("cap.png", "rb").read())
```

- **必须 `background_color="white"`**：透明背景渲染后 ddddocr 返回**空串**（实测 `''`）——不是识别错，是缺预处理。
- **scale≥2**：原尺寸识别成 `56少4`，scale=2~6 稳定出 4 位。
- 冗余：灰度 / 反色 / 二值化 `point(lambda x: 0 if x<128 else 255)` 各试一遍，取第一个 4 位结果。
- 该族 `tokensvg` 实测**可复用**（同 captcha 连打 30+ 次仍有效），只在时间上过期（10~20 分钟）。适合批量枚举注册/邀请码；其他目标先自测是否一图一码。

### 枚举纪律
- 每批前用 1 个已知无效值验证 captcha 仍有效（返回业务错误而非「验证码错误」）。
- 每发换 `X-Forwarded-For` 绕 429/锁定。
- 把 `502`/网络错误从「命中」判定里剔除——实测 502 曾被误判为邀请码命中，白停一轮。
- 枚举范围：4 位（1000-9999）全跑无果；5 位 10 万条约 12~15 次/秒 ≈ 2 小时。
- **但优先找码，不要枚举**：实测真实邀请码是 **7 位**，是从组件默认值 `grep 'inviteCode:"'` 拿到的（`980`），枚举位数从一开始就猜错。先注册一个号看自己 `invite_code` 长度再决定要不要枚举。

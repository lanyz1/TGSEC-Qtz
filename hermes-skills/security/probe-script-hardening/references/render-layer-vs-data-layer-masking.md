# 渲染层打码 vs 数据面打码：实测对照

同一批数据在三处呈现三种样子，判错任何一处都会得出相反结论。

## 实测样本（2026-11，一个会员盘 + 一个第三方会议平台）

| 观察位置 | 看到的值 | 真实层级 |
|---|---|---|
| 树接口 `lower` 回包 body | `150****9107`，hex = `3135302a2a2a2a39313037`（`2a` = `*`）| **服务端硬打码** |
| 会议分享页 DOM | `176****9372` | 仅渲染层 |
| 同页 XHR `attendees[].name` | `176xxxx9372` 完整 11 位 | **明文** |
| 终端打印 `member_phone` | `186****1599` | 仅**工具回显层**，hex = `18652531599` 明文 |

结论：`****` 这个字符串本身不携带任何层级信息。
必须用「接口原始 body」和「字节 hex」两把尺子分别定位。

## 抓接口原文的最小骨架

优先 XHR 钩子（在页面上下文里跑，再触发一次交互）：

```js
window.__caps = [];
const _o = XMLHttpRequest.prototype.open, _s = XMLHttpRequest.prototype.send;
XMLHttpRequest.prototype.open = function(m, u){ this.__u = u; return _o.apply(this, arguments); };
XMLHttpRequest.prototype.send = function(b){
  this.addEventListener('load', () => window.__caps.push({u: this.__u, r: this.responseText.slice(0, 20000)}));
  return _s.apply(this, arguments);
};
```

拿掉钩子后，把命中的 URL 用 `http.client` 直接重放（多数分享页接口不需要 Cookie）。

## 服务端钳制参数的指纹判据

```python
import hashlib
def fp(obj):
    return hashlib.md5(repr(obj).encode()).hexdigest()

base = fp(post(path, {"level": 1}))
for v in (2, 3, 4, 6, 10):
    print(v, fp(post(path, {"level": v})) == base)   # True => 被钳制
```

实测：`level=1/2/3` 各自不同，`level=4/6/10` 全部与 `level=1` 指纹相同 —— 
服务端把深度钳到 1–3，且 `limit=1000`、`page=2/3` 同样无效。

**止损**：钳制确定后，把该接口的实测最大行数当硬上限写进交付口径，
不要写「再试试更深」的循环 —— 它永远返回同一批。

## 展示型列表当名册用

```
GET .../excellent/team?page=N   每页 10 条，total=324，标题 "优秀团队长<实名>"
```

判据顺序：先读 `total` / `last_page` → 再确认 `page` 真的生效（相邻两页 body 指纹不同）
→ 才决定翻全量。`total` 存在但 `page` 被忽略，是另一种钳制（见上）。

## 自检

1. 「打码」结论附一条接口原文，否则写「未验证」。
2. 打印值可疑时先 `hex()`，别先怀疑数据。
3. 参数扫描全程比对 body 指纹，不比对条数。
4. 展示位/榜单端点先读 `total`，别按每页条数下判断。

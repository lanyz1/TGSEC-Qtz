# Vite 后台 chunk 全量提取

适用：入口是 Vite 构建的 SPA（`<script type="module" src="/assets/index-<hash>.js">`，
head 里有 `modulepreload` 的 `<link>`）。常见于 Vue3 + Element-Plus / Pinia 的国产后台。

与 UmiJS 的区别：UmiJS 用 `m.u` 的数字 id → 名称/hash 两张表；**Vite 没有 id 表**，
入口 chunk 第一行就是完整的 `__vite__mapDeps` 文件名字面量，直接正则抽文件名即可。

## 1. 认出 Vite

```bash
curl -sk https://<admin_host>/ | grep -oE '<script[^>]*src="[^"]*"|<link[^>]*modulepreload[^>]*>'
```

判据：`/assets/index-<8位hash>.js` + `crossorigin` + `type="module"`。
`__vite__mapDeps`、`__vitePreload`、`assets/*.css` 也会出现。

## 2. 抽文件名清单

入口 chunk 顶部：

```js
const __vite__mapDeps=(i,m=__vite__mapDeps,d=(m.f||(m.f=["assets/LoginView-BftB40Gd.js",
"assets/element-plus-Bn5aSMcR.js","assets/DashboardView-BIUZWeiv.js", …])))=>i.map(i=>d[i]);
```

```python
import re
entry = open('admin.js', encoding='utf-8', errors='ignore').read()
names = sorted(set(re.findall(r'assets/[A-Za-z0-9_\-\.]+\.(?:js|css)', entry)))
print(len(names))
```

**这一步必须做全量正则，不能只匹配 `m.f=[...]` 那一段** —— vendor 与懒加载页面
会在后面附加若干条，只扒数组字面量会漏掉一半。

## 3. 全量下载

```python
import os, subprocess
BASE = 'https://<admin_host>/'
os.makedirs('assets', exist_ok=True)
for n in names:
    dst = os.path.join('assets', n.split('/')[-1])
    if os.path.exists(dst) and os.path.getsize(dst) > 0:
        continue
    subprocess.run(['curl', '-s', '-k', '--max-time', '30', '-o', dst, BASE + n])
```

150+ 个文件、总体积数 MB。其中 `element-plus-*.js` / `vue-vendor-*.js` 占绝大部分
体积但**没有业务代码**，扫的时候先跳过它们，只读业务 chunk。

## 4. 从 chunk 里抽端点

```python
import re, os, collections
EPS = collections.defaultdict(set)
CALL = re.compile(r'\.(get|post|put|patch|delete)\(\s*[`"\'](/[^`"\']{2,80})')
for fn in os.listdir('assets'):
    if not fn.endswith('.js'):
        continue
    s = open('assets/' + fn, encoding='utf-8', errors='ignore').read()
    for m in CALL.finditer(s):
        ep = m.group(2)
        if any(x in ep for x in ('/assets/', '.js', '.css')):
            continue
        EPS[m.group(1).upper() + ' ' + ep].add(fn)
for k in sorted(EPS):
    print(k, '<-', ','.join(sorted(EPS[k]))[:60])
```

输出就是「方法 + 路径 + 出处 chunk」三列，直接当扫描表用。

## 5. 文件名即业务地图（先按名字排优先级）

下载完先 `ls assets | grep -vE 'element-plus|vue-vendor|el-'`，剩下的名字直接指出
该先读哪个，不必逐文件读：

| 文件名模式 | 里面通常有什么 |
|---|---|
| `AdminList-*.js` | `GET/POST /admins`、`PUT/DELETE /admins/${id}`，以及**管理员对象字段**（`{name, username, password, role_id, is_active}`） |
| `LoginView-*.js` | 登录表单字段、是否两段式（`need_2fa` + `login_token`）、第二因数请求形状 |
| `role-*` / `Permission*` / `setting-*` | RBAC、全局配置读写 |
| `finance-*` / `*Order*` / `*Records*` | 充值/提现/订单面 |
| `blockchain-*` / `wallet*` | 热钱包、归集、**私钥导出** |
| `*Verify*` / `*Review*` | 审核队列（常带图片 URL 回显 → 存储型 XSS 面） |
| `*Fake*` / `luckyWheel-*` / `vote*` | 造假/控盘模块（「假中奖者生成」这类，是定性诈骗的直接证据） |

## 6. 判据：入口没有路由不等于没有 API

Vite 后台的入口 chunk 往往只有 30-80 KB 且**完全不含 `path:` 表** —— 路由、页面、
业务 API 全在异步 chunk 里。只 grep 入口会得出「这个 SPA 没有 API」的错误结论。
**看不到路由时先做 §2 的全量文件名提取，再下结论。**

## 7. 登录契约从 `LoginView` 直接读

```js
async function a(p){ const h = await Qr(p); return h.data?.need_2fa || i(h.data.token, h.data.admin), h }
async function f(p){ const h = await Zr(p); return i(h.data.token, h.data.admin), h }
// Qr = POST /auth/login        Zr = POST /auth/verify-2fa
```

读出来的三件事：

1. 是否两段式：`need_2fa: true` ⇒ 第一段只回 `login_token`，必须再打 `verify-2fa {"login_token","code"}`。
2. token 落在哪：`localStorage.setItem("admin_token", ...)` 或 cookie（Laravel Sanctum 走 `XSRF-TOKEN` + `X-XSRF-TOKEN`）。
3. 附带的管理员动作：同文件里往往还有 `/admins/{id}/2fa/disable` `/2fa/reset` `/kick` ——
   这些是拿到任一 admin 会话后**第一个要打**的端点（把别人的 2FA 关掉比自己绕过快）。

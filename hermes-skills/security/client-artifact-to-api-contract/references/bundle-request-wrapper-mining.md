# Bundle → 调用点全量抽取

## 1. 下载全部入口 chunk

```bash
curl -sS 'https://h5.target/' -o index.html
grep -oE '/assets/[A-Za-z0-9_.-]+\.js' index.html | sort -u
# 逐个下回来。runtime/vendor 里常有独立的环境注入
```

Vite 项目典型：`assets/index-<hash>.js`（主）+ `assets/<name>-runtime-<hash>.js`（环境/注册）。**两个都要看**，域名与 base 常藏在后者。

## 2. 抽调用点（核心）

先认封装。minify 后常见形态：

```js
ve("/me/team?level=".concat(J,"&page=").concat(H))
Ze.get("/v3/communities")
request({url:"/api/v1/login",method:"post"})
```

抽取（覆盖单/双引号/模板串，兼容 1–3 字符封装名）：

```python
import re
js = open(f, encoding='utf-8', errors='ignore').read()

# 静态字符串参数的调用
static = set(re.findall(r'\b[A-Za-z_$][\w$]{0,2}\(\s*["\'](/[^"\']{2,90})["\']', js))
# 模板串 / concat 拼接的调用（只取前缀）
tpl = set(re.findall(r'\b[A-Za-z_$][\w$]{0,2}\(\s*`(/[^`$]{2,90})', js))

paths = sorted(static | tpl)
print(len(paths))
```

**抽完之后必须去噪**：`//cdn...` 外链、`/assets/x.js` 静态资源、来源 `import("/assets/...")`、`/favicon.ico`。

## 3. 重建 base

```python
for m in re.finditer(r'["\'](/api/v?\d*(?:/[\w-]+)*)["\']', js):
    print(m.group(1))
for m in re.finditer(r'(baseURL|VITE_[A-Z_]+)\s*[:=]\s*["\']([^"\']+)', js):
    print(m.group(1), m.group(2))
```

真地址 = `base + path`。**典型错判**：直接拿抽出的 `/team` 去打，全 404，而真路径是 `/api/v1/me/team`。base 是 `/api/v1` + path 是 `/me/team`。

## 4. 附带高价值残留

| 目标 | 正则 |
|---|---|
| 前端路由 | `path\s*:\s*["\'](/[\w\-/:]+)` |
| i18n key（字段语义） | `["\']([a-z][a-z0-9_]{2,30}\.[a-z0-9_.]{2,40})["\']\s*:` |
| 备用/防封域名 | `[a-z0-9-]+\.(net|cc|xyz|vip|top)` |
| sourcemap | `sourceMappingURL` |

`sourceMappingURL: []` 或空值 = 已剥离，不必再找 `.js.map`。

## 5. 验证顺序

对每个候选：带着**真实会话 cookie + 正确 Referer + 移动端 UA** 打 GET，只记录 `status` 与 `bytes`。

- 200 + JSON → 活接口，马上看字段
- 404 → 要么路径错，要么关系闸；用已知合法对象做阳性对照
- 405 / HTML → 是 SPA fallback，不是接口（看 `content-type`）
- 401 → 活接口但需登录

一次把结果写成 `{path: [status, size, ctype]}` 落盘，后续所有判断都基于这份表，不靠记忆。

## 6. 踩过的坑

- 只 grep 路径字符串 → 抽出一堆无关的静态资源，真调用淹没在噪声里。按封装名抽。
- 以为「登录态下全 404」= 没接口 → 实际是 base 拼错（`/api/v1` vs 无前缀）。
- 忽略 runtime chunk → 漏掉内联的备用域名与注册签名逻辑。
- 直接枚举 `browse` 之外的变体 → 先测 `browse`，很多系统只有一个资源有 browse。

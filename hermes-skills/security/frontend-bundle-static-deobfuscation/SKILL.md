---
name: frontend-bundle-static-deobfuscation
aliases: ["JS打包字符串全混淆了", "那堆数组里的字符串", "webpack混淆怎么还原", "前端代码看不懂求还原"]
description: Use when a JS bundle hides strings in an obfuscated array.
tags: [js混淆, 字符串数组, obfuscator.io, 静态解码, bundle逆向, 隐藏接口]
version: 1.0.0
license: MIT
platforms: [linux, macos, windows]
---

# 混淆字符串数组静态解码（obfuscator.io 家族）

用途：不执行 bundle，纯静态把 `a9_0x45f2b7(0x1145)` 这种被加密的字符串全部解回明文，
拿到隐藏接口、上传字段名、硬编码密钥、明文接口白名单。

## 触发

- bundle 里接口路径全是 `a9_0x45f2b7(0x1145)` 形态，直接 grep `front-api` / `admin` 零命中
- 断点 / `console.log` 解不干净，或者页面根本跑不起来（地区锁、反调试、白屏）
- 需要知道"这个前端到底调了哪些接口、字段名叫什么、哪些端点走明文"

与 `js-reverse`（签名链路 / SourceMap / webpack 模块 / JSVMP）互补：
本卡只管**字符串层加密**这一类，不碰签名算法。

## 指纹：一份文件全套

```js
const a9_0x45f2b7 = a9_0x32a9;                                          // 访问器别名
function a9_0x49d0(){ const _0x4c16dd = [ '...', '...' ]; return _0x4c16dd; }  // 巨型字面量数组
(function(_a,_b){ const s=_a(); while(!![]){ const x = -parseInt(s(0x21c))/1 + ...;
  if(x===0x2efec) break; else s.push(s.shift()); } }(a9_0x49d0, 0x2efec));  // rotate 校验门
function a9_0x32a9(i){ return a9_0x49d0()[i - 0xaf]; }                  // 偏移 0xaf，各文件不同
```

识别要点：一个返回纯字符串数组的无参函数 + 一个自执行 rotate 块 + 一个减固定偏移的访问器。
三者缺一不可；只看到数组没看到 rotate，说明还没找到校验块（通常在文件头部）。

## 三个必须先踩过的坑

1. **不要靠数花括号截取函数体。** 数组元素里有 `'{'` / `'}'` 这类字符串，
   `depth++/--` 会在字符串内部提前归零，截出来的是半截代码，喂给 `node` 直接语法错误。
   必须**字符串感知扫描**：逐字符走，维护 `in_string` 状态，处理 `\xNN` / `\uNNNN` / `\\` / `\'`。

2. **不要把整包丢给 `node` / `vm` 去跑。** 这类 bundle 的异常信息会把整段源码回显，
   一个 `Invalid or unexpected token` 就能刷出 60KB 日志把真正的错误埋掉；
   而且 ESM + 浏览器 API 也跑不起来。纯 Python 静态解，零执行。

3. **rotate 校验式里的 `parseInt` 必须模拟 NaN。** JS 里 `parseInt('24855897')` 正常，
   但数组里混着 `'touchcancel'` 这种非数字串 → `NaN` → 比较恒不等 → 继续转。
   Python 里如果让 `int()` 抛异常或返回 0，会在第一个非数字元素处就出错 / 误判命中。
   正确做法：返回 `float('nan')`，让算术自然传播。

## 三步走

1. **提数组** —— 定位 `function <name>(){const _x=[`，从 `[` 之后做字符串感知扫描到配对 `]`。
2. **复现 rotate** —— 从 `while(!![])` 后面抓校验表达式，把 `parseInt` 换成自己的 `_pi`、
   把 `<任意名>(0x..)` 换成 `_get(0x..)`，`eval` 求值；不匹配就 `arr.push(arr.shift())`。
   目标值就是自执行块第二个参数（本例 `0x2efec`）。
3. **全量解引用** —— 正则收全文件 `\w+\(0x[0-9a-f]+\)` 的所有索引，一次性解出。
   **不要只解一两个**：隐藏接口和字段名往往集中在你没想到的那几个下标上。

脚本：`scripts/js_string_array_decode.py <bundle.js> [--grep front-api] [--dump out.json]`
（自动识别数组函数名 / 偏移 / 校验目标；输出自动截断超长 base64，不会刷屏）。

## 解出来之后先看什么

按顺序 grep，命中即停：

1. `front-api|/api/|/admin` —— 隐藏接口、路径变量（如 `/memberbankcard/` 后直接拼 id = IDOR 面）
2. `upload|avatar|file` —— 上传字段名（本例解出 `avatarfile`，配合后缀白名单判断能否 getshell）
3. `token|key|secret|privateKey|MIIC` —— 硬编码私钥 / 明文接口白名单
4. 中文后端文案 —— `xxx不能为空` 这类校验提示有时就躺在数组里，等于免费拿到字段清单

**明文接口白名单是常被忽略的宝贝**：数组里会有一份"哪些端点不加密"的名单
（本例含 `login/register`、`editMemberInfo`、`updatePayPassword`、`xyquserrecord/qbaxtch`）。
名单内 = 直接收发 JSON，名单外 = RSA+AES 加密体 —— 少走一大截弯路。

**全解完再判断有没有管理面**：如果整套 SDK 解完仍无 `admin` 路由，不要继续在该包里翻，
管理端是独立应用（另一个 bundle / 另一个子域），换目标而不是换正则。

## 取包注意

地区锁 / CDN 掐 JS 时，静态资源也要用同一出口连续取：
`GET Range: bytes=0-N` 分块、每块换 IP，`Content-Range` 里拿总长度；
`HEAD` 常被中间层拦成 414，用 `GET` + `Range: bytes=0-0` 代替。

## 交接

| 解出来的东西 | 去哪 |
|---|---|
| 签名 / 加密算法、私钥 | `js-reverse` / `webapp-api-crypto-reverse` |
| 隐藏接口清单 | `spa-js-api-mapping` / `api-param-name-discovery` |
| 上传字段 | `upload-to-execution-lastmile` |
| 路径变量型接口 | `api-authz-idor-testing` |

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `js_string_array_decode.py` | Static decoder for obfuscator.io / javascript-obfuscator string-array obfuscation. |

```bash
cd /root/.hermes/skills/security/frontend-bundle-static-deobfuscation/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

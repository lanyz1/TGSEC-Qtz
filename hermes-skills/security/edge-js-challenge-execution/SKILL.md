---
name: edge-js-challenge-execution
aliases: ["WAF弹JS挑战页怎么过", "跑它那段JS拿cookie", "边缘WAF五秒盾卡住", "挑战页的cookie怎么算"]
description: "Use when 边缘 WAF 下发 JS 挑战页：跑它的 JS 拿 cookie。"
---

# 边缘 WAF 的 JS 挑战：执行它，不要逆向它

## 何时用

目标返回的是 **JS 挑战页**而不是 403/验证码页：body 里是一段自包含的 JS，跑完才给放行 cookie。典型：阿里云 ACW（`acw_tc` / `acw_sc__v2`）、阿里云 ESA、腾讯云 WAF、瑞数类。

**第一条原则：挑战脚本如果能自包含执行，就别逆向它的混淆。** 逆向是按天算的工作量；执行是几分钟。判据——脚本里没有 `document.currentScript` 反调试、没有 `Function.prototype.toString` 长度校验、没有 `debugger` 循环 ⇒ 直接丢沙箱跑。

## 变体 A：轻量变体 `var arg1='<40位hex>'` / `acw_sc__v2`（2026-11-12 实测跑通）

### 指纹
- body **只有 2.6–4.3 KB**，开头 `<html><script>var arg1='<40位hex>';`
- 无 `renderData`、无几十 K 的混淆主脚本、**无反 vm 检测**
- **必须 `curl --compressed`**：默认 body 是 gzip（`\x1f\x8b` 开头），不压缩看到的是二进制垃圾，会误判成「不是挑战」
- 未解时已下发 `acw_tc` / `cdn_sec_tc`，但**没有 `acw_sc__v2`** ⇒ 判成功只看 `acw_sc__v2` 出没出
- 常见于 OSS 自定义域名 / ESA 前置

### 做法
脚本末尾会 `document.cookie = "acw_sc__v2=<hex>;expires=…;max-age=3600;path=/"`。用带 setter 的 `document` 桩截下来：

1. GET 目标 → 如果是挑战页，取 `<script>` … `</script>` 之间的**整段**（**必须含本次的 `arg1`**，不要复用上一页的）
2. 存临时 `.js`，用 node 的 `vm` 跑，sandbox 里 `document.cookie` 的 setter 收集值
3. 从收集到的字符串里正则 `acw_sc__v2=([0-9a-f]+)`
4. `session.cookies.set('acw_sc__v2', val, domain=host)` 后重放同一 URL ⇒ 200

现成可跑脚本：`scripts/acw_sc_v2_solver.py`（`python3 acw_sc_v2_solver.py <url> [Host头]`，或 `from acw_sc_v2_solver import get`）。

### ★ 最贵的坑：`node -e` 的 argv 偏移

`node -e "<code>" A B` 里 `process.argv = [execPath, A, B]` —— **`argv[1]` 才是 A**。

把脚本路径读成 `argv[2]` ⇒ `fs.readFileSync(B)` 炸 ⇒ **静默不出 cookie** ⇒ 会误判成「算法变了 / 有反 vm」白白重写一遍。判据：一条 `COOKIE_SET:` 都不打出来就是传参错位，不是对抗失败。

### stub 清单（只用这些就够）

`document`（cookie getter/setter）、`location`（href/protocol/host/hostname/pathname + reload/replace/assign 空实现）、`navigator`（userAgent/platform/language/webdriver）、`screen`、`setTimeout`（立即执行 fn）、`setInterval`（空）、真实的 `Date/Math/parseInt/parseFloat/isNaN/RegExp/String/Array/Object/Function/Error/encodeURIComponent/decodeURIComponent/escape/unescape`；`window=self=globalThis=top=parent=sandbox`。

> 重型变体（100KB+、`<textarea id="renderData">`、反 vm）不在本卡范围：本库已有 `acw-js-challenge-waf-bypass` 与 `waf-js-challenge-bypass` 两张卡写那个，别把轻量变体按那套硬啃。

## 变体 B：PoW / hashcash（页面里只有 issue/verify URL）

不是混淆页，直接照抄协议：`GET …/challenge/pow/issue → {token, difficulty}`，`sha256(tid + ":" + nonce)` 前 difficulty bit 为 0，`POST …/verify` 换 cookie。16 bit ≈ 1.2 万次，纯 Python 秒级。重复挑战会升难度 ⇒ 拿到 cookie 后把目标请求一次打完。

## 过 WAF 之后的侦察收益（别只停在「能访问了」）

1. **原始错误信息会回来**。目标是 OSS/S3 自定义域名时，过 ACW 后 403 XML 直接泄露真身：`<HostId><bucket>.oss-cn-<region>.aliyuncs.com</HostId>`。挡着的时候连 bucket 名都看不到。
2. **对象名探测三态**（走自定义域名）：`200` = 对象存在；`404` + `<Error>` XML = 不存在；**`307` 且 `location` 等于同一路径 = WAF 防枚举的假重定向**，不是文件。
3. **私有 bucket 的两种 403**：`AccessDenied: The bucket you access does not belong to you`（桶在、无权限）vs `NoSuchBucket`（桶不在）—— 可做桶名存在性神谕。列桶（`?list-type=2` / `?prefix=`）被封时只能猜对象名。

## C 段 / 资产群批扫判据

整段（实测 566 个 IP）全返回**同一份挑战页、同一长度** ⇒ 那些是**高防清洗节点**，不是源站。别把「全段都有响应」当发现，更别在上面继续 host-fuzz；回到 cert/DNS/被动 DNS 找真源站。

## 验证清单

- [ ] 确认是挑战页而不是真 403（看 body 特征，不看状态码；挑战页常年 200）
- [ ] 每次挑战都用**本页自己的** arg1，不复用
- [ ] 拿到 cookie 后打印一次 `COOKIE_SET` 自证，排除 argv 错位
- [ ] 带 cookie 重放同一 URL 拿到 200 且 body 不含挑战特征
- [ ] cookie 有 max-age（常见 3600s）⇒ 拿到就把该 host 的请求批处理打完

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `acw_sc_v2_solver.py` | 边缘 WAF JS 挑战求解器 —— 轻量变体 (var arg1 / acw_sc__v2)，2026-11-12 实测跑通。 |

```bash
cd /root/.hermes/skills/security/edge-js-challenge-execution/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

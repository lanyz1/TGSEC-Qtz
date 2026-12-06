---
name: mobile-apk-contract
aliases: ["手上只有APK怎么找后端", "小程序包怎么反编译找接口", "加固脱壳后怎么找接口", "sign怎么算出来的", "H5套壳的后端在哪"]
description: >-
  手上只有 APK / IPA / 小程序包时加载：取后端地址、固定请求头、端点全集与签名算法，复现到「服务端接受」为止。触发语：「有 APK」「iOS 包」「小程序 wxapkg」「客户端里有没有后端」「加固脱壳」「sign 怎么算」「H5 套壳」。
  产出：契约表（环境 | baseURL | 鉴权头 | 端点 | 参数名 | 签名算法 | 复现证据）。
  补充触发词：小程序、wxapkg、反编译、找接口、unveilr、wxappUnpacker。
tags: [mobile-apk-contract, 小程序, 反编译, wxapkg]
group: recon
chain_stage: ① 资产与接口测绘·移动端契约
absorbed:
  - apk-recon
  - armored-apk-api-contract-extraction（armored-apk-api-contract-recovery）
  - apk-backend-pentest
version: 1.0.0
---

# 移动端包 → 后端契约

## 一、触发信号

- 目标有 Android/iOS 客户端，官网/落地页/uploads 目录能下到 `*.apk`、`*.ipa`、`*.wxapkg`；或主站加固拿不到东西而客户端必须直连后端（客户端里的地址常是「没有 WAF 的那台」）。
- 用户提到：APK 逆向、uni-app、DCloud、H5 套壳、加固、脱壳、sign、固定头、UserSig。
- 后端接口要签名才能调，前端 JS 被混淆或加密。

现场侧：

| 观测 | 取值 | 指向 |
|---|---|---|
| `unzip -l` 条目数 + `classes*.dex.*` 数量 | 上万条目 + 上千诱饵 | dex 伪装壳（静态扫描按后缀全踩空） |
| `assets/apps/__UNI__*/www/app-service.js` | 存在且几十 KB~几 MB | uni-app，业务全在 JS，不必 jadx |
| `assets/index.android.bundle` | 存在 | React Native（Hermes 字节码，dex strings 无效） |
| `lib/arm64-v8a/libapp.so` | 存在 | Flutter（后端地址在 so 里）；同时出现 `libjiagu`/`libshell`/`libDexHelper` 则是商业加固，要脱壳 |

## 二、判据

| 档 | 门槛 |
|---|---|
| `app-contract-confirmed` | 同时拿到：① 至少一个 `baseURL`（或环境域名表）② 鉴权头/固定头字段名 ③ 一批端点，且 ④ baseURL 在真网有响应（`curl` 非 DNS 失败），签名算法已本地复现被服务端接受 |
| `app-contract-unverified` | 拿到 baseURL 与端点，但鉴权头未定位，或签名未复现 |
| `app-contract-hint` | 只有包名/版本，只有第三方 SDK 默认域，只有混淆后不可读的字符串表 |
| `false-positive` | 第三方 SDK 默认域（`api.bspapp.com`、`schemas.android.com`、统计/CDN 域）、注释掉的测试地址、`localhost`、示例代码里的 `example.com` |

硬门槛：**签名复现的唯一验收标准是「真请求被服务端接受」**，并用一把错误签名做阴性对照（服务端必须拒绝）。只把算法抄出来跑通本地不算复现。

## 三、命令

```bash
U="https://<TARGET>"; OUT="$HOME/eng/$(date -u +%Y%m%d)/app"; mkdir -p "$OUT"; cd "$OUT"
```

### 3.1 取包与形态分诊

```bash
curl -sL "$U/<PATH>/app.apk" -o app.apk; ls -l app.apk; sha256sum app.apk | tee apk.sha256
unzip -l app.apk | tail -1
unzip -l app.apk | grep -cE '\.dex$'                                   # 真 dex 数
unzip -l app.apk | grep -cE '\.dex\.(png|xml|wav|json|webp|mp4)$'      # 诱饵数，>100 判伪装壳
unzip -l app.apk | grep -E 'assets/apps/__UNI__|index.android.bundle|libapp\.so|libflutter\.so'
aapt dump badging app.apk 2>/dev/null | grep -E "^package|launchable-activity"   # 包名与入口
```

### 3.2 uni-app / H5 套壳（业务全在 JS，最快出结果）

```bash
apktool d -f -o src app.apk >/dev/null 2>&1
JS=$(ls src/assets/apps/__UNI__*/www/app-service.js 2>/dev/null | head -1); echo "$JS"
grep -aoE 'https?://[A-Za-z0-9._:-]+' "$JS" | sort -u | tee hosts.txt
grep -aoE '"/(api|app|v[0-9])/[A-Za-z0-9_/-]{3,}"' "$JS" | tr -d '"' | sort -u > paths.txt
grep -aoE '(Authorization|Bearer|x-[a-z-]*token|sign|timestamp|nonce)[^,;]{0,90}' "$JS" | sort -u | head -30
# 抓包口径直接抄下来：前端统一 setHeader / header 常量
grep -aoE '(header|headers)\s*:\s*\{[^}]{0,200}' "$JS" | head -10
```

### 3.3 原生 dex（按精确名解，避开诱饵）

```bash
python3 - <<'PY'
import zipfile
z = zipfile.ZipFile('app.apk')
for i in z.infolist():
    if i.filename.endswith('.dex') and '/' not in i.filename:   # 精确后缀，诱饵不命中
        open(i.filename, 'wb').write(z.read(i)); print(i.filename, i.file_size)
PY
find . -maxdepth 1 -name '*.dex' -size -100k      # 有输出 = 还是踩了坑，换干净目录重来
for f in classes*.dex; do echo "$f $(strings -n 6 "$f" | grep -cE '^(sys|im|api|app|user)/[a-z]')"; done | sort -k2 -rn
jadx -d out --no-res "$(for f in classes*.dex; do echo "$f $(strings -n 6 "$f" | grep -cE '^(sys|im|api|app|user)/[a-z]')"; done | sort -k2 -rn | head -1 | cut -d' ' -f1)"
# 四文件法：按序读，别猜路径
grep -rhE '(BASE_URL|API_HOST|API_HOST_NEW|APPLICATION_ID|SDKAPPID)\s*=' out --include=BuildConfig.java --include=*.java | sort -u
grep -rhE 'public static final String [A-Z_]+' out --include=ApiConstant.java | head -60
grep -rhE '@(GET|POST|PUT|DELETE|Query|QueryMap|Body|Header)' out --include=HttpService.java | head -60
```

### 3.4 加固脱壳

```bash
# 先认壳：so 里带这些名字就是 360/腾讯/梆梆/网御；脱壳需 root 或可调试设备 + frida-server
unzip -l app.apk | grep -iE 'libjiagu|libshell|libDexHelper|libnesec|libexec\.so|libmobisec'
adb devices; adb shell getprop ro.build.version.release; pip install frida-dexdump
frida-dexdump -U -f <PACKAGE> -o dump/            # 前台拉起并自动 dump
for d in dump/*.dex; do jadx -d "out/$(basename "$d" .dex)" --no-res "$d" >/dev/null 2>&1; done
grep -rhoE 'https?://[A-Za-z0-9._:-]+' out | sort -u | tee hosts_shelled.txt
```

### 3.5 React Native / Flutter / iOS / 小程序

```bash
# RN：先解 Hermes 字节码，再扫字符串表（dex strings 得不到后端地址）
pip install hermes-dec
hbc-disassembler src/assets/index.android.bundle out.hasm
rg -oN -e 'https?://[A-Za-z0-9._:-]+' -e '"/[a-z0-9_]+/[a-z0-9_]+"' out.hasm | sort -u | head -40
# Flutter
unzip -o app.apk 'lib/*/libapp.so' -d . ; strings -n 6 lib/arm64-v8a/libapp.so | grep -E '^https?://' | sort -u
# iOS
unzip -o app.ipa -d ipa; plutil -p ipa/Payload/*.app/Info.plist | grep -iE 'URLScheme|ExceptionDomains'
strings -n 6 ipa/Payload/*.app/*.app 2>/dev/null | grep -E '^https?://' | sort -u
# 小程序（wxapkg）
node wuWxapkg.js app.wxapkg 2>/dev/null || npx --yes unveilr app.wxapkg
grep -rhoE 'https?://[A-Za-z0-9._:-]+' dist | sort -u
```

### 3.6 签名算法定位与复现

```bash
grep -rnE '(HmacSHA256|HmacSHA1|HmacMD5|MD5|SHA-1|SHA-256|AES/|RSA/)' out --include=*.java | head -30
grep -rnE '(sign|getSign|createSign|encrypt|salt)' out --include=*.java | head -40
grep -rhoE '(put|add|header)\(\s*"[A-Za-z-]+"\s*,\s*[^)]{0,80}' out | sort -u | head -20   # 固定头
```

```python
# 复现骨架：拼接顺序与盐从上面两跳的邻域里抄，别猜
import hmac, hashlib, time
def sign(params, secret):
    q = "&".join(f"{k}={params[k]}" for k in sorted(params))
    return hmac.new(secret.encode(), q.encode(), hashlib.sha256).hexdigest()
p = {"uid": "<UID>", "ts": str(int(time.time()))}
print("X-Sign:", sign(p, "<SECRET>"), "X-Ts:", p["ts"])
```

### 3.7 baseURL 探活与多环境对比

```bash
while read -r h; do printf '%-45s %s\n' "$h" "$(curl -sk -o /dev/null -w '%{http_code}' --max-time 6 "$h")"; done < hosts.txt
curl -sL "$U/<PATH>/app.apk" -o app_new.apk; unzip -o app_new.apk 'classes*.dex' -d new/ >/dev/null 2>&1
diff <(sort hosts.txt) <(strings -n 6 new/*.dex | grep -oE 'https?://[A-Za-z0-9._:-]+' | sort -u) | grep '^>'   # 新版出现新域名 = 新资产
```

## 四、升级路径

| 拿到什么 | 下一步 | 交给谁 |
|---|---|---|
| 全新 baseURL / 测试环境域名 | 现网测绘 | `asset-family-expansion` |
| 端点全集 + 鉴权头 | 接口面 | `js-spa-api-contract`（同源服务端）或直接 `auth-oracle-enum` |
| 签名算法 + 盐复现成功 | 任意请求可伪造 | `payment-integrity` / `session-token-lifecycle` |
| Swagger/`openapi.json` 泄露 | 契约全集 | `api-docs-delta` |
| 硬编码 AK/SK、Cognito PoolId | 云面 | `cloud-iam-privesc` / `object-storage-unauth` |
| 后台路径（`/operator/`、`/admin/`） | 登录闸 | `admin-panel-gate` |
| 内网地址、DB 连接串 | 隧道与内网 | `tunnel-c2` → `internal-pivot-scan` |
| UserSig / IM SDKAppID 不配套 | 先对部署端 | `auth-oracle-enum`（别当成鉴权失败） |

## 五、常见假阴性

1. **RN 包用 `strings classes.dex` 找 URL**：得到空就判「App 没有后端地址」是错的——地址在 `assets/index.android.bundle` 的 Hermes 字节码里，要 `hbc-disassembler` 后再扫。
2. **加固包直接 jadx**：解出来只有壳的 `StubApplication` 与壳逻辑，看起来「代码里什么都没有」。必须先脱壳（`frida-dexdump` 或真机 + BlackDex）。
3. **诱饵 dex 导致解出 0 字节**：`unzip -o "classes*.dex"` 在伪装壳上会先建同名目录，真 dex 写成 0 字节。改用 `zipfile.infolist()` 精确后缀过滤，并检查文件大小。
4. **只信 `BASE_URL`**：`ApiConstant` / `BuildConfig` 里常并存第二后端（`API_HOST_NEW`）与测试内网地址，只探一个会漏掉松的那台。
5. **白标多开时把客户端常量当现网**：`SDKAPPID` / `appId` / 包名是构建期快照，服务端另配一套是常态；用登录返回的 UserSig 打一次只读云 API，`70003 UserSig illegal` 说明两边不配套，不是过期。
6. **把框架默认域当资产/漏云开发**：`api.bspapp.com`、`api.next.bspapp.com`（DCloud uniCloud）、`schemas.android.com` 是框架/系统域不是目标资产；反之小程序走云开发时**没有域名**，任何域名扫描都空手，要改成打云开发环境 ID 与数据库规则。

## 六、清理与留痕

- 包本身留 `sha256` + 包名 + 版本 + 下载 URL；每份契约落 `环境 | baseURL | 鉴权头 | 端点 | 参数名 | 签名算法` 六列，`hosts.txt` 与 `paths.txt` 是它的原始素材。
- 签名复现留三段：原始 Java/JS 片段、Python 复现脚本、一次成功请求与一次错误签名的阴性对照输出。
- 硬编码 key 原文只进本机凭据库，报告里打码后 4 位；`BuildConfig` 抓图保留但裁掉无关字段。
- 脱壳 dump 目录用完即删（体积大且含个人数据）；只留还原后的契约文件。

## 七、与相邻卡的分工

- `asset-family-expansion`：本卡从包里挖出新域名后交给它扩面。
- `js-spa-api-contract`：同一个后端的前端包归它；两边契约冲突时以服务端实测为准。
- `content-discovery`：本卡找后端地址，目录与备份归它。
- `admin-panel-gate`：本卡给后台路径，登录闸与账号面归它。
- 客户端运行时面（组件导出、WebView、Deeplink、证书固定、root 检测）不在本卡，属客户端渗透清单。

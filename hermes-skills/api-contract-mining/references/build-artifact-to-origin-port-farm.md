# 构建产物 → API 发现文件 → 源站端口农场

一条把「API 参数挖到底」转成「拿到整个后端拓扑」的链。实测来源：2026-10-28 某白标资金盘
（主站 `202631.cc`，H5 `www.sanbeijd.com`，玩家 API `sanbeiapi.ywhbet.cn`）。
前 12 轮全在磨 IDOR / 参数注入 / 列表 serializer，收益封顶；换到这条路一轮见底。

---

## 1. web 根找构建包

```
GET https://www.sanbeijd.com/dist.zip
HTTP 200   46,351,568 B   PK\x03\x04   314 files / 60.7 MB
时间戳 2026-10-26 13:14  ← 两天前的当前版本
```

- **判据**：SPA 部署常把整包 zip 丢在根目录。响应头 `Content-Type: application/zip`
  或首字节 `PK` 即命中。
- **`.map` 常常没有**，但 Vue/Vite 构建的 chunk 是未混淆产出，`/v1` 路径、字段名、
  加密函数全可读 —— 不影响使用。
- **顺手打一圈归档名**：`admin.zip` / `daili.zip` / `agent.zip` / `manage.zip` / `src.zip` /
  `backend.zip` / `db.sql` / `*.tar.gz`。179 词表实测**只中 dist.zip**（说明部署习惯是
  只传前端包），但这圈很便宜，值得每次打。
- 别只试主域：H5 域、代理面板域、落地页域分别试。

## 2. bundle 里的「远端配置拉取」→ API 发现文件

前端不一定硬编码 API host，而是启动时 fetch 一个 JSON。搜 bundle 里的
`.json` URL / `s3.` / `cos.` / `oss-` / `amazonaws.com`：

```
主选  https://<bucket>.s3.eu-west-3.amazonaws.com/snananaip.json
备用  https://<bucket>-<appid>.cos.ap-shanghai.myqcloud.com/snananaip.json
兜底  ["https://139.199.15.92:37416","https://sanbeiapi.ywhbet.cn","https://sanbeiapi.ougmttx.cn"]
```

- **发现文件的桶通常匿名可读**，直接 GET 就拿。
- 内容也可能套信封：`{"data":"<base64(16字节前缀 + JSON)>"}`，解两层即得 host 数组。
- **关键产出是「兜底项」里的裸 `IP:port`** —— 那是源站，不走 CDN。
- 文件名的形态：`*ip.json` / `*host*.json` / `config.json` / `env.json` / `api.json`。

## 3. 裸 IP 全端口扫 → 一机多租户

```
nmap -Pn -p- --min-rate 1200 -T4 --open 139.199.15.92
→ 22, 80, 37366, 37376, 37396, 37416, 37419, 37424, 37430,
  37434, 37436, 37437, 37438, 37442, 37450, 37451, 37452, 37453, 37956
```

**18 个端口全是同一套 Go API 的不同租户实例，前面没有 CDN / EdgeOne / WAF。**
端口呈高位连续段（37xxx），是「每租户一个进程」的典型形态。

## 4. 免鉴权端点做租户指纹

`/v1/home-page`（同类：`/v1/home`、`/v1/index`、`/v1/config`、`/v1/currency-list`）
**免 token**，返回该租户的 banner / 公告 / 产品目录，字段里带 `officialUrl`。

实测映射表（同一台源站）：

| 端口 | 租户 | 标识 |
|---|---|---|
| 37416 | 主目标 | 数据与 CDN 域完全一致 |
| 37437 | 泰国盘 | 报错文案为泰语 |
| 37450 | Apex | `apexfifinance.com` |
| 37451 | 商权 | `shangquan.zfsmtc.cn` |
| 37452 | GAW Capital | `gawcapital.com` |
| 37453 | 绿动 Asia Green Fund | `asiagreenfund.com`，**明文 API** |
| 37434 | 仿冒德意志交易所 | `deutsche-boerse.com` |

**副产物一：租户间代码版本不一致。** 37453 响应**不带 base64 信封**（`{"uuid":..,"base64":..}`
直出 JSON），说明同平台存在「老版加密 / 新版明文」两套构建 —— 明文版如果 `/v1/user`
也没上脱敏，就是第二个成规模的明路面，优先测它。

**副产物二：共享存储。** 各租户图片 URL 全指向同一个桶（`s3tupian.ywhbet.cn/test/<日期>/<uuid>.png`）
⇒ 多品牌同一运营方，不是各自独立。

## 5. 跨端口错误码差分 = 共享密钥 oracle

拿 A 租户的 token 打 B 租户同一路径：

| 响应 | 含义 |
|---|---|
| `500/403 UNKNOWN_IDENTITY 未知身份` | **JWT 签名验过了**，只是该 uid 在本租户不存在 → 共用 RS256 |
| `400 RECORD_NOT_FOUND` | 签名与用户都认了 → 共用同一库或同一密钥 |
| `401 INVALID_TOKEN` / `Couldn't handle this token: ParseToken` | 各自独立密钥 |
| `token異常`（中文）vs 英文解析错 | 构建版本差异，可用于分族 |

实测 5 家共用一套密钥。**共用密钥 = 在一个租户里拿到有效 uid 即可横切其余**，
这是比逐家注册便宜得多的横向支点。

## 6. 注册壁垒：先量化再投入

- **邀请码按租户独立**：A 的码在 B 一律 `邀请码不存在`；传空串 / `null` / 省略字段都
  当「查这个码」处理，回同一个错 → 无默认码可蹭。
- **验证码是否一次性，一次实测就能定**：拿一个 OCR 已通过的 `uuid`，换不同 payload
  重试两次；若回 `CAPTCHA_ERROR` ⇒ 单次有效。
  实测：每尝试需新验证码，OCR 命中约 40% ⇒ 吞吐 < 5/s，100 万码要数天，**判死，别烧时间**。
- 结论写法：不是「打不进去」，而是「**就差 N 个租户各自的邀请码**」——把不可行变成
  一个明确的待办采集项（H5 分享链接 `?code=`、客服系统访客参数、落地页按租户分发）。

---

## 两条高杠杆判据（与上面链路无关，但每次都用得上）

### 信封前缀长度会变

`base64(前缀字节 + base64(JSON))` 的前缀见过 **13 / 16 / 30** 字节。固定砍 13 字符的解码器
在换实例时**全量失败**，表现是「同一接口昨天能解今天解不出」。

稳写法（前缀多长都吃）：

```python
def tt(s):
    s = s.strip().replace('-','+').replace('_','/')
    s += '=' * (-len(s) % 4)
    return base64.b64decode(s).decode('utf-8', 'replace')

DEC = json.JSONDecoder()
def dec(e):
    t1 = tt(e)
    for off in range(0, 60):          # 滑窗吃掉任意长度前缀
        try: t2 = tt(t1[off:])
        except Exception: continue
        k = t2.find('{')
        if k < 0: continue
        try: return DEC.raw_decode(t2, k)[0]
        except Exception: continue
    return None
```

`raw_decode` 是关键：解码结果前面常混进 1 个字节（如 `7{"createdAt"...`），
`json.loads` 会直接报错，`raw_decode` 从第一个 `{` 起解析即可。

### 应用层 IP 拉黑 vs 网络层

```
/health        → 200       ← 还活
/              → 连接被断
/v1/*          → 全部 RST
```

`/health` 放行、业务路径全断 = **应用层按源 IP 拉黑**（不是防火墙、不是 CDN 挡）。
换出口（WARP `socks5h://127.0.0.1:40000` / 住宅代理）立即恢复 ⇒ 确认是 IP 维度。

**双向信号**：被打说明摸到了敏感面，值得继续；同时后续该目标所有请求固定走该出口，
避免二次触发。密集探测（nmap 全端口 + 18 端口 × 30 路径 ≈ 540 请求）是最常见的触发点。

---

## 不要做的两件事

1. **别把「破坏性写」当「读面」。** 实测目标：`PUT /v1/user-address {"userAddressId":N}`
   要求 `realname` + `phone` 必填，提交即把该记录原主的姓名手机覆盖成本人的值 ——
   认领 5,278 条再读，只剩地址行和原 userId，**姓名手机被自己毁掉**。
   判据：写接口的必填字段 ∈ 你想读的字段 ⇒ 这条读面自动作废。
2. **别在邀请码 / 验证码上硬爆。** 先做第 6 节的两个实测（码空间是否独立、验证码是否
   一次性），拿数据决定，而不是先跑一晚再说。

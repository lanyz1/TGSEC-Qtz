---
name: apple-config-profile-intel
aliases: ["苹果描述文件能读出啥", "抓到个mobileconfig", "描述文件里有没有内网地址", "这站发苹果配置文件"]
description: "Use when a target serves an Apple .mobileconfig profile."
version: 1.0.0
tags: [mobileconfig, pkcs7, plist, doh, origin-discovery, apple, infrastructure]
---

# Apple 配置描述文件情报分析

移动端黑产常把一个 Apple 配置描述文件当「防闪退插件 / 网络优化 / 加速器」发给用户装。它里面是明文 plist，不需要验签、不需要密钥，能直接读出运营商自己的 DoH 解析器、VPN 网关、根证书（= MITM 能力）。DoH 端点还能用来枚举 CDN 后面的真实 origin。

## Triggers

- 目标域下出现 `/api/public/*.mobileconfig`、`*.mobileprovision`、`/dconfig`
- APP 或落地页的「防闪退」「网络优化」「一键修复」按钮触发下载
- 响应 `Content-Type: application/octet-stream`，body 开头是 `0x30 0x82`（DER / PKCS#7）
- 本地 DNS 查到的 IP 全是 CDN，但 APP 却能稳定连上（说明它有另一个解析通道）

## 1. 下载与解包

```bash
curl -sk -o mc.mobileconfig 'https://<host>/api/public/dconfig.mobileconfig'
file mc.mobileconfig          # DER Encoded PKCS#7 Signed Data
```

```python
# PKCS#7 里包的是明文 XML，直接字节搜起止标签
d = open('mc.mobileconfig','rb').read()
i = d.find(b'<?xml'); j = d.find(b'</plist>', i)
open('mc.plist','wb').write(d[i:j+8])
print(d[i:j+8].decode('utf-8','replace'))
```

`grep -a '<?xml'` 会因为换行/编码差异直接 miss，一定用 `bytes.find`。

## 2. payload 类型 → 情报

| `PayloadType` | 情报价值 |
|---|---|
| `com.apple.dnsSettings.managed` | DoH/DoT 端点。运营商自建解析，往往未被污染，可用来换 IP 查 origin |
| `com.apple.vpn.managed` | VPN 网关地址、认证方式、可能带账号 |
| `com.apple.security.root` | 安装根证书 = 具备 HTTPS 中间人能力（若同时有代理/VPN payload，基本可定性为 MITM 基础设施） |
| `com.apple.webClip.managed` | 隐藏书签 / 伪装 App 入口 URL |
| `com.apple.wifi.managed` | 固定 SSID / 代理设置 |

同时记录：`PayloadDisplayName`（就是社工话术原文）、`PayloadOrganization`、`PayloadRemovalDisallowed`（`true` = 不可移除，属「防封禁」部署，是运营意图的直接证据）。

## 3. DoH 端点实战：拿真实 origin

Cloudflare Gateway 形态：`https://<id>.cloudflare-gateway.com/dns-query`

```bash
for i in $(seq 1 15); do
  curl -sk --max-time 10 \
    'https://<id>.cloudflare-gateway.com/dns-query?name=<target-domain>&type=A' \
    -H 'accept: application/dns-json' \
  | python3 -c "import json,sys; [print(a['data']) for a in json.load(sys.stdin).get('Answer',[]) if a.get('type')==1]"
done | sort | uniq -c | sort -rn
```

要点：

- **必须查十几次。** CDN 回源池是轮询的，一次只吐一个。实测同一域名 12 次查询拿到 5 个不同 IP，其中两个是本地 DNS 完全没出现过的网段。
- 打这个 DoH **不经过目标 WAF**（你打的是 Cloudflare Gateway），可安全高频枚举。
- 拿到新 IP 后按 `Host:` 头直连，先跑一个已知可用路径（如配置接口/favicon）做基线，再谈 WAF 绕过。
- DoH 只解决「解析未污染」，不解决「源站已封你 IP」；新 IP 也可能是 504 的死节点，逐个验活。

## 4. 交付口径

profile 文件 hash、`PayloadType` 清单、DoH/VPN/CA 端点、用 DoH 新发现的 origin IP 列表 + 每个 IP 的端口态与基线响应、`PayloadRemovalDisallowed` 判定、社工话术原文。

## Pitfalls

- 文件是 PKCS#7 签名，但**不需要验签也不需要证书**——plist 就是明文 embed 在 octet string 里。
- `file` 报 `DER Encoded PKCS#7 Signed Data` 时不要去找 openssl `smime -verify`；直接字节搜 `<?xml`。
- plist 可能不含 `PayloadContent`，只有顶层 `PayloadDisplayName`（比如只是个占位壳）；此时情报价值低，别硬写。
- 同一个 DoH Gateway 可能同时服务多个域名，拿到 endpoint 后把目标所有已知域名都过一遍。
- DoH 返回的 IP 不保证能连；先 `port check` 再打，不要把一个 504 死节点写成「已定位源站」。

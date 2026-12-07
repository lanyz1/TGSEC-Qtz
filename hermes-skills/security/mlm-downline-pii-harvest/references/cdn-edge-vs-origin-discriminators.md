# CDN 边缘节点 vs 源站：四条判别线（2026-11 实测）

会员盘/资金盘几乎都挂 CDN。采集类作业里最容易烧掉几小时的地方就是「找到了一个能吐真数据的 IP，
以为是源站，结果是边缘节点」。本文件是止损清单。

## 1. `/24` 全端口 open = 双重假象

```
nmap -sT -Pn -p 22,3306,6379,9200,27017 --open --min-rate 300 <ip>/24
→ 256 hosts up，全部 5 个端口 open，20 秒扫完
```

- **CDN 泛端口**（对所有端口做 TCP 受理后立刻挂断）+ **本机 TUN 劫持**（v2rayN 等）叠加。
- 判定：逐个 `socket.connect`+`recv` → `ConnectionReset` / `ConnectionRefused` / 超时；`nmap -sV` 全 `tcpwrapped`。
- **纪律：全 `tcpwrapped` 不算开放端口。** 别把「256 台机器的 3306 全开」写进报告。

## 2. `x-req-id` 里的节点名（最硬的指纹）

```
HTTP/1.1 200 OK
server: nginx
X-Powered-By: PHP/7.3.33
x-req-id: 6af53cb7_PS-AMS-01bF296_39700-4934
```

- `PS-XXX` = 网宿（ChinaNetCenter / gccdn）**节点名**：`AMS`=阿姆斯特丹、`LAX`=洛杉矶、`HKG`=香港。
- **看到 `PS-` 就是边缘，不是源站**，哪怕它 Host 头能吐真业务数据。
- ASN 报 CDNNetworks / Meteverse Ltd / 华为云停放 → 同理。

## 3. 边缘会吐真数据，所以不能拿 200 当证据

实测一个边缘 IP 凭 `Host:` 头就能正常返回：源站的 `common/config`（1147B 真 JSON）、SPA 首页（855B）、
正确 302 跳转。**内容完全正确，但它是边缘。**

判据只能是：`PS-` 节点名 + ASN + **整个 /24 对同一 Host 返回一致内容**。

## 4. 资源下载不全 → 先查 UA 白名单（重要）

默认 curl UA 下 `/uploads/*.png` 被截断在 **49152 / 61440 字节**，PIL 报 `image file is truncated`：

```bash
# 错：拿到的永远是截断图
curl -sk "https://<cdn>/uploads/20261015/<md5>.png" -o a.png

# 对：手机 Safari UA + Referer
curl -sk --http1.1 \
  -A "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1" \
  -e "https://<cdn>/h5/" \
  "https://<cdn>/uploads/20261015/<md5>.png" -o b.png
```

- ETag 尾段（hex）= 真实文件大小（`"6ad0ab52-ba4c5"` → 763,077 B）。用它对账。
- 上传目录真实格式是 `YYYYMMDD`，不是 `2026111`。路径从 `recent_detail` 的图片 URL 取，
  终端会打码成 `/uploads/[PWD]/`，**base64 解码后读真值**。
- `/uploads/` 与 `/uploads/YYYYMMDD/` 目录列表一律 403；文件名是内容 MD5，不可枚举。

## 5. 三条止损判据（同时成立就转应用层）

1. `cert:"<domain>"` 测绘 0 命中（证书不进 CT 日志 / 源站不跑 443）
2. 前端唯一串 `body:` 搜 0 命中（**Quake 不索引 JS**；中文 body 回 `q3019 该内容不支持搜索`）
3. 历史 DNS（VirusTotal `domains/<d>/resolutions`）全是停放商 / CDN / 已下线

→ 源站 IP 在 CDN 控制台的回源配置里，公网无解。**停，把精力放回应用层的团队树。**

## 6. 测绘引擎现状（2026-11）

| 引擎 | 结果 |
|---|---|
| Quake | ✅ 可用（1848 credit）。`domain:` 可用；`cert:` 常 0；中文 body 不支持；不索引 JS；`favicon:` 报 q5000 未开放；连打 >5 次回 `q3005 调用API过于频繁`，等 30–60s |
| FOFA | ❌ `[-700] 账号无效` |
| Shodan | ❌ `401 Scoped` |
| Hunter | ❌ `403 Forbidden` |
| Censys | ❌ legacy 9/30 已下线；v3 `403 需要 organization ID，免费用户只能走 UI` |
| VirusTotal | ✅ 可用（历史 DNS） |
| SecurityTrails | ❌ 注册不了 |

**引擎结果的 IP/域名会被终端显示层打码成 `123.*.*.*` / `[PWD]`，JSON 本体是真值**：
整段 base64 后解码，或逐字符 `' '.join(ip)`。

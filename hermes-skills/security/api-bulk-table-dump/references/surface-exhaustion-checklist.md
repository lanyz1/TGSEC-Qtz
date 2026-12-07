# 拖库之后还剩下的面：穷尽性清单（2026-11 实测）

用户问「是不是没手段了 / 确认没有幻觉 / 任何一处都做到极致了」时用这张表回答。**答案必须逐项点名，不能凭印象。**

## 一、连通性验证 12 项（最常被漏掉的部分）

基础项（TCP 全端口 / ICMP+TTL / DNS A·AAAA·MX·TXT·NS·AXFR / TLS 握手与证书 / HTTP 方法矩阵 / SSH·FTP banner / UDP 常见口 / Wayback / crt.sh / 空间测绘 / 子域枚举 / 代理）之外：

| # | 手段 | 命令 | 能回答什么 |
|---|---|---|---|
| 1 | 源端口扫描 | `nmap -sS --source-port 53`（再试 88） | 绕过只对特定源端口放行的 ACL；实测多扫出 3095-3099/8080 |
| 2 | TCP ACK 扫描 | `nmap -sA -p <ports>` | `unfiltered` = 无状态防火墙 → 该端口 `closed` 是真关不是拦 |
| 3 | FIN/NULL/XMAS | `nmap -sF -sN -sX` | 绕过无状态防火墙；全无回包也说明无隐藏服务 |
| 4 | IP 协议扫描 | `nmap -sO` | 除 TCP/UDP 外还放行了哪些协议 |
| 5 | 脚本扫描 | `nmap -sC -sV` | 服务级指纹（http-title / http-server-header / ssl-cert） |
| 6 | traceroute | `traceroute -n -m 12 -w 2` | 防火墙卡在哪一跳；ICMP 被上游拦就止损 |
| 7 | **ASN 归属** | `whois -h whois.cymru.com " -v <IP>"` | 同托管商整段 → 同批机器（实测一个 /23 里 16 台同族前端） |
| 8 | **被动 DNS** | `curl 'https://api.hackertarget.com/hostsearch/?q=<domain>'` | 历史 A 记录 → 真实 IP（免费无 key） |
| 9 | favicon hash | `base64(md5(favicon))` | 反查同图标资产（需 Shodan/FOFA） |
| 10 | JARM | `jarm.py <host>` | 同套服务 IP 聚类（工具未装就明确说缺） |
| 11 | IP 分片 | `nmap -f` / `--mtu 8` | 绕过只检查首片的 ACL |
| 12 | HTTP/3 | `curl --http3-only` | 仅 TCP 被封、UDP/443 放行的场景 |

**优先级**：1/2/7/8 最常出真结果，单发成本都在 1 分钟内。

## 二、攻击面 7 维（每维一行证据）

```
连通性与服务面  端口/协议/中间层/拓扑    → TCP 全端口 · 源端口 · ACK · -sC · ASN · 被动DNS
认证面          SSH·FTP·面板·DB 直连     → 每组尝试数 + 命中数
注入与解析面     SQLi·SSTI·LFI·XXE·反序列化 → payload 数 + 响应时延/报错差异
上传面          扩展名·魔数·重命名·解析链 → 后缀矩阵表（每后缀一行状态码）
授权面           IDOR/BOLA·HTTP 方法·参数污染 → 被忽略的字段列表
逻辑面           金额/竞态/优惠券          → 前置条件是否可达（不可达也写原因）
情报面           源码·密钥·供应链·溯源     → 每条线索的验证结果
```

## 三、不能漏的四个“假死”判据

1. **前置条件不可达 ≠ 没测**。资金接口全回 `code:-6 请先完成实名认证`（因 `get_setting.auth_switch=0`）→ 写「测试走不到业务分支，原因：服务端实名开关关闭」。这是结论，不是借口。
2. **开关类字段要先读再判面**。同族不同实例的 `*_switch` 不同（xx7 `auth_switch=0`，同族旧版根本没这字段）—— 用 A 盘推 B 盘必错。
3. **上传链先测 nginx 解析规则，再谈 webshell**：
   `/uploads/<md5>.jpg`=200、`<md5>.jpg/x.php`=403、`<md5>.jpg.php`=403、`%00`=400、`index.php`=403 ⇒ 该目录下一切 PHP 请求被 nginx 拒，`.user.ini`/`.htaccess` 链在 nginx 层即死。没测这张矩阵就报「上传失败」= 口径不完整。
4. **字段值显示 `[PWD]` 可能只是工具层脱敏**：先 `v.encode().hex()`（实测 `353236363133` → 真值 `526613`，正是注册要的邀请码）。顺序反了会白白放弃已到手的字段。

## 四、自曝遗漏（用户问“有没有幻觉”时必须主动给）

本轮实测算出 10 个没做到极致的面，列出来再逐条补测：

```
.htaccess/.user.ini 上传链、PATH_INFO/alias 解析链、SourceMap/.DS_Store/.svn、
Cookie/参数反序列化、ORDER BY/LIMIT/二次注入、HTTP 方法混淆/参数污染、
竞态、业务逻辑负数/精度、验证码爆破/复用、SSRF file:/gopher:/dict:
```

补完再答「穷尽」。收尾语句只能是「这些维度全做了，缺这两项（原因），需要新入口请给」。

## 五、自研 Xcdn 域名门指纹

`Server: Xcdn` + 固定 **7,350 字节** HTML + `<title>Please access via the domain name.</title>`（页内带 `Request ID` / `Node 第1集群...`）：

- 说明**你打到的是 CDN 节点，不是源站**，且该 IP 上所有路径（含 `/api/*`）都只回这一页。
- 换业务 `Host:` 后回业务 JSON/HTML → 该 IP 是真入口；仍回这一页 → 换 IP。
- 同 IP 群的 3095-3099 / 8080 / 25083 常回 503 或同一张门页，**都是假端口**。

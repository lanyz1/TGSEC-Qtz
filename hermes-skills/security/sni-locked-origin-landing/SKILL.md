---
name: sni-locked-origin-landing
aliases: ["直接访问IPTLS就报错", "源站不认IP只认域名", "用域名才连得上源站"]
description: Use when origin TLS rejects IP as SNI. Land on hostname.
---

# SNI-locked origin landing

CDN/WAF 后面已经拿到源站 IP 之后：先把 TLS 落到正确 vhost，再谈泄露/SSH/1day。
用户要 root / 超管时，这一步排在继续磨会员 API 之前。

溯源本身走 `origin-ip-discovery` / `cdn-origin-tracing`。本卡只管**落地与邻机判别**。

## Procedure

1. **TLS wrap 用源站主机名，不用 IP。** `Host` 头和 `server_hostname`/SNI 都设成源站 vhost（如 `relay-origin.<brand>`）。Python `ssl.wrap_socket(..., server_hostname=IP)` 或 `HTTPSConnection(IP)` 不带 SNI override → `TLSV1_UNRECOGNIZED_NAME`。那是 **SNI 锁**，不是源站宕机。curl 用 `--resolve vhost:443:IP https://vhost/`（`--resolve` 会把 SNI 设成 vhost）。
2. **对一下默认 vhost。** 故意用错 Host / 错 SNI：nginx 默认欢迎页或裸 404 = catch-all，不是新应用。只有 SNI+Host 双匹配才出业务页。记下业务头（`X-*-Relay*`、`Server`、health JSON）。
3. **用户点名 root / 超管 / 服务器权限：第一回就是源站机，不是另一轮会员 API。** 顺序锁死：
   - **`-p-` 全端口**（不是 `--top-ports 200`）；再 `-sV` 活口。
   - SSH banner；本机 `~/.ssh/` 私钥对 root/ubuntu/www-data/git/deploy **BatchMode 各试一次**就停。公钥-only + denied = 这把钥匙不是这台机的。OpenSSH 10.2p1 上 CVE-2026-59995 是**已认证** sftp 路径约束，不是未授权 RCE；别当 regreSSHion 打。
   - 源站路径：`/.env` `/.git/HEAD` wrangler/backup/actuator/druid/phpinfo、alias/`..;/`/`%2e`、PUT/TRACE。
   - **`-p-` 只剩 22/80/443 + SSH 公钥-only** → 立刻切 `vps-provider-panel-pentest`（WHOIS 定商 → 客户门户 reset-root），别再回会员面。
   - nuclei 打源站必须带 SNI+Host，**不要用 `-resolve`（v3.11 没有这个 flag）**：
     ```
     nuclei -u https://ORIGIN_IP -sni VHOST -H 'Host: VHOST' -tags cve,rce,exposure,misconfig,panel -severity critical,high,medium -ni
     ```
4. **源站自己回 `/cdn-cgi/trace`。** `h=` 是箱子上 cloudflared/CF 隧道绑定的 **隐藏 CF 区名**，通常是同盘另一入口（health/admin/h5 同源），不是新源站。Access/certs/metrics/cloudflared 路径按 404 处理；拿 `h=` 去打那个 hostname 的后台限流桶（常与 ESA/源站分桶）。
5. **共享 VPS /24 先看证，再看端口。** rdns 像 `Host-By.DMIT.com` / 同类机房 = 租户混部，**不是**「整段都是这家」。对每个活邻居取证书 SAN/CN：对不上目标品牌/产品指纹（health JSON、业务头、同 SPA）= 出范围，**包括邻居上的 3306/8888/5555**。通配 308 `https://<任意Host>/h5/` 是别人的 Caddy catch-all，不是同盘源。
6. **边缘多 HTTPS 口 = 同应用镜像。** ESA/防御网常把同一 health JSON 挂在 `:443 :8443 :2053 :2083 :2087 :2096`。身份 JSON + `X-*-Relay*` 一致 = 同一后端，不是新后台。HTTP `:80 :8080 :8880` 的 301 指回 `https://<host><同路径>` 同理。别把多端口当新管理面。
7. **nginx 版本不等于 Rift。** `Server: nginx/1.28.x` + 长 query 200 / `/rewrite-test` 404 是 SPA fallback，不是 rewrite 堆溢出。Rift 走 `nginx-rift-cve-2026-42945`，不要在源站落地阶段用长 URI 自证。

## Pitfalls

- 源站 IP 上 `Host: target` 但 SNI=IP → 握手失败。先修 SNI，再判「源站不可达」。
- `cloud-subnet-sibling-recon` 的「/24 通常是同一账号」只适用于**云账号独占段**。共享 VPS 段用证 SAN 一票否决，别把邻机 MySQL 当主目标库。
- 用户点名 root/超管：停会员 API 深挖，按本卡落地源站。会员面打穿 ≠ 源站 shell。
- 源站后台写口仍可能 `ADMIN_ORIGIN_INVALID`：应用认边缘 Origin，直连 IP 只能做泄露/SSH/1day，不能当已登录后台。
- CT 只有 apex + origin vhost + 一个无解析名 = 子域爆破结构性空，转 vhost/隐藏 CF 区，别加前缀字典。
- 边缘 `:8443/:2053/:2083/:2087/:2096` 回同一 `/api/v1/health` — 记成 alias，不重复打后台。

## Related

- 找 IP：`origin-ip-discovery` `cdn-origin-tracing` `cf-hidden-origin-tracing`
- 通道谁在答：`backend-channel-triage`
- 邻机管理面：`cloud-subnet-sibling-recon`（先过本卡 §5 再扫）
- 1day：`1day-nuclei-kit`
- WHOIS RIR 换源 + DMIT 客户门户：`references/whois-rir-and-provider.md`
- 提供商面板（JTTI 类）：`vps-provider-panel-pentest`（用户自有卡；Rift CLI 以 `nginx-rift-cve-2026-42945` 为准，探针 `affected_hint` 不可信）

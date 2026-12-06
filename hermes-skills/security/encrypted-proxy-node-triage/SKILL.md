---
name: encrypted-proxy-node-triage
aliases: ["trojan节点怎么当出口用", "xray节点能拿来换IP吗", "代理节点连不上怎么排查", "现成节点怎么变成出口"]
description: "Use when a trojan/xray node must become an egress."
version: 1.0.0
tags: [pentest, egress, trojan, xray, pprof, go-build-tags, proxy]
---

# 自建加密代理节点：从 pprof 到可用出口

对付攻击者/运营方自建的 trojan-go / xray / v2ray 节点。**节点出现在目标的登录成功日志里，说明它在目标的白名单内**——这是把它变成出口的全部动机。

## 步骤

1. **先确认它是 Go 写的自建分支。** 访问 `/debug/pprof/`：返回 pprof 索引页就是 Go；`/debug/pprof/cmdline` 直接给启动命令，含配置路径（`/usr/bin/trojan-go\0-config\0/etc/trojan-sm/fc-1818.json`）。**一个进程一个 pprof 端口**——扫到两个 pprof 端口就是两个实例，各自绑不同的 json，别以为其中一个没用。
2. **判协议，别硬当 HTTPS。** `openssl s_client -connect host:port` 回 `WRONG_VERSION_NUMBER` = 该端口是明文或非 TLS；握手成功再看 ALPN。trojan 端口通常吃 TLS，SS/其它可能不吃。
3. **编译匹配的 client —— 注意 build tags。** trojan-go 默认 `go install` **只出 version stub**（`--help` 只有 `-version`），因为功能注册在带 `//go:build client || full || mini` 标签的文件里。必须：
   ```bash
   go install -tags "full" github.com/p4gefau1t/trojan-go@v0.10.6
   ```
   **验收标准是 `--help` 里出现 `-config` 和 `-api`**，不是能跑 `-version`。版本字符串写 `Custom Version` 只是上游的默认值，不代表拿到假包。
4. **日志级别方向别搞反。** `log_level: 0` 才是全量（数字越大越静）。用 0 跑一次，看真实错误：
   - `tls failed to handshake with remote server | read: connection reset by peer` = 服务端主动 RST
   - `invalid user` / 认证类文案 = 握手成功、密码错（**这是好消息**，说明通道活着）
5. **区分「SNI 错」和「端口自身有 IP 过滤」。** 换不同 SNI 逐个试（`ssl.sni` 填目标域名、品牌域、配置文件名派生）。**若 20+ 个候选 SNI 全部回同一句 `tls failed … reset by peer`，就停止猜 SNI**——那是端口前置了源 IP 过滤器，换多少 SNI 都是白费。此时唯一出路是拿到一个该端口放行的源 IP，回到上级目标的白名单分析。
6. **把节点变成出口再验一次。** client 起来后 `curl --socks5-hostname 127.0.0.1:<本地端口> https://api.ipify.org`，出口 IP 应等于节点 IP；再用这个出口打目标，看回 `400`（干净）还是 `403 您的 IP: …`。

## Pitfalls

- **节点在目标白名单里 ≠ 你能连它。** 两扇独立的门：目标放行节点 IP、节点放行你。前者成立不推出后者。别把「它出现在成功登录日志」当成「我能用它」。
- **`/debug/pprof/heap` 里通常没有配置明文。** `json.Unmarshal` 后的字段可能已被 GC；出现 `go-sql-driver/mysql`、`scramblePassword` 一类符号只证明**编译进去了**，不代表运行期在用，更不给你 DSN。想要密码只能读配置文件本身。
- **别把 pprof 端口当 trojan API。** `trojan-go -api get -api-addr host:6544` 会回 `rpc error … connection closed`（那是 HTTP pprof 不是 gRPC API）；真 API 端口通常直接 refuse。API 默认 `127.0.0.1:10000`，多数部署不对外开放。
- **客户端进程残留会伪装成连接失败。** 复用固定本地端口时第二个实例报 `adapter failed to create tcp listener | bind: address already in use`，而 curl 连的是第一个进程——看起来像握手失败。每次换随机空闲端口，或先确认监听者 PID。
- **`component/mysql.go` 这类文件存在 = 该分支支持 MySQL 用户后端**，用户表在库里、不在配置里。但读不到 DSN 时这条线是死的，不要反复从 heap 里刨。
- **一个节点多个 pprof 端口时，逐端口拿 `cmdline` 再决定试哪个**——不同 json 可能是不同的用户/端口/证书，不要只测第一个。

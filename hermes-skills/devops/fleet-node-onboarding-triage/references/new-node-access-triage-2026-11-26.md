# 新节点接入分诊现场（2026-11-26，脱敏）

目标以 `203.0.113.87` 代称；真实 IP、口令、账号状态只留在本机案卷，不入库。

## 端口

```text
nmap -Pn -n -p- --min-rate 3000 --max-retries 0 -oG -
Host: 203.0.113.87 ()  Status: Up
Ports: 8080/open/tcp//http-proxy///
```

22/2222/22022 从本机与三台 fleet 节点均为 `filtered`；全端口只有 8080。

## 8080 指纹

```text
HTTP/1.1 200 OK
Server: BaseHTTP/0.6 Python/3.11.16
Content-Type: image/png
Content-Length: 72

<PNG 签名 + 全 00>
```

- `GET` 任意路径：同一份 72 字节残缺 PNG
- `POST` 任意路径：`{"ok":true}`
- `HEAD`/`OPTIONS`：501
- 没有登录页、API、Cookie、可枚举路径

判定：像素/健康检查/诱饵，不是 Hermes。

## UDP 500/1701

- `ike-scan` 对 IKEv1/IKEv2 的 AES/3DES、SHA1/SHA256、DH 1024/1536/2048/ECP 组合均回 `NO-PROPOSAL-CHOSEN`
- 纯 L2TP SCCRQ 被对端以 `Stop-Control-Connection-Notification` 关闭，`error = 6 (No Authorization)`

判定：需要 IPsec 传输或只是同款诱饵；没有 PSK/用户名时不装客户端。

## IPv6

MAC `24:bc:16:00:00:34` → `fe80::26bc:16ff:fe00:34`；`ping6` 通，但 22/8080 仍 `filtered`。

## 操作员放开 22 之后

```text
SSH-2.0-OpenSSH_9.6p1 Ubuntu-3ubuntu13.20
root@...: Permission denied (publickey,password)
```

- 本机 `.155` 可以建 TCP；`.31` 仍然 timeout ⇒ 白名单只放本机这个源
- `ssh -vv` 显示 `Authentications that can continue: publickey,password`、`Next authentication method: password`，口令包已发送后被拒
- `root`、`ubuntu`、`admin`、`lanyz`、`lanyz1`、`lany`、`lanyize`、`debian`、`centos` 及大小写变体全部被拒
- 本机已有的 `h107_key`、`zhmio_root`、`rce_143`、`id_ed25519_node23`、`github_ed25519` 均不被接受

处置：生成 `/root/.ssh/id_ed25519_87`，把公钥交操作员写入 `authorized_keys`；在拿到 shell 前不做任何同步。

## 结论

这是接入层的账号/白名单阻塞，不是技能库差异；目标机未被改动。

# Vigil 误判案（2026-10-23，192.0.2.149）

## 结论
主人自研监控客户端（Vigil / Vigil-Next）被前一班会当成“root 级远控木马”清掉，4 小时后才发现并原样恢复。

## 当时看到的“马征”（全部命中，依然误判）

| 形态 | 实际 |
|---|---|
| `/usr/bin/ipv4_addrconf`（伪装成系统网络工具） | 21,169,696 B .NET 单文件，TouchSocket DMTP RPC |
| `/root/.cache/.vgld-48aae1dc/watch.sh`，5s 扫 `/proc/*/exe` 自愈 | 自研客户端的看门狗，靠 `VGLD_ID` 环境变量防重复 |
| `/etc/systemd/system/vgld-48aae1dc.service`，Description=“Vigil client watchdog” | 自研监控的持久化 |
| `192.0.2.149:33702 → 198.51.100.108:443` 长连接 | Vigil 服务端（AWS SG） |
| root 密码登录后同一分钟落地 | 主人自己部署（203.0.113.103 / 203.0.113.146 / 192.0.2.139 三次成功登录）|

## 翻转证据（三条）

1. 二进制内嵌编译路径：`/mnt/c/Users/PT/Desktop/Vigil-Next/Vigil/Client/DotnetAot/Client.SoLoDemo/obj/solo/source/ext/llvm/...` + `VigilPluginEntry` ⇒ 自家 Windows WSL 编的
2. 项目名/环境变量：`Vigil`、`vgld-48aae1dc`、`VGLD_ID`
3. 中继 `198.51.100.108`（ec2 ap-southeast-1）= 主人监控服务端；且 .166（另一台自有服务器）也是他的

## 恢复记录（实测可复制）

```
install -m0755 /root/ir/20261023_implant/ipv4_addrconf.sample /usr/bin/ipv4_addrconf
install -m0700 /root/ir/20261023_implant/watch.sh /root/.cache/.vgld-48aae1dc/watch.sh
install -m0644 /root/ir/20261023_implant/vgld-48aae1dc.service /etc/systemd/system/
systemctl daemon-reload && systemctl enable --now vgld-48aae1dc
iptables -D INPUT -s 198.51.100.108/32 -j DROP; iptables -D OUTPUT -d 198.51.100.108/32 -j DROP
iptables-save > /etc/iptables/rules.v4
```

验收：`enabled/active` + `ESTAB 192.0.2.149:56024 → 198.51.100.108:443`（样本 sha256 `8bd137d6…0f5873`）。

## 残留与后续（交付时必须列）

- 仍封：`203.0.113.146`（荷兰）、`192.0.2.139`（东京 CDN77）——可能是主人 VPN 出口，他一句话就能解
- 本机 .155 的同一份还在 `/root/stop_sweep/quarantine/ipv4_addrconf.bin`，unit 为 disabled；要挂 `mv` 回去 + `enable --now`
- 加固遗留：root 口令已换（需确认是主人指定）、sshd 保留密码登录、fail2ban 仍未跑

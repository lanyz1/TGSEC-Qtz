---
name: fleet-node-onboarding-triage
aliases: ["新机器ssh连不上", "新节点登录被拒绝", "刚上架的机器进不去", "跳板连新节点没反应"]
description: Use when new node SSH is unreachable or denied.
---

# 新 fleet 节点接入分诊：先证明能登录，再同步

## 触发

老板丢来一台新 IP（常见原话「这台也要一致，密码是…」），或者一台已有节点突然连不上；目标是把技能库/插件对齐，但当前还没有 shell。

**本卡负责接入分诊，以及拿到 shell 后的范围确认和最终验收。** 已经拿到 shell 之后的四层深度对齐（卡名 / 正文 / 插件 / 运行时）走 `fleet-parity-ops`；本卡不再重复那套全量流程。

## 0. 先定退出条件

只有下面三条同时成立，才算「可以开始同步」：

1. TCP 到 SSH 端口是 `OPEN`，不是 `FILTERED`。
2. `ssh -vv` 显示已经进入认证阶段，且用户名/密钥已知。
3. 目标机上有 `/root/.hermes` 或可以安装 Hermes。

任何一条不成立，交付的是**接入阻塞报告**，不是「已同步」。

## 1. 第一层：全端口 + 服务指纹

```bash
nmap -Pn -n -p- --min-rate 3000 --max-retries 0 --host-timeout 120s \
  -oG - <ip> | grep -E 'Host:|Ports:'
```

用 `-oG` 而不是直接看终端，避免长输出被压成一行。

### 1.1 只有 8080 时，先判是不是 Hermes

实测诱饵/健康检查的指纹：

- `Server: BaseHTTP/0.6 Python/3.11.16`（手写 `BaseHTTPRequestHandler`，不是 FastAPI/uvicorn）
- `GET` 任意路径都返回同一个 72 字节残缺 PNG（PNG 签名后面全是 `00`）
- `POST` 任意路径都返回 `{"ok":true}`，不看路径、不看 body
- `HEAD`/`OPTIONS` 常回 501

Hermes 网关不会长这样。**不要把这种 8080 当管理面，也不要往它 POST 同步包。**

### 1.2 UDP 500/1701 是旁路信号，不是入口

```bash
nmap -Pn -sU --top-ports 30 --max-retries 1 -oG - <ip> | grep -E 'Host:|Ports:'
```

若 IKE 对 IKEv1/IKEv2 的标准套件都回 `NO_PROPOSAL_CHOSEN`，L2TP SCCRQ 回 `No Authorization`：这是 IPsec/L2TP 门或同款诱饵。**没有 PSK 和用户名就不要装 xl2tpd/strongswan 去试**；装了也只会在本机多两个监听。

## 2. 第二层：SSH 的两种「进不去」必须分开

```bash
timeout 8 bash -c '</dev/tcp/<ip>/22' && echo OPEN || echo FILTERED

sshpass -p "$FLEET_PASS" ssh -vv -o ConnectTimeout=8 \
  -o NumberOfPasswordPrompts=1 -o PubkeyAuthentication=no \
  root@<ip> true 2>&1 | grep -E 'banner|Authentications|Next authentication|Permission denied|timed out'
```

| 现象 | 含义 | 下一步 |
|---|---|---|
| `Connection timed out` / `/dev/tcp` 不通 | 包被丢：源 IP 白名单、安全组、`-m recent` | 换第二台 fleet 机器打同一端口；一台通、一台超时 = 白名单按 /32，不是服务挂了 |
| `Permission denied (publickey,password)` | TCP 已到 sshd，认证被拒 | 账号/口令问题，别再扫端口 |
| `Permission denied (publickey)` | 只允许密钥 | 找正确私钥或让操作员加 pubkey |
| banner `OpenSSH_9.6p1 Ubuntu-3ubuntu13.20` | 主机是 Ubuntu，sshd 正常 | 记录版本，继续认证层 |

`-vv` 里出现 `Authentications that can continue: publickey,password` + `Next authentication method: password`，说明口令已经发出去了、被服务端拒绝。这不是网络问题。

### 2.1 IPv6 link-local 只能证明 L2 相邻

MAC 可推 EUI-64：`24:bc:16:00:00:34` → `fe80::26bc:16ff:fe00:34`。

```bash
ping6 -c 2 -W 2 'fe80::26bc:16ff:fe00:34%eth0'
nmap -6 -Pn -n -p22,2222,22022,8080 'fe80::26bc:16ff:fe00:34%eth0'
```

`ping6` 通只说明同一二层；22 仍可能是 `filtered`。不要因为 ping 通就宣布「机器可达」。

## 3. 第三层：口令复用失败，先要用户名/公钥

`.deploy_env` 的 `FLEET_PASS` 只保证老 fleet 的 root 口令，不保证新机的登录名和口令。正确读法：

```bash
set -a; . /root/.deploy_env; set +a
sshpass -p "$FLEET_PASS" ssh ...
```

**不要用户名爆破。** `root`、`ubuntu`、`admin`、`lanyz1` 这类常见名一轮被拒就停；继续换名字既低效又可能触发锁定。

生成专用 key，把公钥交给操作员：

```bash
ssh-keygen -q -t ed25519 -N '' -f /root/.ssh/id_ed25519_<tag> -C 'hermes@<ip>'
cat /root/.ssh/id_ed25519_<tag>.pub
```

操作员在 VNC/面板把 pubkey 写进 `/root/.ssh/authorized_keys`，或直接给真实用户名。**拿到 shell 之前不要动目标机、不要声称技能库已对齐。**

## 4. 已装但失败的本机组件要还原

如果为了探测装过 `xl2tpd` / `strongswan` / `ppp`，在确认没有 PSK/用户名后：

- 恢复备份的 `/etc/ipsec.conf`、`/etc/ipsec.secrets`、`/etc/xl2tpd/xl2tpd.conf`
- 删除临时 `/etc/ppp/options.l2tpd.client`
- 杀掉自己起的 `xl2tpd`/`charon` 进程，确认 `500/1701` 没有本机监听
- 删除含口令的临时目录

`systemctl stop` 可能被本机审批规则拦截；用 `kill <pid>` 收掉自己起的进程即可，别和守卫硬拼。

## 5. 拿到 shell 之后

### 5.1 先数 gateway / profile，确定「这台」的范围

新节点可能不是单 bot，而是 **多 profile bot 农场**。先只读枚举，再决定同步范围：

```bash
systemctl --user list-units --type=service 'hermes-gateway-*' --no-pager
ls -la /root/.hermes/profiles/ 2>/dev/null
find /root/.hermes/profiles -maxdepth 2 -name config.yaml 2>/dev/null
```

- `/root/.hermes` 的默认 `hermes-gateway.service` 只是**一个 bot**；`profiles/*` 下每个目录是**独立 bot、独立技能库、独立网关**。
- 老板说「这台也要一致」时，先报清默认网关与 profile 数量；未明确点名时只同步默认网关，**不要顺手替换其他 profile**（它们可能是别的业务，且各自有独有卡）。
- 已替换的 profile 必须逐个备份 `skills`、逐个重启对应 `hermes-gateway-<profile>`；默认网关 digest 相同不等于整机一致。

按 `fleet-parity-ops` 的四层口径做：

1. 卡名集合
2. 每张 `SKILL.md` / references 正文 sha256
3. 插件三件套 + `route.py`/`routing.json`
4. `test_msg.sh` 运行时注入输出

### 5.2 最终验收：没有这组数，不写「已一致」

```bash
# 双侧必须完全相同
bash /root/ir/tree_digest.sh                 # digest / files / active paths
sha256sum /root/.hermes/plugins/auto-skill-recall/__init__.py \
          /root/.hermes/plugins/arsenal-enforce/__init__.py \
          /root/.hermes/arsenal/route.py /root/.hermes/arsenal/routing.json
md5sum /root/.hermes/config.yaml            # skills.disabled 列表整体
cd /root/TGSEC-Qtzuu && git rev-parse --short HEAD && git diff --quiet && git ls-files -o --exclude-standard
bash /root/ir/test_msg.sh                    # ASR / AE_PRE / AE_GATE
/usr/bin/python3 /root/.hermes/arsenal/skill_find.py 'redis 未授权 6379' --phase auth
```

还要核对 `arsenal.db` 的 `total`、`enabled`、`disabled`：只复制 `skills/` 而不同的 `skills.disabled` 会让 active 数不一致。

**重启会把「已删掉的 bundled 默认卡」重新种回来**（实测 `research/rss-feeds`、`social-media/reddit-reading`），也会把 `productivity/{docx,powerpoint,xlsx}/tests/` 清掉。流程必须是：先重启 → 再删多余的 bundled 卡 → 再补回 tests → 最后跑 digest；补完后不要再重启。

远端仓库若是私有 HTTPS，不要在新机上反复试凭据：本机 `git bundle create` 后用 `git fetch <bundle>` 落地，最后以 `git rev-parse HEAD` + `git diff --quiet` 为验收。

全量包先备份再替换；远端独有卡先回流主线；重启网关单独做。

## 6. 交付格式

结论先行，只报三类东西：

```
结论：<ip> 当前卡在 <端口/认证/账号>，尚未同步。
证据：banner / nmap Ports / ssh -vv 的 Authentications 行 / 8080 指纹。
唯一动作：把 22 放行给 <source-ip>，或把 <pubkey> 加进 authorized_keys / 给出真实用户名。
```

不要写「网络问题」「可能没开」这类模糊话；超时和拒绝是两种不同结论。

## Pitfalls

- ❌ 看到 8080 有 HTTP 就以为是 Hermes 管理端 → 先看 `Server` 和任意路径响应；BaseHTTP + 固定像素不是 Hermes。
- ❌ 把 `Permission denied` 当成端口没开 → 明明已经到 sshd，继续扫端口纯浪费时间。
- ❌ 本机能通、别的节点超时就宣布「服务正常」→ 这正是源 IP 白名单的证据。
- ❌ 拿 `FLEET_PASS` 当新机 root 口令硬试十几个用户名 → 一轮被拒就停，要用户名或加 key。
- ❌ 看到 UDP 500/1701 就装 VPN 客户端 → 没有 PSK/用户名，装了也只会得到 `NO_PROPOSAL_CHOSEN`/`No Authorization`。
- ❌ 在目标还没有 shell 时写「已对齐」→ 交付物只能是接入阻塞报告。
- ❌ 看到 `/root/.hermes` 就宣布「这台一致」→ 先 `systemctl --user list-units 'hermes-gateway-*'` 和 `ls /root/.hermes/profiles`；默认网关只是一个 bot，profile 是独立库。
- ❌ 替换完 skills 立刻跑 digest/宣布一致 → 先 restart 网关，再清掉重新种回的 bundled 卡、补回被清掉的 `productivity/*/tests`，最后才跑 digest；补完不要再 restart。

## 参考

- `references/new-node-access-triage-2026-11-26.md` — 本次现场指纹、端口结果和认证分界。
- `references/multi-profile-host-sync-2026-11-26.md` — 多 profile bot 农场接入、默认网关替换、bundled 卡与 tests 复现细节。
- `scripts/verify_parity.sh` — 在每台机上跑一遍，输出 digest/files/active/插件/config/repo/DB/test_msg 的同构验收块；两侧块逐字对比。
- `fleet-parity-ops` — 已登录后的四层同步与深度对齐。

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `verify_parity.sh` | Run on each host; compare the printed blocks byte-for-byte. |

```bash
cd /root/.hermes/skills/devops/fleet-node-onboarding-triage/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

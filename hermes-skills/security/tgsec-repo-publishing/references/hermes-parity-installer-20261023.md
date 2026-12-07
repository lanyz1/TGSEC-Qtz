# Hermes 配置分享：自包含安装器（2026-10-23 实测）

## 为什么需要它

`deploy-hermes-parity.sh` 是**推**（本机 → 远端，要求本机能 SSH 到对方）。用户说「我是要分享的」时对方机器往往不可达：

```
203.0.113.149  ping 无响应
port 22 / 2222 / 22022 / 80 / 443  全部超时
```

这种只能给一条**对方自己会跑**的命令。

## 交付物

| 文件 | 作用 |
|---|---|
| `scripts/hermes-parity-install.sh` | 自包含安装器（curl 一行执行） |
| `ai-config/hermes/skills-disabled.yaml` | 本机 `config.yaml` 顶层 `skills:` 段（1,805 条 / 47,912 B），启用状态的真源 |
| `scripts/hermes_config_sync.py` | 只替换目标 `skills:` 段、其余字节不动，自动留 `.bak-<ts>` |

安装器参数：`--keep-soul`（不覆盖对方 SOUL）· `--no-index`（跳过 80s 建库）· `--dir`（仓库落地目录）· `--repo`（换镜像）。

## 两轮验证（都要跑）

**A. 假 HOME + 已有副本（快，验逻辑）**

```bash
rm -rf /tmp/hhtest && mkdir -p /tmp/hhtest
printf 'model:\n  name: test\nskills:\n  disabled:\n    - apple-notes\n    - notion\ntelegram:\n  reactions: false\n' > /tmp/hhtest/config.yaml
cd /root/TGSEC-Qtzuu && HERMES_HOME=/tmp/hhtest bash scripts/hermes-parity-install.sh --dir /root/TGSEC-Qtzuu --no-index
```

实测输出：`卡数 2209` / `SOUL md5 eab9501b524f24cc7d1777abf919971f` / `已写入`；
配置核对：顶层键 `['model','skills','telegram']` 全保留、`disabled: 1805`——证明只换 `skills:` 段，没把对方的 model/telegram 冲掉。

**B. 真 clone（验收分享路径）**

```bash
rm -rf /tmp/tgsec_clone /tmp/hhclone && mkdir -p /tmp/hhclone
HERMES_HOME=/tmp/hhclone bash -c 'curl -fsSL https://raw.githubusercontent.com/lanyz1/TGSEC-Qtzuu/master/scripts/hermes-parity-install.sh | bash -s -- --dir /tmp/tgsec_clone'
```

实测：clone → 技能库 → SOUL → 检索栈 → `没有 config.yaml（Hermes 可能未装），跳过启用状态` → 建库 `(343852,)` → `卡数 2209 / 库 351M`；
再跑 `cd /tmp/hhclone/arsenal && python3 skill_find.py "JWT 伪造 alg 混淆" --phase auth` → `12 hits`，TOP1 `jwt-bypass-pentest score=1259.1`。

## 单命令包装（用户嫌麻烦时）

`/usr/local/bin/hpush`：

```bash
hpush 1.2.3.4 5.6.7.8        # 直接给 IP
hpush                        # 读 /root/hosts.txt
```

内部读 `/root/.deploy_env`（`FLEET_PASS=...`，chmod 600）→ 调 `deploy-hermes-parity.sh --pull`。实测 `hpush 203.0.113.31` 一遍过：`2,209 卡 / disabled 1805 / ✓ SOUL 一致`。

## 踩过的坑

1. **src 传错**：`hermes_config_sync.py /root/.hermes/config.yaml /root/.hermes/config.yaml`（在远端跑，源就是它自己）→ `OK disabled=6`，看着成功实则没变。源必须是本机那份。
2. **`skills-disabled.yaml` 忘了入库**：安装器 `|| echo 跳过（源文件缺失）` 会吃掉错误，目标机静默拿到全 enabled。发版前 `git ls-files ai-config/hermes/skills-disabled.yaml` 必须非空。
3. **别把重启写进脚本**：in-gateway 守卫会拦下含 gateway 重启字样的整条命令/脚本，连 `--dry-run` 都跑不了；文件层同步与重启分开。

## 对外「发这条 curl 就行吗」的答法（2026-10-23 二次核对）

用户问这句时**不许直接答「可以」**，先量三件：

```bash
# 1) raw 与仓内脚本是否同一份
md5sum /root/TGSEC-Qtzuu/scripts/hermes-parity-install.sh
curl -sSL -o /tmp/raw_hpi.sh https://raw.githubusercontent.com/lanyz1/TGSEC-Qtzuu/master/scripts/hermes-parity-install.sh
md5sum /tmp/raw_hpi.sh

# 2) 三条分发路径是否可达（海外出口实测都 200；国内机 raw 常被墙）
curl -sS -o /dev/null -w 'raw %{http_code}\n'      https://raw.githubusercontent.com/lanyz1/TGSEC-Qtzuu/master/scripts/hermes-parity-install.sh
curl -sS -o /dev/null -w 'jsdelivr %{http_code}\n' https://cdn.jsdelivr.net/gh/lanyz1/TGSEC-Qtzuu@master/scripts/hermes-parity-install.sh
curl -sS -o /dev/null -w 'ghproxy %{http_code}\n'  https://ghproxy.net/https://raw.githubusercontent.com/lanyz1/TGSEC-Qtzuu/master/scripts/hermes-parity-install.sh

# 3) 对方能拿到几张卡 = 仓里 hermes-skills/ 的卡数（不是本机卡数）
find /root/TGSEC-Qtzuu/hermes-skills -name SKILL.md | wc -l
find /root/.hermes/skills -name SKILL.md | wc -l
```

本次实测：raw == 仓内脚本（md5 一致，200）；jsdelivr / ghproxy 均 200；**仓 2,226 张 vs 本机 2,228 张 = 少 2 张**（`xxpay-webman-payment-takeover`、`host-implant-triage`，当天新写还没入库）。答案必须把差额说出来——主人要的是「发出去的东西到底全不全」，不是一句「可以」。

镜像的边界：jsdelivr / ghproxy **只镜像脚本文件**，脚本内部仍然 `git clone github.com`。国内机器要稳，给「先自己 clone，再 `bash scripts/hermes-parity-install.sh --dir /path/to/TGSEC-Qtzuu`」，或者 `--repo <镜像地址>`。

脚本行为（读全文确认，别凭记忆答）：`git clone --depth 1` 到 `~/TGSEC-Qtzuu`（已有则 `pull --ff-only`）→ rsync `hermes-skills/` 覆盖 `~/.hermes/skills` → 写 SOUL（默认覆盖，留 `.bak-<ts>`，`--keep-soul` 保留）→ rsync `arsenal/`（不覆盖 db）→ 只改 `config.yaml` 的 `skills.disabled`（备份后替换，其余字节不动）→ 重建索引（约 80s，`--no-index` 可跳）→ 打印卡数 / SOUL md5 / 库大小。

提醒对方的三条硬话：需要 git/rsync/python3 且对 `~/.hermes` 可写；**会 rsync 覆盖同名卡**（先备份 `~/.hermes/skills`）；要保自己的 SOUL 必须加 `--keep-soul`。

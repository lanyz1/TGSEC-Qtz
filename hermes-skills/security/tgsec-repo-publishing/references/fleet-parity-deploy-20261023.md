# 跨机换血实账：SOUL + 技能库 + 启用状态（2026-10-23）

两条 worker（`<IP-REDACTED>` / `<IP-REDACTED>`，下文记 `worker-b` / `worker-c`）的 bot 一直在用当天之前的库。
目标：SOUL.md、技能库、启用状态、检索栈四项与案卷机一致。

## 起点探测

```
worker-b: SOUL 667B  skills 2,205 卡 / 12,846 文件  arsenal.db 349M  gateway active  repo 4a6e3a25
worker-c: SOUL 750B  skills 2,205 卡 / 12,851 文件  arsenal.db 352M  gateway active  repo 4a6e3a25
案卷机: SOUL 3,387B  skills 2,206 卡(后续 2,209)  arsenal.db 351M
```

两台都有 `~/.hermes/arsenal`（不是空机），但 `config.yaml` 的 `skills.disabled` 只有 **6** 条，
而案卷机是 **1,805** 条 —— 这是后面所有数字跑偏的根源。

## 两次翻车

1. `rsync -e "sshpass -e ssh -o ..."` → `Permission denied, please try again`（rsync 退出码 12）。
   正确拼法：`sshpass -p "$PASS" rsync -az -e "ssh -o StrictHostKeyChecking=no -o PubkeyAuthentication=no"`。
2. 把 `SSHOPT="-o StrictHostKeyChecking=no ..."` 直接展开成 rsync 参数 →
   `rsync: [sender] link_stat "/root/.hermes/arsenal/StrictHostKeyChecking=no" failed`：
   rsync 把每个词当源文件。`-e` 里只放 ssh 命令本身。

## 部署脚本与守卫

`scripts/deploy-hermes-parity.sh`（仓库 `scripts/` 下）第一版带 `--restart`，直接调用
`systemctl restart hermes-gateway.service`。结果**在网关进程里被整体拦下**：

```
Blocked: command or referenced script cannot restart, stop, or uninstall the gateway
from inside the gateway process. The gateway would kill this command before it could
complete (SIGTERM propagates to child processes).
```

连带 `--dry-run` 也跑不了（守卫扫的是脚本内容，不是执行分支）。结论：部署脚本只做文件层；
重启交给远端 shell。SOUL/config 在建 prompt 时读盘，新会话本就会换血。

## 启用状态对齐（关键一步）

远端原始：`{"total": 2208, "enabled": 2202, "disabled": 6}` —— 2,202 张卡全算 enabled。
只替换 `config.yaml` 顶层 `skills:` 段（`scripts/hermes_config_sync.py`，自动 `.bak-<ts>`）：

```
OK disabled=1805 顶层键=6      # worker-b（保留它自己的 6 个顶层键）
OK disabled=1805 顶层键=28     # worker-c（28 个键一个没动）
```

重建后两台都是 `{"total": 2209, "enabled": 435, "disabled": 1774, "legacy": 1856}` —— 与案卷机同值。

## 收回远端独有产出（三轮）

活着的 bot 一边被同步一边在写库，推之前必须先拉：

| 轮次 | 来源 | 收回内容 |
|---|---|---|
| 1 | worker-b | `security/dual-stack-auth-bridge-pentest`（SKILL 4,945B + references 3,095B）|
| 2 | worker-c | `security-ops/selfhosted-auth-surface-triage`（5,868B + 2,585B）、`api-contract-mining/references/live-crypto-object-oracle.md`(7,420B)、`security/hardened-login-surface-pentest/references/otp-admin-gate-rate-limits.md`(5,972B) |
| 3 | worker-b | `security/spa-auth-gate-bypass`（含 `references/dual-stack-php-laravel-case.md`）|

做法：`comm -13 本地清单 远端清单` → `rsync --files-from=/tmp/only_remote.txt` 拉回，然后再推。
**不用 `--delete`**，否则远端私有件会被抹。

## 验收口径与实测值

```
SOUL md5   : eab9501b524f24cc7d1777abf919971f   （三机同值）
卡数       : 2209 / 2209 / 2209
文件数     : 12,876 / 12,876 / 12,876          （同套排除：__pycache__ *.pyc *.pkl .curator_backups .curator_ledger.jsonl）
rsync -n -c: 0 行差异；comm 双向 0/0
arsenal    : total 2209 / enabled 435 / disabled 1774 / legacy 1856 / terms 343,970
检索烟测   : skill_find.py "Laravel 老 PHP 双栈认证 ckey" --phase auth → 12 hits，TOP1 新收回的卡 score=1380.8
```

不带排除时会出现 12,878 vs 12,873 这种假差异（缓存/备份/`.usage.json`/`query.log`），汇报要点明。

## 命令速查

```bash
export FLEET_PASS='***'
bash scripts/deploy-hermes-parity.sh --pull <IP1> <IP2>
bash scripts/deploy-hermes-parity.sh --dry-run <IP>          # 只看差异
bash scripts/deploy-hermes-parity.sh --hosts /root/hosts.txt # 批量
bash scripts/deploy-hermes-parity.sh --key ~/.ssh/id_ed25519 <IP>
```

没有 SSH 通道的机器：`git pull && bash scripts/sync-hermes-skills.sh --prune && python3 ~/.hermes/arsenal/arsenal_build.py`
（拿到的是**脱敏版**，真实口令/自有 IP 不在仓库里）。

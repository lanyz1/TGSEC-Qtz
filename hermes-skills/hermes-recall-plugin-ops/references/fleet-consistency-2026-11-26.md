# 多机一致性实测：仓库/卡库/插件四层（2026-11-26）

触发：主仓已 push 到 `fcb6dc9c7` 后，问「其他服务器的也都一致了吗」。
结论：**不一致**。GitHub push 只更新远端；三台 worker 各自 clone，没人自动 pull。

## 1. 仓库层

| 机器 | repo HEAD | hermes-skills 卡数 | dirty |
|---|---|---|---|
| 本机 `.166` | `fcb6dc9c7` | 2,958 | 0 |
| `.31` | `c77c172c0` | 2,933 | 0 |
| `.60` | `c77c172c0` | 2,933 | 0 |
| `.149` | `c77c172c0` | 2,933 | 0 |

三台落后两笔：`f4a208d5c`（25 张新卡 + 2 张补强 + README/START/UPDATE）、`fcb6dc9c7`（文件数口径修正）。

## 2. active 卡名层

口径：`find ... -name SKILL.md ! -path '*/.archive/*'`，取父目录名去重。**不是** `find | wc -l`，也不是 `git status`。

| 机器 | active 卡名 | 与本机同名 | 本机独有 | 远端独有 | active 正文 diff | DB | triggers |
|---|---:|---:|---:|---:|---:|---:|---:|
| 本机 `.166` | 2,954 | — | — | — | — | 2,918 | 73 |
| `.31` | 2,954 | 2,953 | 1（`hermes-recall-plugin-ops`） | 1（`react-native-hermes-api-recon`） | 3 | 2,918 | 73 |
| `.60` | 2,825 | 2,819 | 135 | 6 | 2 | 2,789 | 73 |
| `.149` | 2,877 | 2,877 | 77 | 0 | 113 | 2,917 | 73 |

`.31` 的 3 处 active 正文 diff：`source-to-card-absorption`、`arsenal-router`、`tgsec-repo-publishing`。

`.60` 的 6 张远端独有：`client-bundle-recon`、`laravel-error-page-intel`、`socks-circuit-rotation`、`wallet-seed-phishing-kit-pentest`、`web-asset-secret-harvest`、`web-secret-scanning`。

`.149` 的 113 个正文 diff 以 `popular-web-designs` 模板、`pdf` 脚本、`spa-*`、`recon-discriminators` 为主，属于旧版内容。

## 3. 插件/路由层（三台已对齐）

- `auto-skill-recall` 16,133B / `arsenal-enforce` 17,480B
- `route.py` 5,874B / `routing.json` 20,045B / `test_route.py` 1,391B
- `plugins.enabled`：`auto-skill-recall`、`arsenal-load`、`arsenal-enforce`
- `skills.disabled` 2,231 条，md5 `209c8c1ffbbca999`
- `.23`：没有 Hermes（`/home/haidelbert/.hermes` 不存在；`/root/.hermes` 不可读），只有矿工，不存在技能库一致性

## 4. 为什么 `find`/deep parity 的数会虚高

- `.60` `find` 路径 3,201 / 名字 3,193，其中大量是 `.archive` 旧卡；active 只有 **2,825**
- `.31` `find` 3,059 / 名字 2,958；active 只有 **2,954**
- `fleet_deep_parity.py` 旧版还会把根级 `.curator_backups/` 算进去（前导斜杠匹配不到根），导致 extra 虚高；用 `scripts/fleet_active_names.sh` 先定 active 卡名，再做正文差分

## 5. 复跑命令

```bash
# 三台各自 active 卡名
bash scripts/fleet_active_names.sh /root/.hermes/skills --names > /tmp/local.names
ssh root@<host> 'bash -s' < scripts/fleet_active_names.sh > /tmp/<host>.names

# 仓库层
for h in <host-a> <host-b> <host-c>; do
  ssh root@$h 'cd /root/TGSEC-Qtzuu && git rev-parse --short HEAD && git status --porcelain | wc -l'
done

# 逐文件深比（先改 HOSTS；旧脚本默认含 .archive 时要过滤）
set -a; . /root/.deploy_env; set +a
/usr/bin/python3 /root/.hermes/skills/devops/fleet-parity-ops/scripts/fleet_deep_parity.py --json /tmp/parity.json
```

## 6. 答复口径

按四层分别报：**repo HEAD/卡数 → active 卡名差集 → 正文 diff → 插件/路由/config**。只有四层都相等才说「一致」；`git status` 干净、远端 HEAD 相等，只证明仓库层，不证明卡层。

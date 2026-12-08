---
name: hermes-recall-plugin-ops
aliases: ["技能库不自动调用", "老是注入错卡", "插件漂移了怎么修", "该调的技能没调出来"]
description: Use when 技能库不自动调用、注入错卡或插件漂移。
---

# Hermes 自动召回插件运维（auto-skill-recall / arsenal-enforce）

适用：用户问「为什么不会自己调用本地知识库/技能库」；发现上下文里塞的是无关卡；多台 bot 行为不一致；插件改了不生效。

本卡只管**插件 hook 的行为、版本和生效状态**。跨机技能卡/仓库全量对齐走 `fleet-parity-ops`；单机索引/去重口径走 `skill-library-invocation-audit`。

## 〇、先判四件事，别先改代码

```bash
# 1) 这台有没有 Hermes
ls -d /root/.hermes /home/*/.hermes 2>/dev/null
ps -eo pid,lstart,args | grep -E 'hermes_cli.main|gateway run' | grep -v grep

# 2) 插件在不在、多大
ls -l /root/.hermes/plugins/*/__init__.py
md5sum /root/.hermes/plugins/auto-skill-recall/__init__.py \
       /root/.hermes/plugins/arsenal-enforce/__init__.py

# 3) hook 真返回什么（不是 doctor）
/usr/bin/python3 /root/.hermes/skills/<cat>/hermes-recall-plugin-ops/scripts/hook_matrix.py

# 4) 进程是不是旧代码
ps -o pid,lstart,args -p <gateway_pid>
stat -c '%y %s %n' /root/.hermes/plugins/auto-skill-recall/__init__.py
```

**`hermes plugins doctor <name>` 的 `1 hook(s)` 只证明注册成功，不证明注入内容。** 必须 importlib 直调 `on_pre_llm_call` 取 `out['context']`。

## 一、版本基线（2026-11-26 实测）

| 插件 | 旧版 | 新版 |
|---|---|---|
| `auto-skill-recall` | 11,221 B | **16,133 B** |
| `arsenal-enforce` | 15,600 B | **17,480 B** |
| `skill-gate` | 4,435 B | 状态看 config，不看文件 |

旧版不是「不注入」。FastAdmin 目标句返回 `8,941B`，`<skill-route primary="R2">` + 正文都在；它的问题是**裸 IPv4 被 FTS 数字带跑**：`查看这台.60` 返回 `4,339B` 的 `weblogic-proxy-cve-2026-21962`，连 route 标签都没有。

旧版另外两个已知坑：

- Hermes 把图片的 vision 描述拼在 `user_message` 前面，英文 `skills/scan/audit` 会把中文问题带跑（实测命中 `edgeone-clawscan`，score 1786，注入约 20KB）。
- `arsenal-enforce` 把 `probe181.py`、`fleet.py`、`img.jpg` 当域名，乱拦普通 `execute_code`。

## 二、三问回归矩阵（必须同时过）

| 查询 | 预期 |
|---|---|
| `目标是 FastAdmin 会员 H5 端，登录接口有验证码` | `8.9–9.2KB`，`<skill-route primary="R2">` + `自动加载正文`，`arsenal-router` 不出现 |
| `你现在查看这台.60` | `3,108B`，`host-implant-triage`，`weblogic` 零命中 |
| 图片前缀 + `为什么就是不会自己调用本地是知识库和技能库呢` | `7.3–7.4KB`，`R27` + `arsenal-router`，`edgeone` 零命中 |
| `.31 Jenkins 8080 打一下` | `6,304B`，`single-host-external-pentest` |

复跑脚本：`scripts/hook_matrix.py`。它按固定矩阵打印 `len` 和各标记的 True/False，有一项不符就 exit 1。

**坑：** `len(out)` 是 key 数量（1），不是字节数；`out[:120]` 会 `TypeError: unhashable type: 'slice'`。必须 `out['context']`。

## 三、路由规则：裸 IP 不能交给 FTS

新版 `auto-skill-recall` 在 FTS 前面加了一层 `_host_card()`：

```text
查看/检查/排查/看看/这台/本机/主机/服务器/机器 + IPv4  → host-implant-triage
打/渗透/测试/攻击/扫/入侵/拿shell/getshell/利用/漏洞/爆破/提权 + IPv4 → single-host-external-pentest
带 http(s):// 的 URL                                  → 不抢路由，交回原路由/FTS
```

裸 IP 单独出现且长度 <40 也按 `host-implant-triage` 处理。

元问题（`技能库/知识库/军械库/技能卡/skill_find/skill_view/装那么多`）强制走 `R27`，直接注入 `arsenal-router` 正文，不再等 FTS 700 分。

图片块先剥：`_strip_image()` 匹配 Hermes 的 `[The user sent an image~ ...]` 段；不剥就会把 OCR/vision 描述当检索词。

## 四、推送与自检

```bash
TS=$(date +%Y%m%d-%H%M%S)
cd /root/.hermes/plugins
for p in auto-skill-recall arsenal-enforce; do
  [ -d "$p" ] && cp -a "$p" "$p.bak-$TS"
done
tar czf /tmp/auto_plugins_patch.tgz -C /root/.hermes/plugins auto-skill-recall arsenal-enforce

# 解包后必须 import
/usr/bin/python3 - <<'PY'
import importlib.util
for name in ('auto-skill-recall','arsenal-enforce'):
    p='/root/.hermes/plugins/%s/__init__.py' % name
    s=importlib.util.spec_from_file_location('m_'+name.replace('-','_'),p)
    m=importlib.util.module_from_spec(s); s.loader.exec_module(m)
    print(name,'OK',len(open(p,'rb').read()))
PY
```

落地验收看两个数：`auto-skill-recall OK 16133` / `arsenal-enforce OK 17480`。备份目录留在各机 `/root/.hermes/plugins/*.bak-<TS>`。

把 tar 推到远端时，先 `scp` 到 `/tmp`，再远端 `tar xzf ... -C /root/.hermes/plugins`；不要用 `ssh 'cat > file'` 抢 stdin 覆盖已传好的包。

## 五、生效：无热重载，先看 active_agents

Hermes 插件只在进程启动时扫描加载，没有 `importlib.reload` / mtime 监听。改 `__init__.py` 后必须换进程。

- `active_agents=1`：先看有没有长回合在跑；能中断就重启，不能中断等它收尾，别在回合中间硬掐。
- system 级网关（`.31` / `.60`）：`systemctl restart hermes-gateway`。
- user 级网关（`.149`）：`XDG_RUNTIME_DIR=/run/user/0 systemctl --user restart hermes-gateway`。
- 本机 `.166`：`systemd-run --on-active=180 --unit=hermes-gw-reload-<ts> /usr/local/lib/hermes-agent/venv/bin/hermes gateway restart` 建 timer；`hermes gateway restart` 会等当前回合结束才换进程。
- 2026-11-26 02:49 实测：`.31` / `.60` 重启后 `active`、新 PID；`.149` 重启后 `active`。复核 `ps -o pid,lstart,args -p <pid>`，`lstart` 晚于插件 mtime 才算换到新代码。

## 六、多 bot 机群：先认 bot，再谈一致性

四台四个 bot，聊天窗口不同，跑的插件也不同：

| 机器 | bot id | 备注 |
|---|---|---|
| `.166` | `[BOT-ID]` | 主控 |
| `.31` | `[BOT-ID]` | worker |
| `.60` | `[BOT-ID]` | worker |
| `.149` | `[BOT-ID]` | worker，经 `.31` 两跳 |
| `.23` | — | 无 Hermes，只有矿工 |

`config.yaml` 里通常没有 token，token 在 `/root/.hermes/.env`；比对时只打印 `bot_id` + `sha256[:16]`，不打印原值。

`.149` 两跳：`sshpass -e ssh -J root@.31 root@.149` 实测 rc=5（同一口令喂 jump 和 target 不稳）。可用形态是先 ssh 到 `.31`，再由 `.31` 内层 `sshpass -p "$FLEET_PASS" ssh root@.149`，脚本 base64 化后 `base64 -d | bash`。

## 七、交付口径

汇报必须带：

1. 这台**有没有 Hermes**（没有就直说，不存在自动调用）。
2. 插件字节/md5：旧版还是新版。
3. hook 矩阵的真实 `len` + 标记（route/body/host/single/arsenal/weblogic）。
4. 文件是否已换、进程是否仍旧版、`active_agents` 多少。
5. 备份路径和 import 结果。

只报「已同步」不算交付；没有 hook 输出就是没验证。

## 八、Pitfalls

- `plugins doctor` 只看注册，不看内容。
- `len(out)` 当字节数会误判「注入为空」。
- `_body_fresh()` 有 30 分钟冷却；同一进程里同一张卡第二次调用会返回空，别据此判插件坏。
- `arsenal-enforce` 的域名判定必须过 TLD 白名单；`.py/.jpg/.md/.json/.zip` 不是域名。
- `execute_code` 只在代码含 `requests/socket/curl/nmap/sqlmap` 等攻击调用时才拦；纯 `print(1+1)` 不拦。
- `skill-gate` 在 `config.yaml` 里被 `disabled` 时就是没门禁；不要看目录存在就以为它在工作。
- 远端两跳的脚本不要三层引号硬拼；base64 + stdin 是稳定形态。

## 支持文件

- `references/2026-11-26-fleet-audit.md`：四机版本、hook 数字、备份/重启状态、两跳命令。
- `scripts/hook_matrix.py`：固定三问回归，直接跑，exit 0 才算过。

---

## 脚本清单

本卡自带 3 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `fleet_active_names.sh` | 只列 active 卡名（排除 .archive），用于多机卡名差集/一致性核查。 |
| `hook_matrix.py` | Run the auto-skill-recall hook against a fixed query matrix. |
| `phase_route_matrix.py` | Regression matrix for auto-skill-recall + phase_cards. |

```bash
cd /root/.hermes/skills/hermes-recall-plugin-ops/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

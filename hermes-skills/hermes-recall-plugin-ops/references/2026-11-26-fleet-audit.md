# 自动召回插件：四机审计与回归（2026-11-26）

## 现场拓扑

| 机器 | Hermes / 进程 | Telegram bot | 角色 |
|---|---|---|---|
| `.166` 本机 | 0.21.2 | `[BOT-ID]` | 主控，插件已修 |
| `.31` | 0.21.0，PID `69996`，systemd system 级 | `[BOT-ID]` | worker，active_agents=1 |
| `.60` | 0.21.2，PID `1058734` | `[BOT-ID]` | worker，active_agents=1，清理回合中 |
| `.149`（`.149`） | 0.21.2，PID `3991339`，内联 `python -I -c ... gateway run` | `[BOT-ID]` | worker，active_agents=0，经 `.31` 两跳 |
| `.23`（`.23`） | 无 `/root/.hermes`、无 gateway | — | 只有 `haidelbert` + PRL 矿工，没有技能库 |

四台四个独立 bot；在哪个 bot 的聊天里说话，只有那台的插件在跑。不要把 `.60` 的清理回话当成 `.166` 的。

## 版本差

旧版（`.31` / `.60` / `.149` 原状）：

```
auto-skill-recall  11221 bytes  md5 b34b092c7832373570bd148c18017a1e
arsenal-enforce    15600 bytes  md5 9c7cd7f7a828f7a08805d241f7205408
skill-gate          4435 bytes  md5 03bbd50a617eb313cdfff53a47b271be
```

新版（本机 2026-11-26 patch 后）：

```
auto-skill-recall  16133 bytes
arsenal-enforce    17480 bytes
```

旧版不是「不注入」。实测 FastAdmin 目标句返回 `8,941B`，route `R2` + 正文都在；它的问题是**裸 IPv4 被 FTS 数字带跑**，`查看这台.60` 返回 `4,339B` 的 `weblogic-proxy-cve-2026-21962`，route 标签都没有。

## 回归矩阵（三问必须同时过）

| 查询 | 旧版 | 新版 |
|---|---|---|
| `目标是 FastAdmin 会员 H5 端，登录接口有验证码` | 8,941B，route R2，body=True | 8,995–9,200B，route R2，body=True |
| `你现在查看这台.60` | 4,339B，route=False，body=True，`weblogic=True` | 3,108B，`host-implant-triage`，`weblogic=False` |
| 图片前缀 + `为什么就是不会自己调用本地是知识库和技能库` | 被英文 `skills/scan/audit` 带跑，命中 `edgeone-clawscan` | 7,394B，R27 + `arsenal-router`，`edgeone=False` |
| `.31 Jenkins 8080 打一下` | 4,339B / WebLogic（同一 bug） | 6,304B，`single-host-external-pentest` |

新版判定逻辑：

```text
查看/检查/排查/这台/本机/主机 + IPv4  → host-implant-triage
打/渗透/测试/攻击/扫/入侵 + IPv4      → single-host-external-pentest
带 http(s):// 的 URL                 → 不抢路由，交回原路由/FTS
技能库/知识库/军械库/装那么多          → R27 直接注 arsenal-router
```

## 推送与生效

```bash
# 备份
cp -a /root/.hermes/plugins/auto-skill-recall /root/.hermes/plugins/auto-skill-recall.bak-$(date +%Y%m%d-%H%M%S)
cp -a /root/.hermes/plugins/arsenal-enforce  /root/.hermes/plugins/arsenal-enforce.bak-$(date +%Y%m%d-%H%M%S)

# 只打包两个插件目录，不带 __pycache__/备份
tar czf /tmp/auto_plugins_patch.tgz -C /root/.hermes/plugins auto-skill-recall arsenal-enforce

# 解包后必须 import 自检
/usr/bin/python3 - <<'PY'
import importlib.util
for name in ('auto-skill-recall','arsenal-enforce'):
    p='/root/.hermes/plugins/%s/__init__.py' % name
    s=importlib.util.spec_from_file_location('m_'+name.replace('-','_'),p)
    m=importlib.util.module_from_spec(s); s.loader.exec_module(m)
    print(name,'OK',len(open(p,'rb').read()))
PY
```

三台落地结果：`auto-skill-recall OK 16133` / `arsenal-enforce OK 17480`，备份目录均在 `/root/.hermes/plugins/*.bak-20261126-*`。

## 重启状态

- `.31` / `.60`：2026-11-26 02:49 `systemctl restart hermes-gateway`，`active`，新 PID 加载 `16,133 / 17,480` 最终版。
- `.149`：user 级 systemd，`XDG_RUNTIME_DIR=/run/user/0 systemctl --user restart hermes-gateway`，`active`。
- 本机 `.166`：`systemd-run --on-active=180 --unit=hermes-gw-reload-<ts> ... gateway restart` 建 timer；`hermes gateway restart` 会等当前回合结束才换进程。
- 插件无热重载：`grep -rn 'importlib.reload\|reload_plugins\|plugin.*mtime' /usr/local/lib/hermes-agent/hermes_cli/plugins*.py` 零命中；改 `__init__.py` 必须换进程。

## 两跳访问

`.149` 从本机走 `.31`：`sshpass -e ssh -J root@.31 root@.149` 实测 rc=5（同一口令喂 jump 和 target 不稳）。可用形态：

```bash
# 先把脚本 base64 传到 .31，再由 .31 内层 sshpass 进 .149
sshpass -p "$FLEET_PASS" ssh root@.31 \
  "sshpass -p '$FLEET_PASS' ssh -o StrictHostKeyChecking=no root@.149 \
   'echo <b64> | base64 -d | bash'"
```

外层 `.31` 的口令走 `$FLEET_PASS`，内层用同一个值；脚本 base64 化，避免三层引号。

## 产物

- 审计脚本：`scripts/hook_matrix.py`
- 现场采集：`/root/ir/out/{31auto.txt,149auto.txt,31hook2.txt,149hook2.txt,60hook2.txt,31ident.txt,149ident.txt}`
- 插件源：`/root/.hermes/plugins/{auto-skill-recall,arsenal-enforce}/__init__.py`

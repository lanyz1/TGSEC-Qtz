# 多 profile 主机的默认网关同步 — 2026-11-26 现场

## 拓扑

- 目标：`154.219.127.87`，Ubuntu + Hermes v0.21.0。
- 默认 `/root/.hermes` 对应 `hermes-gateway.service`，bot 为 `aaaobb_bot`（小晴晴）。
- 同机另发现 5 个独立 profile：`aaoio`、`hhsssaw`、`nnge12`、`qqqooa`、`xhassw`。每个 profile 有自己的 `skills/` 和 `hermes-gateway-<profile>` 网关，技能数约 3,016–3,188；默认只同步 `/root/.hermes`，这 5 个未动。
- 结论口径：**默认网关 digest 相同 ≠ 整机所有 profile 一致**。交付时必须写明范围。

## 接入

- 新密码只通过 `SSHPASS=... sshpass -e` 传，不落盘。
- 旧密码、`ubuntu/admin/lanyz/...` 全失败；不要继续猜用户名。
- 22 端口只对 `154.219.127.155` 放行；从 `.31`/`.60`/`.149`/`.23` 都 timeout。
- `root` + 新密码 `exit 0` 后立即做只读探测，不先写。

## 同步动作（可复现）

```bash
# 1) 只读探测；注意不要用 ssh -n，否则远端 python3 - 读到空 stdin
sshpass -e ssh root@<ip> 'bash -s' < probe.sh

# 2) 本地打 payload；排除备份和缓存
cd /root/.hermes
tar czf /root/ir/payload.tgz \
  --exclude='skills/.curator_backups' --exclude='skills/.hub' \
  --exclude='*/__pycache__' --exclude='*.pyc' \
  skills plugins/auto-skill-recall plugins/arsenal-enforce arsenal

# 3) 远端先备份、再解包；旧 skills 不删除，mv 成 skills.pre87-<ts>
# 4) disabled 列表必须一起同步（本机 2,231 项），否则 active 数对不上
/usr/bin/python3 /root/ir/apply_disabled.py \
  /root/.hermes/config.yaml /root/ir/disabled_local.json

# 5) arsenal 重建约 8 分钟，远端后台跑，不要卡前台 420s
nohup bash /root/ir/apply_rest.sh >/root/ir/apply_rest.out 2>&1 &
echo PID=$!
```

## 重启后的两个回填坑

1. **bundled 默认卡被自动种回**：实测多出 `research/rss-feeds`、`social-media/reddit-reading`。`tree_digest` 的 active 路径会多 4 条。处理：网关 restart 完成后，把多出的 bundled 目录 mv 到 `/root/backups/extra-bundled-<ts>/`；再跑 digest。
2. **productivity tests 被清掉**：`skills/productivity/{docx,powerpoint,xlsx}/tests/` 在重启后缺失，digest 少 4 个文件。处理：从 payload 重新解包这三个 tests 目录，**补完不要再重启**。

## 最终验收（本机与远端均通过）

```text
digest=00253c830022f6b389b77d7a028693cef532b6b8ee1092356ce3644bad6fce74
files=16100
active_skill_paths=2968
SKILL.md=3068
plugins: auto=788da24504d4674a arsenal=d8739b34463e5534
         route=b66c4bfa2c17abf3 routing=b235bc66c23531f6
         test_route=8649ec4e10e45f4b triggers=a3ae0002f44b6a25
config disabled=2231 md5=209c8c1ffbbca999
repo HEAD=1a28e2ade, clean, untracked=0, ignored=0
arsenal.db total=2927 enabled=727 disabled=2200
ASR 3108 host True webo False / AE_PRE None / AE_GATE None
skill_find "redis 未授权 6379" -> 12 hits, top=redis-attack score=1156.3
gateway active PID=3668007, Telegram polling connected
```

## 其他坑

- `ssh -n ... '/usr/bin/python3 -' < local.py` 返回 0 行：`-n` 把 stdin 指向 `/dev/null`。去掉 `-n`。
- 前台 `apply.sh` 被 420s 工具超时打断；远端 `nohup` + `echo PID` + `ps -p` 轮询，完成后单独重启。
- 远端私有 HTTPS 仓库不在新机重试凭据：本机 `git bundle create /root/ir/repo.bundle HEAD`，远端 `git fetch /root/ir/repo.bundle master`；验收 `git rev-parse --short HEAD` 与 `git diff --quiet`。
- 远端工作区有旧的 untracked `poc-db/nginx-rift/` 时，先 mv 到 `/root/backups/repo-nginx-rift-<ts>`，不要 `git clean -fdx` 直接删。
- 长输出不要靠聊天回显：远端写 `/root/ir/out/*.txt`，本机 `scp` 回来再解析。

# 四台 fleet + 仓库三层对齐实跑（2026-11-21）

对象：本机 `203.0.113.155` + `.31` + `.60`（`154.219.127.x`）+ `192.0.2.149`（HK，仅 22 开放）。
三层：① `~/.hermes/skills` 卡库 ② `arsenal.db` 索引 ③ `TGSEC-Qtzuu` 仓库 HEAD。

## 起点差多少

```
                cards(find)   arsenal.db   git HEAD
本机 .155          2978         2835       9c33024c(链尾)
.31                2929         2785       4a1ab2e8  (39 本地提交)
.60                2935         2765       50138924  (44 本地提交)
.45                2909         2765       c314df93  (3 本地提交)
```

三层全不一致。**且三台 git 与远端 `merge-base` 为空 —— 是三条无关历史，不是「落后几个 commit」。**

## 正确的执行顺序（顺序错了会丢东西）

```
1. 拉卡名清单（find 口径，四台）
2. 算差集 → 三台独有 55 张（.31 21 / .60 27 / .45 7）
3. 先拉：55 张 tar 回本机   ← 先拉后推，否则碾掉对方进化线
4. 本机 arsenal_build.py 重建 → 验证 5 组 skill_find 命中
5. 再推：本机 - 远端 的差集（70/70/76，第二轮 34/28/48 直到每台 3033）
6. 三台 arsenal_build.py 重建
7. 仓库层：只拉本机 unique 的 48 张 → commit → push
8. 三台捞未跟踪产物 → reset --hard origin/master → 恢复 .claude/skills
9. 插件/config 面：skill-gate 补齐 + disabled md5 对齐
```

## 拉/推的传输方式（比 scp 干净）

```python
# 拉：远端 tar 出来直接本地解
inner = "cd /root/.hermes/skills && tar czf - " + " ".join(shlex.quote(d) for d in dirs)
p1 = subprocess.Popen(cmd, stdout=PIPE); subprocess.run(["tar","xzf","-","-C",DEST], stdin=p1.stdout)

# 推：本地 tar 出去，远端 tar xzf -
inner = "mkdir -p /root/.hermes/skills && cd /root/.hermes/skills && tar xzf -"
# 两跳：外层 sshpass 到 jump，内层整串用 shlex.quote 当单参数压过去
outer = "sshpass -p %s ssh %s root@%s %s" % (shlex.quote(PW), " ".join(SSH), host, shlex.quote(inner))
```

`--exclude='__pycache__'` 在 tar 里要放**文件参数之前**。

## 两轮收敛的数字（供下次比对基线）

```
第 1 轮  推 70 / 70 / 76   →  .31 2999  .60 3005  .45 2985
第 2 轮  推 34 / 28 / 48   →  四台全 3033
四台卡名清单 md5 全同：c13fab36ee958bbc0fa92a96c7fd0bbf
四台索引全同：total 2883 / enabled 683 / disabled 2200 / legacy 1856
四台 disabled 内容 md5 全同：209c8c1ffbbca999（2231 条）
```

第二轮之所以还要推，是因为差集算的是「本机 3033 vs 远端」，而远端互相之间也缺对方的独有卡 —— **推完一轮必须重拉清单重算**，一次性按已/未差集推完是不可能的。

## 仓库层三段落地

```
432400232  sync: fleet 三台独有卡 48 张回流入库
           （55 张里 7 张没进仓：.archive 1 张 + .45 的 hermes 自身工具卡 6 张）
dbf4d538   add: poc-db/Nginx-Rift (CVE-2026-42530/42533) + campus-gpu-cluster-pivot-chain
9c33024c   rename: nju-jump → campus-gpu-cluster-pivot-chain（采 .45 脱敏版），同步索引
```

`.45` 的 `campus-gpu-cluster-pivot-chain.md` 比原名版**更脱敏**（标题去掉学校名、删掉 Source report 那行报告包路径）—— 从远端拉回的就直接采信，别用本机旧版反覆盖。改名的连带引用共 3 处：`domains/CASE-INDEX.md`（改）、`docs/playbooks/近期成功访问确认手法总册.md`（改）、`domains/0day-exploits/INGEST-*.md`（改）、`docs/updates/UPDATE-2026-10-12.md`（**是历史日志，保留原名不改**）。

## 三台重置到同一 HEAD

```bash
tar czf /root/.claude-skills-backup-$(date +%Y%m%d).tar.gz .claude/skills   # 756K / 83 md
git fetch origin
git reset --hard origin/master
tar xzf /root/.claude-skills-backup-*.tar.gz                              # 恢复第三条线
# → HEAD=9c33024c  dirty=0  hermes-skills SKILL.md=2923  (.claude/skills 83 md 保留)
```

`hermes-skills` 2923 而本机 `~/.hermes/skills` 3033 —— 差额是 `.archive/` 与 hermes 自身工具卡，仓库本来就不收，三层口径别混。

## 脚本清单（`/root/absorb2/`）

```
pull_fleet_cards.sh    四台卡名清单（find 口径，.45 走两跳）
fleet_diff.py          差集：缺本机的 / 远端独有 / 三台并集
mk_extra_dirs.py       独有卡 → 卡目录清单 json
pull_extra.py          拉（tar over ssh，含两跳）      ← 需 FLEET_PASS 走 os.environ
push_missing.py        推（同上，按 host_key 单台跑）
rebuild_fleet.sh       三台 arsenal_build.py（先 rm .new-wal）
cfg_fingerprint.py     四台 disabled 列表 md5 + plugins 集合
fix_fleet_git.py       分发 key + 改 remote（这步不够，还要 config）
fix_git_cfg.py         写 ~/.ssh/config 后 pull（这步才通）
git_diff2.py           跨无关历史按目录统计 A/D/M
reset_fleet_repo.py    备份 .claude/skills → reset --hard → 恢复
deploy_skillgate.py    插件 tar 分发 + config 文本补条目（两种缩进）
```

## 反面清单（每一步都踩过）

| 症状 | 真因 | 修 |
|---|---|---|
| `Permission denied, please try again.` | 手工解析 `/root/.deploy_env` | `set -a; . /root/.deploy_env; set +a` |
| `arsenal_build.py: command not found` | 双引号里 `$P` 被本机展开成空 | `shlex.quote` 传，或写死 `/usr/bin/python3` |
| `syntax error near unexpected token '('` | `echo "A(新增)=$(...)"` | 统计放 Python |
| `could not read Username for 'https://github.com'` | remote 是 HTTPS 无凭据 | 改 SSH remote |
| `Permission denied (publickey)` 但 key md5 一致 | 缺 `~/.ssh/config` 的 IdentityFile | 写 config + `IdentitiesOnly yes` |
| `Need to specify how to reconcile divergent branches` | 无关历史 | 先验 `A=0`，再 `reset --hard` |
| `warning: adding embedded git repository` | 目录里有 `.git` | `rm -rf <dir>/.git` 再 add |
| `gzip: stdin: unexpected end of file` | ssh 侧 `cat >` 抢 stdin 覆盖成 0 字节 | 远端命令里不要有 `cat >` |

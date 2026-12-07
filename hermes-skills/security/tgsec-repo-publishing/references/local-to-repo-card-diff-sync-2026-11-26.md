# 本机技能库 → 仓库差集同步（2026-11-26 实账）

用户说「把最新的推到仓库」时，`git status` 干净只说明仓库工作树没有未提交改动；本机 `~/.hermes/skills` 里可能还有一批卡根本不在 `hermes-skills/`。先做卡名差集，再决定推什么。

## 1. 卡名差集（不按路径）

仓库分类目录会变（本地 `security/foo`、仓库根 `foo` 是同一张卡），所以按父目录名比，不按相对路径比。

```bash
python3 - <<'PY'
import os, collections
LOC='/root/.hermes/skills'
REPO='/root/TGSEC-Qtzuu/hermes-skills'
def cards(root):
    d=collections.defaultdict(list)
    for dp,dn,fn in os.walk(root):
        if 'SKILL.md' in fn:
            d[os.path.basename(dp)].append(os.path.join(dp,'SKILL.md'))
    return d
loc,repo=cards(LOC),cards(REPO)
print('local_only',sorted(set(loc)-set(repo)))
print('repo_only',len(set(repo)-set(loc)))
for n in sorted(set(loc)&set(repo)):
    a=max(loc[n],key=os.path.getsize); b=max(repo[n],key=os.path.getsize)
    if os.path.getsize(a)!=os.path.getsize(b):
        print('size_diff',n,os.path.getsize(b),'->',os.path.getsize(a))
PY
```

- 先剔除 `.archive/`、`.curator_backups/`、`.disabled*` 这类非发布副本，剩下的 `local_only` 才是本批新卡。
- 同名多路径（例如 `security/95306...` 与 `monitoring/95306...`）只保留一个规范位置，不要往仓库塞重复卡。

2026-11-26 实测：本地 2,958 个卡名，仓库 2,933；**25 张 local-only + 2 张本地字节更大的补强**。这 25 张就是「最新的」主体，不是 `git status` 里的 0。

## 2. 新增整目录，补强只取 SKILL.md

- **新增卡**：整个卡目录复制（带 `references/`、`scripts/`、`templates/`），用 `rsync -a` 且不带 `--delete`。
- **补强卡**：只复制本地字节数更大的 `SKILL.md`，不要整目录覆盖。仓库侧 `references/` 可能已做 RFC5737 脱敏（`192.0.2.x` / `203.0.113.x`），本地同名卡里是真实 IP；整目录 rsync 会把脱敏反覆盖。

2026-11-26 实测：

- `95306-data-collection-ops`：本地 `SKILL.md` 是 `154.219.127.x`，仓库是 `192.0.2.x`。复制后 `git diff` 出现真实 IP，必须 `git checkout -- hermes-skills/monitoring/95306-data-collection-ops/SKILL.md` 回滚，这张卡本轮不推。
- `api-contract-mining`：`SKILL.md` 可以推（无真实 IP），但 `references/` 被整目录覆盖后把仓库脱敏页改回真实 IP；`git checkout -- .../references .../scripts .../templates` 回滚引用层，只保留 SKILL.md 增量。
- `arsenal-router`：只改 `SKILL.md`，把新增表格里的完整机群 IP 换成 `.155` / `.60` / `.149` / `.31` 标签。

## 3. 复制前清垃圾

本地卡目录里的 `SKILL.md.bak-*`、`*.bak-[0-9]*`、`__pycache__`、`.pytest_cache` 不进仓库。2026-11-26 `post-exp-ops-suite` 带了一个 `SKILL.md.bak-...`，`git add` 后必须：

```bash
git rm --cached 'hermes-skills/security/post-exp-ops-suite/SKILL.md.bak-*'
rm -f hermes-skills/security/post-exp-ops-suite/SKILL.md.bak-*
```

`git add` 后跑 `git diff --cached --name-only | grep -Ei '(\.bak|\.pyc|__pycache__|\.env$|\.key$|\.pem$)'`，有命中就处理。

## 4. 新卡先扫自有标识

新卡的 `SKILL.md`、`references/*.md`、`scripts/*.py` 都要扫，不只看主文件：

```bash
grep -rInE '154\.219\.[0-9]+\.[0-9]+|45\.192\.102\.[0-9]+|92\.205\.57\.[0-9]+|[0-9]{8,10}:[A-Za-z0-9_-]{30,}|(^|[^0-9])[0-9]{9,10}([^0-9]|$)' <新卡目录>
```

- 自有出口/机群 IP、bot id：换成 `.31` / `.60` / `.149` / `.166` 标签，或 `203.0.113.x` 示例。
- 目标方 IP/域名是案卷证据，保留。
- 2026-11-26 的 `hermes-recall-plugin-ops` 把 4 个 bot id 换成 `[BOT-ID]`，`hook_matrix.py` 的测试 IP 换成 `203.0.113.31/60`；`scripts` 里的真实 IP 同样要扫。

## 5. 对账口径

| 命令 | 含义 |
|---|---|
| `git status --porcelain -uall \| wc -l` | 变更条目（会折叠目录，不等于文件数） |
| `find hermes-skills -type f \| wc -l` | 本地文件数（含 `__pycache__`、`.hub/audit.log` 等 ignored） |
| `find hermes-skills -name SKILL.md \| wc -l` | 本地卡数 |
| `git ls-tree -r --name-only HEAD hermes-skills \| wc -l` | **tracked** 文件数 |
| `git ls-tree -r --name-only HEAD hermes-skills \| grep -c '/SKILL.md$'` | **tracked** 卡数 |

2026-11-26 终态：卡 2,958；本地 `find` 15,276 文件 / 199 MB；tracked 15,261 文件 / 146 MB。README/START 沿用本地 `find`+`du` 口径（与上一轮 15,157 / 196 MB 同口径），但要在 UPDATE 文档里写明 tracked 差额（15 个 ignored 文件 + 块开销），避免下一轮对不上。

## 6. 提交、过闸、自证

```bash
git add hermes-skills README.md START.md docs/updates/UPDATE-<date>.md
git diff --cached --name-only | wc -l          # 与预期文件数对上
git status --porcelain | grep -c '^??'         # 必须 0
python3 /root/tgsec-guard/scan_push.py /root/TGSEC-Qtzuu
git commit -m 'feat: 同步 N 张技能卡 + M 张补强（<卡数> 卡）'
git push origin master
git rev-parse --short HEAD
git ls-remote origin refs/heads/master
git status --porcelain | wc -l                 # 0
```

- `scan_push.py` 报 `[urlcred]` 软警告时逐行看；`http://user:pass@host`、`rtsp://admin:pass@...` 这类 PoC 占位放行，真实凭据点名才改。
- 内容级自证抽 3 张新卡 + README：`git cat-file -p HEAD:<path> | md5sum` 与工作区 `md5sum <path>` 全 `MATCH`。
- `pre-push 脱敏闸 OK` 是 push 时 hook 的输出，和 `scan_push.py` 的 `VERDICT: clear to push` 两条都要有。

## 本次结果

- 首提交 `f4a208d5c`：124 文件，+45,767 行（25 新卡 + 2 补强 + README/START/UPDATE）。
- 收尾提交 `fcb6dc9c7`：3 文件，修正文件数 15,277 → 15,276。
- `origin/master` = `fcb6dc9c724f559b47303246a86a4a0343929d5b`，dirty 0。

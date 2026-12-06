# 仓库 ↔ 本机 内容级对齐（2026-11-21 实账）

场景：主人问「（四台）也和仓库一致了吧？」。此时技能库四台已逐字节一致（树 `41cef951a237979e` / 15,761 文件），但**仓库是否跟上本机**没验过。

## 一、别用路径级 diff 下结论

首轮 `repo_path_diff.py`（本机 skills vs 仓 `hermes-skills`，相对路径直接比）输出：

```
仓库缺 741 文件（全在 security/ 下）
仓库多 543 文件（monitoring 183 / creative 99 / research 83 / autonomous-ai-agents 61）
内容不同 1212
```

看着像仓库严重落后。**全部是布局差**：本机把卡分类进 `security/<card>/`，仓库部分卡平铺在 `<card>/`；`repo 多` 的那批在 `hermes-skills/` 里根本不存在同名卡目录（分布在生成物 `.claude/.agents/.codex/skills`，未跟踪）。

正确口径 = 卡名键：`basename(SKILL.md 的父目录)`。首轮结果：

```
本地卡名 2923（含 .archive 重复）｜ 仓库 2919 ｜ 同名 2919
同名卡中内容完全一致 2903 ｜ 差异 16 ｜ 仅本地 4（全是 .archive 副本）
```

16 张差异拆开：13 张只差 IP（仓库 RFC5737）、1 张只差 AK 前缀（仓库 `[REDACTED]`）、2 张本地新写（`fleet-parity-ops` 26,280B vs 仓 13,958B；`arsenal-closure-ops` 13,555B vs 11,012B）。

## 二、整卡目录对比（含 references/scripts）

`card_dir_cmp.py`：同名卡比 `{卡内相对路径: sha256}`，按卡内文件集合的差异计数。

```
完全一致 2699 ｜ 有差异 220 ｜ 仅本地 0 ｜ 仅仓库 0
仓库缺 8 ｜ 仓库多 0 ｜ 内容不同 888
```

## 三、归一化判「真差异 vs 脱敏差异」

```python
PUB = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")

def norm(text):
    out = [l for l in text.splitlines()
           if not l.strip().startswith("<!-- archived from")
           and not l.strip().startswith("> 归档卡")]
    t = PUB.sub("IP", "\n".join(out))
    t = re.sub(r"AKIA\[REDACTED\]|AKIA[0-9A-Z]{16}", "AK", t)
    t = re.sub(r"ghp_\[REDACTED\]|ghp_[A-Za-z0-9]{30,}", "GHP", t)
    t = re.sub(r"sk-\[REDACTED\]|sk-[A-Za-z0-9]{24,}", "SK", t)
    t = re.sub(r"xoxb-\[REDACTED\]|xoxb-[0-9-]{10,}-[A-Za-z0-9-]{10,}", "XOXB", t)
    t = re.sub(r"\[REDACTED\]", "RED", t)
    for lit in DENY:            # .git/secret-denylist.txt 的 10 条
        t = t.replace(lit, "RED")
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n{2,}", "\n", t)   # ← 漏这行会剩 30 张「只差空行」的假差异
    return t.strip()
```

收敛过程：`313 张差异 → 190 纯脱敏 / 30 真实 → 二轮补 18 卡 283 文件 → 0`。

## 四、回流合并：保留仓库 banner

```python
rl = open(repo_path).read().splitlines(keepends=True)
ll = open(local_path).read().splitlines(keepends=True)
top  = [l for l in rl[:3] if l.startswith("<!-- archived from")]
note = [l for l in rl if l.lstrip().startswith("> 归档卡")]
body = [scrub(l) for l in ll]
dash = [i for i, l in enumerate(body) if l.strip() == "---"]
idx = dash[1] + 1                       # frontmatter 第二个 --- 之后插 note
out = top + ["\n"] + body[:idx] + ["\n"] + note + ["\n"] + body[idx:]
```

IP 映射要**同 IP 同映射**，否则文件内自相矛盾：

```python
def repl(m):
    ip = m.group(0)
    if PRIV.match(ip):          # 10./192.168./127./169.254./三个文档段 原样
        return ip
    h = int(hashlib.md5(ip.encode()).hexdigest()[:4], 16)
    return ("192.0.2.", "198.51.100.", "203.0.113.")[h % 3] + ip.split(".")[-1]
```

## 五、第二轮：残留卡是「本机同名双目录」造成的

二轮复检剩 18 张，其中 `api-contract-mining` 仓库缺 24 个 references。根因：**本机有两个同名卡目录** `skills/api-contract-mining`（平铺）与 `skills/security/api-contract-mining`（分类），首轮取到分类那份，而仓库是平铺那份。

修法：按 `os.path.relpath(repo_card_dir, REPO)` 去本机找**同 relpath** 的卡目录，找不到再用同名目录里文件最多的那个。

## 六、推前闸：`pre-push` + denylist

```
BLOCK 明文字面量回潮: <前缀>*** 命中 4 文件
hermes-skills/security/whitelabel-gambling-pentest/references/legacy/crypto-mev-platform-pentest.md
...
== 推送被拦：先脱敏 ==
```

- 全树替换后 15 文件 23 处（含 `ip-ban-bypass/scripts/mjump.py` 4 处跳板口令、`online-credential-stuffing/references/cn-admin-panel-wordlist.md`）
- 复跑 hook：`pre-push 脱敏闸 OK`
- `--amend` 并入同一 commit → push → `git ls-remote` 对上

## 七、四机仓库侧收口

```bash
cd /root/TGSEC-Qtzuu && git fetch origin -q && git merge --ff-only origin/master -q \
  || git reset --hard origin/master -q
echo "HEAD=$(git rev-parse --short HEAD) DIRTY=$(git status --porcelain | wc -l) FILES=$(git ls-files | wc -l)"
```

三台输出 `HEAD=7c2c6d4f7 BRANCH=master DIRTY=0 FILES=45423`，本机同 45,423 tracked。

## 八、跑动漂移：库里文件会在你操作期间变

四台刚对齐完（`bc4e8572e912f033` / 15,759），做完仓库回流再跑终检变成 `15761 / 41cef951a237979e` —— 本机 `devops/fleet-parity-ops` 多了 `references/deep-manifest-parity.md` + `scripts/fleet_deep_parity.py`，且 `SKILL.md` 被改写（curator 在跑）。

处置：per-file sha256 差集定位（不猜），只推那 1~3 个文件，再复检四台树哈希；`FILES` 数、树哈希、卡数、arsenal 行数四项一起报。

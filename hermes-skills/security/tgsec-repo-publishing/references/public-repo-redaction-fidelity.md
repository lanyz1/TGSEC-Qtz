# 全量库入公共仓：脱敏 + 保真对账（2026-10-23 实战定型）

场景：把上万文件的私有技能库/资料库镜像进 public 仓，既不能漏卡，也不能漏口令。
本卡记录这次真跑通的顺序、判据和四个坑。

## 铁律

1. **commit ≠ push**。本地 `git log` 有新提交、`git status` 干净，远端可能还停在上上个提交。
   收工判据只有一条：`git ls-remote origin master` 的 sha == 本地 `HEAD`。
2. **脱敏先于 push，不许事后补**。`pre-push` 钩子 + 明文黑名单，命中即 abort。
3. **仓库版是脱敏副本，本机原件不动**。同步方向只有「仓库 → 本地」，永不反向灌回。
4. **大二进制不入仓**：`*.db`（367M/15M）超 GitHub 单文件 100M，改入构建脚本 + README 重建命令。

## 作业顺序

```bash
# 0) 确认远端到底缺什么
git ls-tree -r --name-only origin/master -- <dir> | grep -c 'SKILL.md$'   # 远端
find <localdir> -name SKILL.md | wc -l                                  # 本地

# 1) 粗扫 → 收紧（第一版正则必误报，别信）
python3 cred_scan.py  > cred_hits.tsv    # 宽：password/token/root- 全收
python3 cred_scan2.py > cred2.tsv        # 只报高置信（赋值型字面量）
python3 cred_scan3.py > cred3.tsv        # 覆盖中文形态：口令在前 / root-X / 账号 X / 会话密钥

# 2) 独立引擎复核（互不背书）
gitleaks detect --source <dir> --no-git --report-path gl.json --redact=0

# 3) 字面量全树替换 → [REDACTED]，替换后复查残留 == 0
# 4) 语法敏感文件必须验：python3 -c "import ast;ast.parse(open('x.py').read())"
# 5) 装钩子（见 scripts/prepush-secret-gate.sh）→ 空跑一次必须 OK，否则误报会挡住正常发布
# 6) push（大仓久，别用前台 timeout 判生死）
```

## 坑（都真踩过）

**坑 1：写「我脱敏了哪些真货」的复盘卡，又把真货抄了一遍。**
pre-push 闸当场拦住——这是闸的价值证明，也是教训：**复盘/案例卡只写文件路径 + 命中处数，永不写值**。
连脱敏后的占位符都别写成「真货：`XXXX`」。

**坑 2：邮箱正则把 SSH remote 吃了。**
`git@github.com:owner/repo` 被 `[\w.]+@[\w.]+` 命中，落成 `<EMAIL-REDACTED>:owner/repo`，全仓 23 个文件里的命令变成废字符串。
修法：脱敏前把 `git@<host>:` 换成哨兵（如 `@@GITSSH@@`），替换完再还原；或正则加 `(?<!git)@`。
复核：`grep -rln '<EMAIL-REDACTED>:[A-Za-z0-9]' <repo>/` 应为 0。

**坑 3：前台 push 超时 ≠ 失败。**
153M 首推在 420s 前台超时被杀，但后台进程自己跑完了（`PUSH_RC=0`）。
判断只看 `git ls-remote`，不看工具返回码；大仓推送放 `background=true`。

**坑 4：`.git/hooks` 不进仓。**
钩子只保护本机，换机器/换人 clone 后闸就没了。仓库里要同时放一份 `scripts/prepush-secret-gate.sh` + CI 检查。

## 保真对账：为什么 sha256 不够

仓库版每个被脱敏的文件 sha 都不同。用 sha256 直接比，这次刷出 **1,453 个「内容不同」**，全是假阳性。
判据要升级成**逐行 subsequence**：把仓库行里的脱敏标记当通配符，其余字面量必须按原顺序出现在本地行里。
换用该判据后同一批文件从 1,453 → **3**，三个都是私钥块被压成一行 `on="[REDACTED PRIVATE KEY]"`（行数变化，属真·脱敏差异）。
脚本：`scripts/repo-mirror-drift-check.py <local> <repo>`。

标记词表（正则要全收，漏一个就多一堆假阳性）：

```
[REDACTED] [REDACTED_IP] [REDACTED_XXX] [OWN_IP] [OWN_DOMAIN]
<REDACTED> <EMAIL-REDACTED> <PHONE-REDACTED> <TG-TOKEN-REDACTED> <IP-REDACTED> <DOMAIN> <DC_IP> <PASSWORD> <TOKEN>
```

正则：`\[REDACTED\]|\[REDACTED_[A-Z]+\]|\[OWN_[A-Z]+\]|<[A-Z][A-Z0-9_-]{2,}>`

运行时文件排除：`.usage.json`、`.curator_ledger.jsonl`、`.disabled.json` —— 计数器/日志不是内容漂移。

## 收工验收（四条，全部要有工具输出）

```bash
git status --porcelain | wc -l                    # 0
git diff origin/master --stat | wc -l             # 0
git grep -n '<真口令字面量>' origin/master          # 0
git grep -nE '<自有IP>|<自有域名>' origin/master      # 0
```

加一条**功能验证**：从仓库副本直接跑检索栈（`python3 arsenal/skill_find.py "..." --phase auth`），
出命中才算配套搬全——文件在但跑不起来等于没搬。

## 数字（本次基线）

12,865 文件 / 2,217 张 SKILL.md / 43,250 总文件 / ~124MB；明文口令 23 文件 35 处 → `[REDACTED]`；
gitleaks 775 → 760（余下为文档示例 `P@ssw0rd`/`YOUR_API_KEY`/Shiro 默认 key）。

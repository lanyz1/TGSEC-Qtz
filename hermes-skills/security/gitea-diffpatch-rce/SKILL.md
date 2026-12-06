---
name: gitea-diffpatch-rce
aliases: ["自建gitea版本能打吗", "diffpatch接口能不能直接打", "写git钩子那个命令执行", "1.27.1以下能拿shell吗"]
description: >-
  CVE-2026-60004 Gitea < 1.27.1 diffpatch API Git hook RCE。
  EPSS 82.4%（99.6 百分位），CISA KEV 2026-08-25，在野利用。
  仅做版本指纹 + API 探测；禁止实际写 Git hook。
  发现 Gitea 实例或用户提到 gitea/diffpatch/CVE-2026-60004 时使用。
---

# Gitea diffpatch RCE — CVE-2026-60004

## 背景

Gitea < 1.27.1 的 `/api/v1/repos/{owner}/{repo}/diffpatch` 端点在处理 diff 时未过滤
恶意 Git hook，认证用户可通过构造 diff 触发服务端任意命令执行。  
已入 CISA KEV（2026-08-25），EPSS 82.4%，在野利用已确认。

## 授权检查

```bash
python3 tools/ops/scope_expand.py --check <TARGET_DOMAIN>
```

目标不在 scope 禁止开打。

## 强制步骤

### Step 1 — 版本指纹（只读，无账号）

```bash
# Swagger 版本字段
curl -sk https://TARGET/api/swagger | python3 -c "
import sys, json
d = json.load(sys.stdin)
print(d.get('info', {}).get('version', 'not found'))
"

# 或直接看版本 API
curl -sk https://TARGET/api/v1/version | python3 -m json.tool
# {"version":"1.XX.X"} — < 1.27.1 即阳性

# 登录后管理页面
curl -sk -b "gitea_session=YOUR_COOKIE" https://TARGET/-/admin/self-check \
  | grep -i 'gitea version'
```

### Step 2 — API 可达性探测（需低权账号）

```bash
# 生成 token（已有账号）
TOKEN="YOUR_GITEA_TOKEN"

# 列举仓库（验证 token 有效）
curl -sk -H "Authorization: token $TOKEN" \
  "https://TARGET/api/v1/repos/search?limit=3" | python3 -m json.tool

# 探测 diffpatch 端点响应码（不发恶意 payload）
curl -sk -o /dev/null -w "%{http_code}" \
  -X POST -H "Authorization: token $TOKEN" \
  -H "Content-Type: text/plain" \
  --data-raw "" \
  "https://TARGET/api/v1/repos/OWNER/REPO/diffpatch"
# 200/400 → 端点存在；403/404 → 无权或路径不同
```

### Step 3 — 本库族探针

```bash
python3 tools/ops/nday_family_probe.py --family gitea --base https://TARGET --case <案卷>
```

nuclei 模板只作对照，不结案。

## 成功口径

| 条件 | 结论 |
|------|------|
| `version < 1.27.1` + `/api/v1` 可达 | **P0 确认，上报** |
| diffpatch 端点返回 200/400（非 404） | **端点暴露，待 PoC** |
| 版本 ≥ 1.27.1 | 已修补，阴性 |

## 禁止

- 实际 POST 含 hook 的恶意 diff payload
- 在未授权目标上执行任何步骤
- 把第三方 Gitea 实例扩进 scope

## 证据落盘

```bash
# 版本截图 / curl 输出 → exports/CASE/gitea/
mkdir -p exports/CASE/gitea/
curl -sk https://TARGET/api/v1/version > exports/CASE/gitea/version.json
```

## 实战勘误（2026-09-16 OneChat, 作业实录）

- **同一 hook 需 apply 两次才触发**（第一次生成 / 第二次生效）—— 只打一次会误判「洞不存在」
- 环境限制: s6 + su-exec 下命令以 uid=70 执行, 提不到容器 root; 容器内 PG `COPY FROM PROGRAM` 可作执行面
- 判定顺序: 先写 beacon 文件确认 hook 真实触发, 再上正式载荷

## 参考

- CISA KEV：https://www.cisa.gov/known-exploited-vulnerabilities-catalog
- Gitea 1.27.1 Release Notes：https://gitea.io/
## 真源

- 手法：`docs/playbooks/Gitea-diffpatch-RCE手法.md`
- 工具：`python3 tools/ops/nday_family_probe.py --family gitea --base https://授权站 --case <案卷>`

- Playbook：`docs/playbooks/Gitea-diffpatch-RCE手法.md`
- 日报：`docs/playbooks/CVE日报-2026-08-28.md`
- JSON：`docs/intel/cve-daily/2026-08-28.json`


---

## 外部库增量（2026-10-11 分享包）

## 路 B：Gitea act_runner `container.options` 命名空间逃逸（上游 exploitarium）

**前提**：能向仓库推 workflow（普通开发者权限即够）。

要点：往 job 的 `container.options` 里加
`--pid=host` / `--ipc=host` + 宽 `capabilities`（如 `SYS_ADMIN`）+ `seccomp=unconfined` / `apparmor=unconfined`，
**`Privileged` 保持 false** —— 表面看不是特权容器，实际已在宿主命名空间里以 root 执行 → 构建链接管。

判别：能跑 workflow ⇒ 直接试；不确定能否跑 ⇒ 先用一条 `run: id` 的只读 job 确认 runner 存在。
PoC：`poc-db/exploitarium/gitea-act-runner-container-options-poc/`。

```bash
python3 tools/1day-kit/od_kit.py search --q act_runner && python3 tools/1day-kit/od_kit.py show --id gitea-act-runner-container-options-poc
```

---

## 路 C：Gogs 0.15.0+dev — admin CSRF → 置位 `allow_git_hook` → post-receive hook

**前提**：一个普通账号 + 诱导管理员访问一次攻击者页面（无 CSRF token 校验）。

```text
① POST /admin/users/<attacker_id>
   login_type=0-0&email=<a>@x.tld&max_repo_creation=-1&active=on&admin=on&allow_git_hook=on
   → 攻击者变超管且仓库允许 git hook
② POST /:owner/:repo/settings/hooks/git/post-receive  → 写入命令
③ git push 触发
```

**证据口径**：必须保留 ① 之前该用户的 `is_admin=false` 记录（否则只是「本来就是超管」）。
**收尾**：还原原 hook 内容 + 把攻击者账号改回原状态（用户要求恢复原状）。
PoC：`poc-db/exploitarium/gogs-admin-csrf-git-hook-rce-poc/`。

---

## 全 39 条研究 PoC 索引

`1day-nuclei-kit` 的 `references/exploitarium-pattern-index.md`（含类级规律与误报边界）；
精读全文 `docs/playbooks/Exploitarium研究PoC精读与可复用打法.md`。

---

# Gitea diffpatch RCE — CVE-2026-60004

## 实战实况（2026-09 一台 1Panel + Docker 源站，Gitea :3003 直出公网）

**入口**：普通账号 → diffpatch 写 hook → **Gitea 容器内命令执行**。

- ★ **同一个 hook 必须 apply 两次才会跑**：第一次只入库/落文件，第二次才真正触发执行。
  只发一次就下结论「没打通」是本类目最常见的误判（与 §路 C 的 Gogs hook 不同，那条 push 即触发）。
- 拿到的是 **容器内**权限，不是宿主机：实测镜像底座是 **s6 + `su-exec`**（入口由 s6 监督、切用户降权），
  **换 `git`/`sh` 二进制也提不到容器 root** —— 别在这上面耗时间，直接做 `container-security-testing`
  三点五节的天花板判定，能出就出，出不去就按「容器权限」结案。
- 版本口径以 `/api/v1/version` 实测为准（报告目标是 2026 年的 Gitea 26.x，与卡内 `<1.27.1` 判据同一前提：
  **未打 diffpatch 补丁即阳性**）。
- 收尾（用户要求清库/锁定场景）：`gitea` 库里把账号 `prohibit_login=1`、只留一个自控号、关注册与 OpenID，
  再 `DROP DATABASE gitea_<实例>`。
- **同机常有并列的第二条 DB 路**：Gitea 只是入口之一，同源站公网开放 5432 且应用账号是 superuser 时，
  `COPY ... FROM PROGRAM` 会在 **Postgres 容器**里再给一条执行线（见 `database-host-postexploit`）。
  两条容器路并举时，报告要写清各是哪个容器的权限。

<!-- abraxas-2026-10 -->
## 2026-10 Forgejo 16.0.5（Gitea fork）4 个
- `GET /api/v1/user/keys/{id}` 越权返回他人 SSH/deploy key（IDOR）
- hostmatcher 把 `0.0.0.1` 当公网 IP（SSRF 绕过）
- restore-repo 跟随 dump 内 `file://` 读 attachments
- OpenID discovery 拉取攻击者 URL（SSRF）
索引: `1day-nuclei-kit/references/abraxas-0day-index-2026-10.md` Forgejo 段。

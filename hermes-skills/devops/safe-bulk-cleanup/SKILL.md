---
name: safe-bulk-cleanup
description: Use when purging unused files, freeing disk space, or shrinking a bloated git repo.
---

# Safe Bulk Cleanup — housekeeping / campaign decommissioning

Triggers:「清理掉所有没有用的」「能删除的 用不到的都删除」「停止所有任务」「先清理磁盘」「换新目标」, disk-full panics, retiring old target workspaces after a campaign.

Goal: maximum space reclaimed, ZERO collateral damage. A wrong `rm` can kill live ops, another agent's work, or the only copy of campaign loot — and it is irreversible.

## Iron rules
1. **Provenance before deleting shared/unknown dirs.** Fresh mtime (written today) = least likely to be "unused". Identify who created it and whether anything still references/uses it first.
2. **Archive before delete.** Copy small high-value files (reports, creds, notes, cookies, small scripts — ≤256K, non-binary) into an archive dir. Bulk (captchas, dumps, logs, node_modules) doesn't need archiving.
3. **Two-phase execution, never one-shot.** Phase A = archive-only; spot-verify key files exist; Phase B = delete behind an assertion gate.
4. **Manifest everything** → `deep-cleanup-manifest-<date>.md` (paths, sizes, freed total, errors). Doubles as the user's receipt.
5. **Verify after:** `df -h /` before/after; services still alive; cleared dirs gone; keep-list intact.
6. **Keep-list discipline.** Never delete: toolchains (go/, jadx), dictionaries (SecLists, rockyou), venvs, knowledge bases, skill-source repos, DB snapshots, anything with an open file handle. Borderline small item? Keep it and disclose.
7. **Shared-host scope is explicit — default own cases only; an explicit whole-root order overrides it.** If the owner has seen the per-case inventory and says 「全部都清」/「整个 /root/cases 全删」, that covers other operators' case dirs too. Confirm the exact path and irreversible consequence **once**, then execute the whole path. Do not silently downgrade it to "only ours", and do not re-ask after confirmation. Conversely, 「清一下没用的」 without a path is **not** authorization to cross into other tenants' cases.


## 目标材料下线(换目标 / 「删除干净 这些都不需要」)

换目标后老板常紧接一句「删除干净 这些都不需要」。默认范围 = **他刚点名的那一批**,不是全部历史目标: 没说到的旧案卷先留着并如实报「未点名未动」,他补一句再删(实录: 先删新目标,老板下一轮才补「gov.mn 这个也要删除」)。

目标材料不只在案卷目录里——完整清扫清单与有界校验法见 `references/target-decommission-sweep.md`(案卷/eng 工作目录/隔离区/tmp 碎屑/工具会话目录/临时解包二进制)。核心纪律: 显式路径逐个 rm、不动知识库与词典、删后做**有界**残留 grep(全 /root 递归会 180s 超时)。

## 全文导航（已拆分）

主卡保留前 1 节；其余 6 节在 `references/full.md`：

- Workflow
- Git repo bloat — the one case where deleting frees NOTHING
- Delivery + follow-through
- Aggressive defaults (user:「清理干净 没有用的」/ 清盘默认激进)
- Pitfalls (all observed in the field)
- Files

加载：`skill_view(name='safe-bulk-cleanup', file_path='references/full.md')`

> 全文较大（35833 字符），已分 4 片：`references/parts/index.md`（每片约 12KB）。整包仍可读 `references/full.md`。

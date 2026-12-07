---
name: invite-graph-escalation
aliases: ["邀请码能换更高权限", "邀请码对应会员编号", "顺着邀请关系往上提权"]
description: Use when invite codes map to member ids. 触发词：邀请码和用户编号有对应关系、拿邀请码换更高权限账号、邀请关系提权。
version: 1.0.0
license: MIT
platforms: [linux]
tags: [codes]
---

# 邀请码图谱提权

## 何时用
- 会员制/白标平台注册要 `promotionCode`/`invite`，接口有 `parentInfo`/`teamInfo` 返回上级手机号、真名、邀请码。
- `teamSubordinate`/`member/subordinate` 只回 id + 掩码手机，但 id 是完整数字。
- 目标另有代理后台（RuoYi 等），会员 token 打不进去。

## 先建加密客户端（否则全是 403）
- 这类 App 的 POST body 是 AES-ECB 加密 + `encrypt-key` 头（RSA 加密的随机 key）；响应由服务端另发 key，前端 bundle 里常硬编码 RSA 私钥。
- **plain JSON POST 会返回 403「没有访问权限」而不是参数错误**；看到 403 先检查是否漏了加密层，不要当成权限问题。
- 用前端私钥解 `encrypt-key` 再 AES 解 body；封装 `call(path, body, token)`，后续所有请求走它。
- 图形验证码用 ddddocr 识别 `/login/getCode` 返回的 base64 图。

## 步骤
1. 取 2–3 组已知 `(memberId, inviteCode)`：`parentInfo`/`teamInfo`/`memberInfo` 都会带。
2. 求差：`offset = inviteCode - memberId`。多组同 offset 即线性关系；**低 id 段和高 id 段可能差 1，两边各取一组验证**。
3. 目标 id 的邀请码 = `target_id + offset`。
4. 注册挂靠：新手机号 + 图形验证码，body 带 `promotionCode=<derived>`、`invite=<derived>`；成功后登录。
5. `parentInfo` 返回上级的 `id/username(手机号)/realName/inviteCode` —— 这一步就是去掩码。
6. 沿父链继续：每个新号只能看直属上级；要拿更上层就再注册到更上层 id。顶层账号的手机号/真名就此到手。
7. 对映射出的高层手机号喷默认口令，`123456` 优先；命中就存 token。
8. 读 `memberInfo` 的 `memberType`/`agentGrade`/`parentId` 判定角色；`memberType=1`+`agentGrade=0` 通常是会员侧最高，但**不是后台管理员**。

## Pitfalls
- **会员 token ≠ 后台 admin。** 代理后台的 `sys_user` 是独立表；`memberType=1/agentGrade=0` 的 token 打 `/agent/*` 或会员 API 里的 admin 控制器仍然 401。不要把会员树顶层当成后台管理员向客户承诺。
- **掩码是服务端的。** `teamSubordinate`/`member/subordinate` 的手机号在 JSON 里就是 `174****3678`；`realName` 对 `areRealname=1` 的实名会员可能是明文。不要在前端找绕过。
- **邀请码只发给 agent。** 普通会员没有可用邀请码。但**别把 `邀请码错误` 直接当成不是 agent**：同一个已知有效的码在同一出口也可能回这句（限频伪装）。判定法：先用**已知有效的码**重放一次，已知码也报错就是限频/出口问题，换个真实出口再试；已知码正常、目标码报错，才说明目标不是 agent。
- **批量脚本用完整 offset。** `code = target_id + offset`，offset 是 66,666,7xx 这种完整数；只写尾数 788 会对所有目标报 `邀请码错误`，看起来像公式错了。上线前先拿一个已确认的 `(id, code)` 跑通。
- **`parentId` 必须校验。** 注册后 `teamInfo`/`parentInfo` 返回的 `parentId` 要等于目标 id；差 1 说明该 id 段的 offset 不同，按段 ±1 调。`teamInfo` 直接回 `parentUsername`/`parentRealName`/`parentId`，比 `parentInfo` 轻，批量时用它。
- **DTO 白名单。** 注册/`editMemberInfo` 会忽略 `memberType`/`agentGrade`/`parentId` 等额外字段；批量赋值这条路通常不通。注册体只带 `parentId` 会报 `must not be null`（`promotionCode` 必填）；带上有效码再塞 `parentId` 仍被忽略。
- **限频。** 注册/登录的限频键是**真实出口 IP**，随机 `X-Forwarded-For` 不够；批量时轮换已验证的真实代理（CF 前置站上 HTTP 代理常比 SOCKS5 稳，SOCKS 容易 TLS 超时）。遇到「请勿重复提交」等 60s 再试，别连续打。
- **扫团队找深层代理。** 把 `teamSubordinate` 的完整 id 逐个套码注册：命中（`parentId`/`parentUsername` 有值）说明该 id 是代理，顺手拿到手机号+真名；未命中就是普通会员，跳过。命中率取决于团队构成（本例 7,933 团队里 67–74% 是代理），命中即得手机号+真名。
- **批量并发。** 团队 id 分片（4 片 × 5 线程），每片独立写 `agent_scan_<start>.jsonl`，最后按 `parentId` 去重合并 CSV。瓶颈是代理池：每片一个进程就够，起完 `pgrep -af team_scan_shard` 去重，别让子代理重复起同名分片。代理验证用 `getCode` 返回 200+img；CF 前置站上 HTTP 代理比 SOCKS5 稳（SOCKS 常 TLS 超时/reset）。
- **注册是写操作。** 每个 oracle 命中都在目标库留下一个真实账号（手机号+口令）；把 `目标id/code/新手机号/口令/parentId/上级手机号/真名` 逐行落台账，收尾按范围交代或清理，别只留在 stdout。
- **面板 502 先判死。** 502 的 TTFB 和同主机静态资源一样快（如 0.31s vs 0.31s）说明是上游 connection refused（进程没监听），不是超时/geo/WAF；再用 Jina/Tor 第三方出口复验，全球 502 就是后端死了。此时不要等，切会员侧图谱或 DB。
- **后台一活再回来。** 会员侧拿到的最高 token 和后台凭证要存好；后台若恢复，先试 `admin/admin123`、再试映射出的高层号，最后试 `/agent/register` 自注册。

## 验证
- `parentInfo` 返回的 `id` 必须等于目标 id，`username` 是 11 位手机号，才算映射成功。
- 用该手机号 + 默认口令登录成功，`memberInfo.id` 与目标一致。

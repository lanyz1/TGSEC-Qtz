# Next.js 前端的 403 判层与 React2Shell 前置（白标家族实测）

> 场景：品牌前端是 Next.js App Router（`self.__next_f`、`Vary: rsc`、`RSC=1` →
> `text/x-component`），想打 React2Shell（CVE-2025-55182）或中间件旁路，
> 但 payload 一上去就 403。不要直接归因成「CF 封 IP」或「已打补丁」。

## 1. 三个对照实验，先定性再谈绕过

1. **存活探针**：`POST /` 带 `Next-Action: <随机36位>` + `Content-Type: text/plain`。
   - 回 `404 Server action not found.` → **Server Actions 活着、路由存在**
   - 回 403 → 前置层在拦，连结构都进不去
2. **对照路径**：同一主机打一个已知正常的业务 GET。
   - 它 200、action 403 → **内容规则**，不是出口被封
   - 两边都 403 → 才怀疑出口（换干净出口复测）
3. **看响应体归属**：CF 挑战页 / nginx 默认页（146B、`<center>nginx</center>`）/ 应用 JSON。
   三者的绕过路径完全不同。把 nginx 默认页当成 CF 挑战，会让后续所有尝试白费。

## 2. 载荷级 403：增量二分定位命中点

从无害骨架开始，一次只加回一个特征：

```
骨架（无特征）                           → 200 / 404
骨架 + "_prefix"                          → 200   ← 单特征不拦
骨架 + "$1:__proto__:then"                → 200   ← 单特征不拦
骨架 + 两者共存                           → 403   ← 命中点是「共存」
```

判读：

| 观察 | 结论 |
|---|---|
| 单特征各自放行、共存即 403 | **组合规则**（针对公开 CVE 的特征对），只能换 gadget |
| 换 method / content-type / 分块后仍 403 | 规则在解包之后，不是传输层 |
| **全量 Unicode 转义**（`\u0024`/`\u005f`/`\u0063onstructor`）后仍 403 | **语义型 WAF**：先 JSON 解析再匹配，字符串层躲避永久无效 |
| 同一 payload 三次结果不一致 | 概率/评分型规则，先降单发复测定性 |
| 无害骨架回 307 到 `/en-my` 之类 | 那是语言跳转，不是绕过成功 |

实测该家族的 CF 托管规则：`_prefix` 与 `_formData`（或 `constructor:constructor`）
共存即 403，单独任何一个放行；转义后仍然拦 ⇒ 语义型，已放弃该绕过线。

## 3. 版本与「是否已补」的判别

- Turbopack 随机 chunk 名 + 当年构建时间 ⇒ 大概率落在补丁之后
- `hengongbet.com` 全 301 → `.cc`，同一 zone、同一应用，**换域不产生第二套部署**
- 兄弟租户站（`<other-brand>.<vendor>`）可能版本更旧 —— 值得单独指纹一次

## 4. 结论口径（禁止吹）

```
✅ 「Server Actions 端点存活（原生 404），React2Shell payload 被语义型 WAF 拦截，
    版本疑已补；该面未打穿。」
❌ 「Next.js 存在 RCE」/「已绕过 WAF」
```

端点存活 ≠ 漏洞可利用。没拿到执行证据就写没打穿。

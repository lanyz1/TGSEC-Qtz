---
name: express-admin-path-case-bypass
aliases: ["后台路由404但存在", "admin路径大小写绕过", "边缘把admin路由拦了", "后台页面边缘404"]
description: Use when admin SPA routes 404 at the edge.
---

# Express 大小写 admin 过滤 + SPA history 路由绕过

## 触发

- 目标为 Vue/React **history mode** SPA（bundle 里出现 `path:"/xxx", component:()=>import("./AdminView-*.js"), meta:{public:!0,admin:!0}`）。
- 直接访问管理路由（`/admin`、`/manage-xxxx`）返回 **162B 的 Express 404**（`Cannot GET /...`），
  而随便一个 `/foo123` 却返回完整 index.html —— 说明后端有 **路径前缀过滤器**，不是 nginx 没配 fallback。

## 步骤

1. **确认过滤粒度**：对比 `/admin`、`/manage-xxxx`、`/Admin`、`/MANAGE-XXXX`、`/foo`。
   小写 404-162B、大写 200-index、`/foo` 200-index ⇒ 过滤器是 `startsWith('/admin')` 或 `startsWith('/manage-')`，**大小写敏感**。
2. **取 bundle 确认真实路由**：抓 `/` 的 `assets/index-*.js`，正则
   `path:"([^"]+)"[^}]{0,160}?AdminView|admin:!0` 拿到真实管理路径（例：`/manage-k7x9p2q`）。
3. **用大写路径加载 SPA**：浏览器打开 `https://host/Manage-k7x9p2q`（首字母大写即可），
   此时 nginx 的 SPA fallback 返回 index.html，前端 router 因路径不匹配先跳登录/注册页 —— 不要紧。
4. **前端内改路由**（不发新请求）：
   ```js
   history.pushState({}, '', '/manage-k7x9p2q');
   window.dispatchEvent(new PopStateEvent('popstate', {state:{}}));
   ```
   Vue Router 监听 popstate，命中 `meta.public` 路由 → 动态 import AdminView chunk → 管理登录页渲染。
5. **截图/取 DOM**：`document.body.innerText` 出现「内部运营系统 / 管理后台 / 管理员账号」即确认管理面可达。

## 变体

- pushState 不触发时：`history.replaceState` + `window.dispatchEvent(new Event('popstate'))`；
  或在页面内找 `<a href="/manage-...">` 用 `click()` 让 router 自己跳。
- 过滤器只拦 `//admin` 时：试 `//manage-x`、`/./manage-x`、`/manage-x%20`、`/Manage-x`。
- 若 Express 对 404 也回 index.html（无过滤器），直接访问真实路由即可。

## 边界

- 这只绕过 **边缘路径 ACL**，管理 API 仍需有效会话；登录页可达 ≠ 有权限。
- 管理登录通常带 **低频限速**（实测 13 次即 429），确认页面后停止盲试。
- 记录时写清「登录页可达 + 鉴权机制 + 限速阈值」，不要把页面可达写成已取得管理权限。

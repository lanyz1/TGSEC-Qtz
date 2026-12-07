# 黑盒 API 错误码侦察(2026-11 <目标IM>云枢 v1.<目标IM>.xyz 实测)

服务端不给你文档,但错误码就是文档。每一条都用极低成本换回一条确定性信息。

## 1. 404 必须二分,不能只看状态码

同一个 404,body 形状完全不同,含义也完全不同:

| body | 长度 | 含义 |
|---|---|---|
| `{"message":"The route xxx could not be found"}` | 60+ B | **路由不存在**(Laravel 兜底) |
| `{"message":""}` | ~15 B | **路由存在,对象不可见/无权/不存在** |
| `{"message":"Not Found"}` | 23 B | 不是 Laravel,可能打到别的服务/边缘 nginx |

**判法:`-w "code=%{http_code} size=%{size_download}"` 连 body 一起看。** 只看 404 会把"授权拒绝"误判成"没有这个接口",整条攻击面被自己划掉。<目标IM>案里 `/v3/communities/{id}` 对非成员回空 message 404、对不存在的路由回长文案 404 —— 前者是可见性边界,不是路由边界。

## 2. 405 直接泄出正确动词

```
PATCH /v3/communities/44/roles/{uid}
→ 405 + Allow 头 + "Supported methods: POST"
```

一步拿到三件事:路由存在、真实动词、路径参数形状。**打任何"疑似写接口"先逐个动词试一遍,405 比 403 值钱。**

## 3. 空 body 打写接口 → 422 泄必填字段 + 泄权益门槛

```
POST /v3/teams  {}  → 422 {"errors":{"name":["名字必填"] ...}}
POST /v3/teams  {}  → 422 {"message":"创建团队需要黄金合伙人及以上权益"}
```

第二条尤其关键:它把"参数问题"和"权限问题"一次说清,省掉几十次猜测。**任何 POST 端点第一发就打 `{}`。**

## 4. 枚举参数的白名单值去 bundle 里找

`/v3/communities/records?type=` 错值回 422 = 服务端是枚举白名单。grep 前端 bundle 默认值(`type:"activity"`)拿到合法值再逐个试 —— <目标IM>由此挖出 `activity`(社区动态)/ `funds`(资金)两个 tab,`funds` 是 session 绑定只回本人。

## 5. 模板字符串路由会漏抓

```bash
# 只能拿字面量,漏掉反引号拼接的
grep -rhoE '"/v3/[a-zA-Z0-9_/.-]{2,70}"' assets/*.js
# 模板串要单独捞,再追变量来源
grep -rhoP '.{500}/v3/teams/\$\{z\}' assets/*.js
```

<目标IM>案里 `members`、`teams/{publicId}`、`roles/{uid}` 全是拼接形式,第一轮字面量 grep 全漏。变量来源要顺赋值链追(`z` 来自 `/v3/me` 的 `data.teams[].publicId`)。

## 6. base 前缀拼错 = 假 404

`B = https://host/api/v1` 之后,路径必须再带 `/v3`。拼错时四条新路由全回 `route not found`,一度误判"这些路由不存在"。**先拿一条已知可用的路径打 200 验 base,再打新的。**

## 7. 未授权的 settings/config 泄露租户与产品名

`GET /api/v1/settings` 常常不带鉴权,回 `site_name` / `support_url` / `tenant` / 客服系统地址。<目标IM>由此拿到 `tenant=gfkz34dp9q` 和客服域名。**开工先扫 `/settings` `/config` `/api/v1/settings` `/health` `/openapi.json`。**

## 8. 建队/建社区的权益门槛

`POST /v3/teams {}` 直接告诉你"需黄金合伙人"—— 这类门槛是产品级能力门,不是技术洞。要跨过它意味着走资金流(投钱),成本与风险自己算清,别把它当默认路径。

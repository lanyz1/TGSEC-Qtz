# 壳页 inline 配置 + 部署漂移实测（2026-11 xx8 资金盘集群）

目标：`https://www.zgmf-y.xyz/#/?id=252546`，`siteCode=xx8`（智慧中国系，1.0.1）。
本档只记壳页配置挖掘与「字段全对仍报缺字段」的定性与收口，不重复通用打法。

## 1. 壳页配置提取

```bash
curl -sS -k 'https://zfzg.anti-x.xyz/' -H 'User-Agent: Mozilla/5.0 (Linux; Android 13) Mobile'
```

命中：

```js
window.__BASE_URL_LIST__ = ["https://q80p306ft.mrcxx8a.top"]
highDefenseApi          = "https://154.38.99.92:8088"
```

对照结果：

| 来源 | 拿到的 API 域 | 时效 |
|---|---|---|
| 壳页 inline script | `q80p306ft.mrcxx8a.top` | 最新（实时可改）|
| APK dex strings | `2b3hwqqjv7` / `x2ha2hzyh` / `grxcuyltk` … | 打包时快照 |
| H5 entry 写死 | `2b3hwqqjv7.mrcxx8a.top` | 同上 |

同族高防后端对照：

```
xx3 (cs-xx3.anti-x.xyz)  highDefense -> 154.38.99.89:8088   curl -k → +PONG，get_setting 免鉴权
xx8 (zfzg.anti-x.xyz)    highDefense -> 154.38.99.92:8088   curl   → 403（需正确 Host/SNI）
```

源站直连绕 CDN（源站无 WAF、无限速）：

```bash
curl -k --resolve 28nh1misdg.mrcxx8a.top:443:149.104.34.99 https://28nh1misdg.mrcxx8a.top/api/index/ping
# +PONG
```

## 2. 部署漂移：判据与收口

`POST /api/user/authadd`（实名提交）恒回：

```json
{"code":0,"msg":"请填写完整信息"}
```

已排除（全部实测，别重跑）：

- **漏字段**：补 `code`（短信码）、`country`、`address` → 同错
- **字段名**：从本代 chunk `285_pages-mine-realName` 取全 7 字段 → 同错
- **图片取值**：相对 `url` / 绝对 fullurl / 带前导斜杠 → 同错
- **载体**：JSON / form-urlencoded 字段名矩阵 / header+form 双写 → 同错
- **token 位置**：header / body / form 三处 → 同错

**决定性判据：空 body 与全字段 body 返回完全相同的错误串 ⇒ 服务端没进字段解析分支。**
不是缺字段，是这套 H5 与线上后端不是同一代。

同批症状：`POST /api/index/forgetpassword` 5 字段齐 → 「请填写完整信息」，补 `code` → 「验证码错误」
（服务端认 `code`，H5 传 `yzm`，两侧字段名不一致；全 chunk 无发码端点）。

**收口方式**：记「部署漂移」，列出重测触发条件，不要反复换姿势打同一个端点。

## 3. 重测触发条件（回访时按此判）

1. `get_setting` 的版本字段 / 字段数变化（xx8 267 字段，xx3 同 267 但版本 1.0.6）
2. 新 APK 落地页复活 / 热更新 `*.wgt` 拉得到
3. 兄弟盘版本已升而本盘未升 = 本盘即将发版，等而不是打

## 4. 数据面负结果（1.0.1 口径，换版本后需重测）

`id` / `uid` / `phone` / `cardno` 全无效，回自己那条：
`/api/user/{index,lower_user,lower_user1..4,team,teaminfo,salary,guafen,signbq,signinfo,wallet,authinfo,price_log,messagelist,recharge_list,withdrawal_list}`、`/api/card/{lists,address_list}`、`/api/product/*`。

`/api/user/sing_user_list` 有**明文姓名+手机**但作用域锁死本团队（新号为空），`cc` 只是输出字段。
`/api/six/jackpot` 的 `type` 是字符串枚举，`"team"` 给全平台口径（61,349,600 / 今日 1,577,000 / 199,248 人）。

其他已死面（判据）：`/application/` 整目录 403（不存在的 `.ba` 后缀同样 403）；8 条 `.map` 全 404；
上传白名单只收图片、`site` 参数只拼返回 URL 不发请求（10 个内网目标同耗时）；
5 个桶全禁列举、无 ListBucket 时 403 与对象是否存在无关；MIP 后台 `/Common/login` 回 `code:10001` 服务端硬关。

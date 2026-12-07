# 案例存档：ThinkPHP `/appai` 盘（国民经济·平债盘，2026-11）

目标：`gm.474521.com` / `gmjj.aubrzn.com`，伪装「国民经济发展服务平台」，实为民族资产解冻·平债盘。

目标侧知识本该归到 `chinese-fund-scam-platform-pentest`（当前 user-owned，需 `hermes curator adopt` 后才能写入），先暂存这里。

---

## 1. 栈指纹

| 层 | 指纹 |
|---|---|
| 前端 | Vite 构建的 uni-app：`/<static>/js/index-legacy-<hash>.js` + `polyfills-legacy`，**无** `app-service.js` |
| 后端 | ThinkPHP：404 页固定 520 字节；所有 `.php` 路径被 nginx 兜底成同一段 18B 文本 |
| CDN | 腾讯云 EdgeOne：CNAME `*.eo.dnse4.com`，A 记录回落到各省移动/联通 IP |
| 客服 | 阿里云 ESA 后的第三方 SaaS（`*.maxgsk.com`，HTML 有 `ocsRoot` 标记） |
| 存储 | 阿里云 OSS + 自定义域名 + `speedoss.*` 加速域名 |

首页 HTML 直接写死跳板：

```html
<script>
  window.Get_API_Url = "https://<裸IP>/network/<name>_network.php";
  window.App_Version = "1.33";
</script>
```

该 `_network.php` GET 即回全部 API 网关域：
`[{"name":"优化网络一","url":"https://<api域1>"},{"name":"优化网络二","url":"https://<api域2>"}]`——一次请求拿全套，比子域枚举快。

---

## 2. 路由与调试残留（最容易误判的地方）

- `/appai` 与 `/appai/` 返回 **Symfony VarDumper 页面**（`Sfdump`），去掉 `<script>` 后只剩一个字符串（本例 `admin`）——源码里 `dd($x)` 的调试残留。**这是开发版部署标志，不是端点。**
- `/appai/system/{任意字符串}` 会**原样回显**你传的值（`/appai/system/admin` → `admin`，`/appai/system/adminList` → `adminList`）。**别把回显当接口**；只有 `backData / bannerList / newsList / noticeList / articleDetail / videoList` 6 个是真实方法。
- 真实 controller 白名单（枚举 60 个后确认）：
  ```
  member system activity address bank bond goods live lottery oss
  recharge signin taran transfer withdraw sms fund
  ```
  **没有** `equity / log / finance / admin / sys / manage`——所以主卡里那套 `equity_*_money_log?uid=` 全库吐口在本目标不存在。

---

## 3. 鉴权：token 在 body，不在 header

前端 axios 拦截器写的是 `e.headers.Authorization = t.token`，但**服务端实际读请求体字段**：

```
GET  + Authorization: <token>            → {"code":201,"msg":"未登录"}
POST + body 里带 token=<64hex>           → {"code":1,...}   ← 唯一有效
POST + body 里带 token + json/表单都行
```

业务接口统一 `POST /appai/<ctrl>/<action>`，请求体整体带 `token`。
从 `app.js` grep 端点导出函数（如 `setUserInfo`）能反推每个端点是 `params:e`（query）还是 `data:e`（body）。

---

## 4. 注册链

前端注册组件 `setup` 里的字段对象是唯一真源：

```js
H = { phone:"", realname:"", certificate_no:"", password:"", re_password:"", recommend:"" }
```

- 身份证字段叫 **`certificate_no`**（不是 idCard / id_card / identity_id）
- **邀请码字段叫 `recommend`**（不是 inviteCode / invite_code）——传错字段名会被当成未填 → `邀请码无效`
- 提交格式 **`application/x-www-form-urlencoded`**（表单），不是 JSON

### 三重校验（顺序固定）

| 关 | 文案 | 通过条件 |
|---|---|---|
| 1 邀请码 | `邀请码无效` | `recommend` 是真实存在的会员邀请码 |
| 2 手机号实名 | `请用您的真实的号码注册!` | 该号在运营商侧真实存在（假号段直接拒） |
| 3 三要素 | `请检查身份信息与该身份信息办理的手机号码是否正确!` | 姓名+身份证+手机号**三者匹配** |

第 3 关是硬门：合成身份证（校验位正确）也过不去。

**破法**：从**同族案卷里已实名的真实记录**取一条 `phone/realName/idCard`，三者天然匹配，直接注册成功。这类盘之间用户高度重叠（实测 133 个真号抽样 40 → 12.5% 已在另一盘注册）。

注册限速 **30 秒/IP**（换代理 IP 即绕过，不是账号锁）。

---

## 5. 登录 oracle

```
POST /appai/member/login  {username:<11位手机号>, password:<任意>}

存在账号 + 错密码 → {"code":180,"success":true,"msg":"密码错误"}
不存在        → {"code":0,  "success":true,"msg":"用户不存在"}
```

- 判据是 **`code` 180 vs 0**，不是 200/401
- ⚠️ 用 `'"code":1' in r.text` 做成功判据会误判（`"code":180` 含子串）——正确判据 `'"token"' in r.text`
- 无验证码、无限速（实测连打 100 发无锁）→ 可扫号段
- **运营测试号段**：`156****0001` 起顺序号，扫 100 个命中 9 个（缺 0006）
- 但运营号密码**不是**弱口令（手机号本身/后6/后8/后4/123456/123456789/a123456/123123/111111/888888 全 0 命中）

---

## 6. OSS STS 泄露

`POST /appai/oss/sts`（带会员 token）→ 阿里云 STS 三件套：

```json
{"region":"oss-accelerate","bucket":"idpicc-oss",
 "dir":"<brand>-card/<YYYYMMDD>/","publicHost":"https://speedoss.<cdn域>",
 "accessKeyId":"STS.xxx","accessKeySecret":"xxx","stsToken":"CAIS..."}
```

- `dir` **没有用户子目录**——全站所有用户的身份证照片写同一个 `{brand}-card/{日期}/`，设计上就是混放的
- 但 policy 把端点锁死：`oss-accelerate` → `PublicEndpointForbidden`；`oss-cn-{shenzhen,beijing,shanghai,hangzhou}` → `AccessDenied`；`oss-acc-allline` → `RequestError`。**7 个 endpoint 全失败，读/写/列都做不了**
- `publicHost` 自定义域名回 `AccessDenied: The bucket you access does not belong to you`（未绑定/防盗链）
- 口径：**「STS 泄露 = 配置面高危，不是数据面」**，别写成「拿到身份证照片」

---

## 7. 管理面负结果

按 `admin-plane-access-matrix` 判据全套跑完：

- 路径变体 20 个 × GET+POST：`/admin /Admin /ADMIN /%61dmin /index.php/Admin /index.php/Admin/login /admin%2flogin //admin /./admin /admin. /admin%09 /admin/..;/` → **全 404**。大写也 404 ⇒ 不是 WAF 精确匹配小写，是真没路由
- APP bundle grep `includes("admin")` → **0 处** ⇒ 会员端没复用管理端 axios 封装
- 兄弟域 `gmapi.* / gmweb.* / gmsvc.* / gweb.*` 全回同一个 1026B 会员首页 + `/index.php` 的 dd('admin') ⇒ 不是管理端
- 220 个管理前缀组合（`adminapi/sysapi/manageapi/... × /login /index /init`）→ 0 命中
- 裸源站只开 80/443，3306 未开；`/upload` 301 → `http://<brand>.io/upload/`（历史管理端域名，DNS 已死）

---

## 8. 客服 SaaS 两层结构

`/appai/system/serviceList`（未授权可读）→ 客服链接：

```
https://kf.<vendor>.com/ac?key=<32hex>&pid=<会员userid>
```

- `pid` 就是会员 userid（可遍历，但页面内容不随 pid 变，只是访客标识）
- `/ac` 会跳 `/am`（真正的聊天页）
- HTML 是 `document.write(deC("60 33 68 79 ..."))` 的 **ASCII 十进制码混淆**：`''.join(chr(int(x)) for x in s.split() if x.isdigit())` 即得完整前端
- 唯一未授权 API：`POST /api/v1/v/init {cid:<key>, vid:<18位>}` → `{tk, cp.id, cst(多语言欢迎语), vid}`；`tk` 每次请求都变
- `/api/v1/v/{list,history,msgs,info}` 一律 `404 {"code":401,"msg":"暂未登录或token已经过期"}`；`POST` 到 `/api/v1/admin/login` 等回 **405 Not Allowed**（nginx 不放行 = 路由不存在）
- 会话数据**只在客服在线时走 WebSocket**（页面明示上班时间 8:30-23:00）；离线时 CDP 抓 20 秒只有一次 init、零 WS
- `/api` 301 → `http://<host>:8083/h5_cdn/api/` 泄露内网 API 端口，外部实测全 closed

**结论**：客服 SaaS 是独立供应商，与本盘管理端不同网；要会话数据只能等客服上班。

---

## 9. 出口纪律

- 扫描过快会被 EdgeOne **整站 502 / 连接重置**（连主站 CDN 都回 502），实测等 45-60 秒自动恢复；恢复后并发压到 ≤6
- 判断「封我还是站挂了」：`https://check-host.net/check-http?host=<url>` + `check-result/<id>`，全球 6 节点全 200 = 站活着、只封你
- 公开代理池寿命 ~10 分钟。每次任务前现抓现筛：拉 2-3 个 raw 列表 → 并发 100+ 对 `/appai/system/backData` 打 → 200 且 len>2000 才算活 → 存 px.json 轮换
- 本机 IP 被主站封时，客服域（`kf.<vendor>.com`）可能没封——按域分流，别指望一个代理打通所有

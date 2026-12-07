# 鉴权墙工程学：框架指纹 / 白名单家族 / 桩函数 / 伪造电池基线

实测对象：go-zero IM 后端（AWS ELB `:18000`）+ Sa-Token 管理面（navbox 新盘）。
两份响应体指纹 + 四条纪律，直接决定「整站未授权」这个口径写不写得出来。

## 1. 框架指纹体：先判层，再谈绕过

| 响应体 | 框架 | 含义 |
|---|---|---|
| `{"code":403,"reason":"Forbidden","message":"Authentication required","metadata":{}}` | go-zero | 请求进了路由，被 jwt 中间件挡下 |
| `404 page not found`（裸文本，无 JSON） | net/http 默认 | **没进 go-zero 路由**：路径拼错或 method 不匹配 |
| `{"code":401,"msg":"未能读取到有效 token"}` | Sa-Token | `NOT_TOKEN_MESSAGE`，默认头名 `satoken` |
| `{"code":500,"msg":"服务暂时不可用，请稍后重试"}` | Spring 兜底 | handler 抛异常被全局兜住，参数对不对都同一句 |

判读要点：**回 JSON 的那一层才是你的目标**。裸 404 先换 method / 换前缀再试，不要下「路由不存在」的结论。
Sa-Token 的「无 token」与「token 无效」文案不同，本身就是存在性/头名 oracle。

## 2. 白名单按精确路径注册 —— 单点成功不可外推

`/user_attachment/*` 实测 10 个端点：

```
GET/POST get_info_by_id      → 200 数据
其余 9 个（get_info_with_page / get_info_by_hash / get_file_info /
         get_video_info / try_add_file / try_add_file_v2 /
         migrate_file / update_file_status / save_upload_log）→ 403
```

结论口径只有一句：**「该组仅 1 个精确路径未授权」**，既不是「整组未授权」，也不是「整组有鉴权所以没面」。
命中一个点后固定动作：同组全部端点 × `GET`/`POST` 双方法打一遍，再写报告。
反向同理——整组全 403 时，去别的组找白名单（实测 `/config/get_server_time`、`/health` 两个是开放的）。

## 3. 路径变量解析错误 = 第二存在性 oracle

```
GET /chat/get_group/r   → 500  strconv.ParseInt: parsing "r": invalid syntax
GET /chat/get_group/1   → 403  Authentication required
POST /chat/get_group/1  → 404  page not found
```

三条结论一次到手：
- 500 说明路由**已注册**，只是 `{id}` 绑定失败 → 用数字复打即进入鉴权判定
- 403 说明路由存在且需登录
- 同路径 POST 404 说明 **go-zero 按 method 注册**，该路径只有 GET

配套：`GET /user_anchor/check_benefit_data/r` → 500，`/chat/list_joined_group_ids` → 403，
`/user/get_my_userinfo` → 404（客户端字符串表里的废弃路径）。
**客户端路径表里有 ≠ 服务端注册了**，必须逐条用 403/404/500 三分法过一遍。

## 4. 桩函数识别：错误文案带未填充格式符

```
POST /login/quick  {}  →  {"code":304001,"message":"登录失败(%d)"}
```

`%d` 原样出现 = handler 里 `fmt.Sprintf("登录失败(%d)")` 少传了参数、业务逻辑没写完。
判据：**任意参数组合文案一字不变 + 文案含 `%d`/`%s`** ⇒ 桩函数，立即弃线，别穷举 deviceId/imei/oaid/idfa。
同族：`/config/get_client_config`、`/config/get_ac_code_config` 在 GET/POST 下均 404，而同前缀的
`/config/get_template_version` 是 POST-only + 403 —— 同前缀内 method 与注册状态各不相同，逐个测。

## 5. JWT 伪造电池：基线错了会把 404 当绕过

反面教材（本次真实踩到）：拿 `/user/get_my_userinfo` 做基线，该路径 404，脚本把 404 记成「命中」，
白跑一轮。

固定流程：
1. 先挑一条**确认存在且需鉴权**的路由（`/chat/list_joined_group_ids` → 403）做基线
2. 无 token / `Bearer x` 都必须稳定 403，否则基线不成立
3. 再跑 alg=none、空签名、弱密钥表（secret/go-zero/navbox/项目名/租户名…）
4. 判定标准是「状态码离开 403」，不是「响应体不同」

实测：alg=none、空签名、33 个弱密钥全灭，`Authorization`/`token`/`X-Token`/`X-Access-Token`/`satoken`
五种头名文案全同 ⇒ 5 分钟内判死，转面。

## 6. IDOR 只有元数据时的交付口径

附件表 IDOR（`id` 1..N 连续）拿到的是 `{id, hash, uid, name, size, t}`，**不是文件本体**。
必须验证存储基址再决定怎么写交付：

```bash
for H in <oss1> <oss2> <oss3>; do
  for P in "$NAME" "/image$NAME"; do curl -o /dev/null -w '%{http_code}\n' "https://$H$P"; done
done
# 全 404 ⇒ 文件已清桶，交付只写「元数据表」
```

实测：1199 条 / id 1–1200 连续（1200 回落到默认记录 = 表尾信号）/ 25 个 uid /
2020-03-16→2020-05-03 / 引用体积 1.23 GB，六个候选桶全 404 ⇒ 只交付元数据，不写「拿到用户文件」。

## 7. 结构性判定：这盘有没有用户表

广告分发盘（H5 只有 `/page/list` 拉频道、无注册/登录/会员中心）**物理上没有用户表**。
被问「拿到全部用户数据没有」时，先把资产按「用户表 / 广告库存 / 文件元数据」三类分开报，
再说明哪一类在这套系统里根本不存在 —— 比含糊其辞地报一堆数字有用。

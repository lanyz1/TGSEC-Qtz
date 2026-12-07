# 关闭型 oracle、类型墙、租户级封禁、无续期长跑

> 2026-11 dzzznr / 愿景系实测。补 0.5「协议保真度」之后的几道墙：**什么时候该继续推、什么时候必须停**。

## 1. 先判「报错是不是预言机」，再决定要不要跑字典

| 类型 | 特征 | 处置 |
|---|---|---|
| 开放型 oracle | 每补齐一个字段，报错**往后走一格**（`用户名不能为空` → `认证客户端id不能为空` → 200） | 逐格推进，最快路径 |
| 关闭型 oracle | 无论怎么换字段/换载体/带不带 captcha，响应**字节级一致**（除 `time` 时间戳） | **立即停**，Oracle 关闭，转路径面/会话面 |

实测关闭型案例：FastAdmin `admin.daxiangnz.com/index.php?s=/api/user/login`
- 80+ 组：5 个用户名字段 × 4 个口令字段 × form/JSON/multipart，外加 `/captcha` 出图 + ddddocr + `__token__`
- 全部 `{"code":0,"msg":"参数错误","time":"<ts>","data":null}` —— 不是「还没猜对」，是参数为定制签名/加盐，Web 面无从推

**止损判据（写死）**：同一端点用 8–12 组语义完全不同的字段组合各发一次；若响应体除去时间戳全等，立即停，不要再堆到 60/80 组。

## 2. Spring `@PathVariable Long` 是两用信号

打 `/system/<ctrl>/list`、`/export`、`/detail` 这类不存在的子路由，返回：

```json
{"code":500,"msg":"请求参数类型不匹配，参数[id]要求类型为：'java.lang.Long'，但输入值为：'export'"}
```

- **路由预言机**：真实路由是 `/system/<ctrl>/{id}`，错误把路径段回显成了 id 值 → 直接拿正确的路径形状
- **注入止损信号**：id 位是 `Long`，Spring 在进 handler 前做类型转换，`1'` / `1 and sleep(3)` / `1 union select 1` / `1,2` 全部进不了 SQL；`0x31` / `-1` 能转成 Long 但查不到 → 回 `服务异常 异常id:<uuid>`。**看到 Long 就停**，别再做 path 注入
- **`orderByColumn` 被忽略的判法**：所有排序 payload 的 `total`/行序不变，且 `sleep()` 差值被代理时延淹没（本案代理基线 10–20s，sleep3 反而更快）→ 判「参数被忽略」，不是「盲注阴性」。要用时间盲注必须先把出口时延压到 <2s

## 3. 租户级封禁 vs IP 级封禁

michat 客服（伟业360 / `emtf.xzwweb.com`，`filedomain` 给的是 `emtf.kengqia.com`，同 CNAME 到 gccdn）：

```
POST /api/chat/init   {cptid: "<商户号>"}                    -> 200 客服配置
   params: coname(客服真名) accountid(座席) visitorid RSA encryptkey filedomain
POST /api/chat/start  {p_a,p_v}                              -> error_code 1004 account_invalid
POST /api/chat/start  {accountid, visitorid}                 -> error_code 1036 cptid_invalid
POST /api/chat/start  {accountid, visitorid, cptid}          -> error_code 1020 block_error
```

- 字段阶梯本身就是 oracle：错误码从 `account_invalid` → `cptid_invalid` → 业务错误，每退一格说明字段绑对了
- **换 14 个不同出口（CN/HK/SG 代理/住宅）全部 `block_error` ⇒ 按商户/座席维度封，不是按 IP**。此时换代理纯烧池子，停
- 判别法：同一 payload 换 ≥3 个不同 ASN 出口；错误码不变 ⇒ 租户级；某出口能过 ⇒ IP 级
- 浏览器侧印证：Chrome 渲染同一页面显示「已停止访问该网页 / 当前客服已经达到服务上限 / 当前等待人数 N」
- 注意 init 是 **POST**（GET 回 405），start 也是 POST 但 body 用 `accountid/visitorid/cptid`（用 `p_a/p_v` 会回 `account_invalid`，是误导）

## 4. token 无续期时的长跑导出

- 登录响应：`expire_in: 7200`（2h）、`refresh_token` 为空串、`/front-api/login/refresh|refreshToken|token` 全 404 ⇒ **没有续期接口，只能重登**
- 长跑 worker 必须自带 401 → 重登：图形码 ddddocr + `username/password/clientId=front-h5` + base64 指纹；成功后**原地刷新全局 token 变量**，不要退出主循环
- state 文件同时记 `next_page / rows / fail / relogin`；重登后核对「已落盘行数 vs 页码×pageSize」是否漂移（并发+重试必然产生重复页，最后按主键 dedupe）
- 导出期间不要并行跑别的探测：24–28 线程会吃光代理池，探测脚本会全 FAIL，容易误判成「接口挂了/token 又失效」

## 5. 「打码」和「表里压根没这个字段」要分开

`lotteryrecord` 1961 万行实测：
- `memberPhone` 输出层打码 `136****4984`，`memberId` 置 null
- `receiverName/receiverPhone/receiverAddress/trackingNumber` **全 null**
- `shippingStatus=2` + `arex=1` 覆盖全表，`0/1` 全为 0 ⇒ **平台从未发过奖**

⇒ 判断某字段「能不能拿」之前，先看**状态分布 + 非空率**：全表都是空集合时，再去接「领奖接口拿收货人明文」就是白跑。别把「空表」写成「被打码」。

## 6. 这次没打穿的四张表（供同类目标预先评估）

`member/memberInfo`、`system/xyquserrecord/list`、`memberbankcard/list`、`team/teamSubordinate` 全部从 JWT 取 `userId`（`loginId: app_user:<id>`）强制隔离，客户端传 `memberId/uid/phone/mid/userName` 一律忽略；写入侧 `xyquserrecord/qbaxtch`、`updae` 要 `uphone+uname+ucardno+开户银行` 四件套（改库操作，需先报备）。
同类目标若只有前端 H5 + 无 App 包 + 后台登录 oracle 关闭 ⇒ 用户明文表基本无解，早点转 App 包/后台/社工，别在参数面上磨。

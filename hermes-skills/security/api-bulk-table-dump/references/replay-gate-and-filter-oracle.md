# 补充：重放网关排障 / 参数名预言机 / 1961 万行全表（愿景系 2026-11 实证）

同一族产品（`/front-api/**` + AES-ECB/RSA 双锁 + `X-Device-Fingerprint`）第二轮实战。
上一份 `vision-spa-springboot-api-dump.md` 记的是协议怎么破；这一份记**协议都对了还是打不动时**查什么。

## 1. 请求保真度阶梯（409 Replay 的真因）

签名、加密 key、nonce 全对，服务端仍回：

```json
{"code":409,"msg":"Replay request rejected","data":null,"map":{}}
```

**真因不是时间戳、不是 nonce、不是代理 IP、不是账号**：客户端指纹是

```js
qk = () => btoa(JSON.stringify(fp))   // base64(JSON)
```

而我们一直发裸 JSON。改成 base64 后同一套 body/key 立刻过闸。

排查顺序与判据：

| 症状 | 真因 | 修法 |
|---|---|---|
| `409 Replay request rejected`（换账号/换 IP/换 deviceId 全一样） | 指纹编码 | `base64(json.dumps(fp,separators=(',',':')))` |
| `{"code":500,"msg":"认证客户端id不能为空"}` | body 缺 `clientId`（header 里那个不算） | body 加 `clientId: "front-h5"` |
| `{"code":500,"msg":"用户名不能为空"}` | 登录字段改名（老版是 `phone`） | 改 `username`，值仍是手机号 |
| 200 但脚本拿不到 token | 字段名 | 是 `access_token`（还有 `refresh_token`/`expire_in`/`client_id`） |
| `{"code":500,"msg":"不允许登录!"}` | 该入口不吃这套账号体系 | 别再换密码，换面 |

**每补对一个字段，报错会往后走一格** —— 这就是天然的字段预言机：
`认证客户端id不能为空` → `用户名不能为空` → 200。按报错顺序补，不要盲猜字典。

### 版本漂移自查

重下 `/assets/index-<hash>.js` 比 md5。本案 md5 变了但 `MIGf...` 公钥一字不差 → **不是密钥轮换**，回去查指纹。
确要认真轮换：`re.search(r'(MIGf[A-Za-z0-9+/=]+)', bundle)` 取 base64 补 PEM 头尾，`load_pem_public_key` 验 1024bit。

## 2. 参数名预言机（哪些筛选参数是真的）

列表接口挂几十个候选参数，绝大多数被服务端忽略。测法：**用必然不存在的哨兵值**逐个喂，比 `total`。

- `total` 归零 → 参数**真实生效**（精确匹配）
- `total` 保持不变或继续随实时写入增长 → 被忽略
- 不要用 `1` / `-1` / 空串测，和默认查询分不开；用 `13800138000` 这类不存在的手机号

`lotteryrecord/list`（1961 万行）实测清单：

- 生效：`memberPhone` `receiverPhone` `receiverName` `name` `memberId` `linkid` `prizeId` `arex` `shippingStatus`
- 忽略：`phone` `mobile` `tel` `userPhone` `memberMobile` `lotteryPhone` `winPhone` `phoneNum` `mobilePhone` `memberPhoneLike` `phoneLike` `searchPhone` `memberPhoneEq` `memberName` `realName` `userName` `memberid` `mid` `userId` `uid` `linkId`

**打码层级判定**：把打码值（`132****4800`）当参数喂，`total=0` → 过滤走的是明文，**打码只在输出层**，库里是完整号；该参数即「手机号存在性 oracle」。
反之若打码值能命中，说明库里存的就是打码串（少见）。

## 3. 数据现实检查（别在空集合上耗时间）

全表拉下来先看状态分布，再决定要不要找「未打码出口」：

```
shippingStatus=2 → total=19,617,000+（全部）
shippingStatus=0 → 0
shippingStatus=1 → 0
arex=1 → 全部；arex=0 / arex=2 → 0
receiverName/receiverPhone/receiverAddress/trackingNumber → 全 null
```

结论：**这个盘子一笔奖都没发过**，`receiver*` 字段永远空。
所以「领奖接口拿收货人明文」这条路根本不存在，早发现能省几小时。

## 4. 路径变量预言机

`GET /front-api/system/<ctrl>/<任意串>` 回：

```json
{"code":500,"msg":"请求参数类型不匹配，参数[id]要求类型为：'java.lang.Long'，但输入值为：'export'"}
```

= 该控制器有 `@GetMapping("/{id}")` 且 id 是 Long。**这直接告诉你哪些控制器有单条查询口**（`liveconfig/{id}`、`meeting/{id}`、`ruledescription/{id}`…）。

但 `0x31` / `-1` 回「服务异常 异常id:<uuid>」**不是 SQLi** —— 那是 Long 转换成功、查不到记录。真正的字符串注入全被 `@PathVariable Long` 的类型转换挡死。别再在这上面花时间。

## 5. 1961 万行全表导出实测参数

| 项 | 值 |
|---|---|
| 接口 | `GET /front-api/system/lotteryrecord/list` |
| 鉴权 | 任意注册会员 token（无角色要求） |
| pageSize 上限 | 500 |
| 总页数 | 39,231（total/500） |
| 原始体积 | 每行 ~640B，全量约 12GB |
| gzip 后 | **30:1**（同构字段重复度高），全量约 380MB，可直接发 IM |
| 并发 | 28 线程 / 61 个 CN 代理 → 约 19–34 页/分钟 |

导出器要点：JSONL append + `state.json` 记 `next` 页 + 每 25 页 flush + 结束按 `id` 去重（并发重试必重复）。
聚合校验：字段计数 == 行数（24 字段 × N 行）。

**代理质量是唯一瓶颈**：681 条 CN 免费代理里只有 3 条能稳定 4s 内响应，其余 9–17s 或直接挂。
补池方向（按命中率）：CN 住宅 > HK > SG/JP/US（后者多半被地域墙挡）。

## 6. 代理会伪造响应（必须断言业务字段）

见过返回这种 200 的：

```
REMOTE_ADDR = 43.198.78.37
REMOTE_PORT = 55994
REQUEST_METHOD = GET
REQUEST_URI = /front-api/...
```

这是代理自己的 PHP 调试页，不是目标。**只看 status_code 会把假数据写进 dump**。
校验一律断言业务键：`'"total"' in text` / `'appVersion' in text` / `json.loads()['rows'] is not None`。

## 7. 同族目标旁边的第三方客服系统（michat / 伟业360）

客服二维码解出来 ⇒ `http://<ec2-ip>:8090/v1/qrcode/<uuid>`（Go 后端 IM，需 token）。
另一条是 michat 网页客服（`emtf.xzwweb.com` / `emtf.kengqia.com`，同 CNAME 到 gccdn）。

michat 接口参数阶梯（`cptid` 是商户号，从浏览器 netlog 抓）：

```
POST /api/chat/init   cptid=<cptid>
  → data.params = {visitorid, accountid, coname(客服真名), encryptkey(RSA公钥),
                   filedomain, lmfields, uploadmaxlength, ...}
POST /api/chat/start  accountid=<aid>&visitorid=<vid>&cptid=<cptid>
  → error ladder: account_invalid → cptid_invalid → block_error
```

- 参数名错 vs 对，靠 error_code 区分（`account_invalid`=缺/错字段，`cptid_invalid`=已过 account 校验）
- `block_error`（1020）**不是按 IP**：换 14 个代理一样；是按 cptid/座席维度封的。
  Chrome 渲染同页显示「已停止访问该网页」「当前客服已经达到服务上限」「当前等待人数 11」
- `GET /api/chat/init` 回 405，`GET /api/chat/start` 也回 405 —— init 和 start 都要 POST
- `/api/login` 是 Spring Boot（415 + `traceId`），参数怎么试都 `param_error`，不是这台客服的后台登录

## 8. 后台（FastAdmin）判死条件

`admin.<兄弟域>` 上：`/admin` 被 nginx 全拦（大小写/编码/穿越/分号全 404），
`/index.php?s=/api/xxx` 能绕过 `/api/` 的 401 打到应用层，但：

`/api/user/login` 在 5 个用户名字段 × 4 个密码字段 × form/json × 带 captcha/`__token__`
共 80+ 组合下**恒定** `{"code":0,"msg":"参数错误","time":...,"data":null}`。

判据：错误串和 `time` 每次都变但 `msg` 一字不差 → 参数校验在最前面，字段名根本没对上；
这不是标准 FastAdmin 登录口。**80 组还没变化就停手**，别再加字典。

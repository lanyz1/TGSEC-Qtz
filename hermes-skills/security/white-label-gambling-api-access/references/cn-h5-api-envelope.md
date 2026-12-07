# 实战样本：hongchuan.sscavu.cn（红船） / chenggugu.top（成谷谷）

> 2026-10 一次完整作业记录，用于下次遇到同族盘时对照。

## 现象与访问面
- 主站 `hongchuan.sscavu.cn`：EdgeOne，境外 IP 一律 **567**（7351B 插画拦截页），静态资源同样被拦
- 兄弟 API：`hcapial.sscavu.cn`（47.246.23.181，阿里云 ESA 边缘、US 落地）→ `/health` 返回 `ok`，`/v1/*` 直连 200
- 另一品牌：`hcapi.chenggugu.top`（Cloudflare 188.114.96.3/97.3）→ **红船 token 直接 200，返回同一 accountId**
- 前端：`hch5.sscavu.cn`（Qiniu CDN，不拦地域），Vue + Vant，125 个 chunk / 4.4MB，可全量直下
- 同族：`hcapi/hcweb/hcapiqn.sscavu.cn`、`*.kuikky.cn`、`*.ywhbet.cn`（SaaS 商）

## API 契约（实测）
```
POST /v1/register {username, password, confirmPassword, payPassword, inviteCode, uuid, code, callingCode}
POST /v1/login    {username, password(加密), callingCode:"86"}
GET  /v1/captcha  -> data = base64(rand32 + base64({base64: dataURL, uuid, privacyPolicyUrl, userAgreementUrl}))
```
- 112 个 `/v1` 端点：user / user-team / wallet-log / recharge-log / withdraw-log / party-* / payout-* / live-* / national-day-* / ticket-* …
- 错误样式：`{"code":401,"reason":"REGISTER_ACCOUNT_EMPTY","message":"请输入注册账号","metadata":{}}`
- 参数名要点：`username`（不是 account/phone/mobile）、`newsCateId`（不是 cate）、`roomsId`（不是 roomId）
- 响应信封：`base64(随机前缀 + base64(JSON))`，前缀长度不固定 → 必须偏移扫描

## 加密
- bundle 内 `encrypt` / `encryptBrowserPassword`：AES-CBC-PKCS7，key = 16 字节硬编码字符串
- 密码提交格式：`#PWD_BROWSER:{毫秒时间戳}:{base64(iv||ciphertext)}`
- 明文提交的后果：注册「成功」但登录永远 `LOGIN_PASSWORD_ERROR`（服务端按密文路径校验）
- JWT：RS256，claims `{exp,jti,iat,iss=手机号,nbf,userId,uType:1}`

## 账号证据（可交付）
```
userId=486732  accountId=471522233531  parentId=35077  invitationCode=90242159
GET /v1/user -> 200（读的就是用户表）
GET /v1/user-wallet -> 余额 0
```

## 硬化画像
- 112 端点：红船 36 个 200（WAF 限流）、chenggugu 71 个 200（无限流）
- ID 参数全 `strconv.ParseInt`；列表全 token 隔离；`/v1/admin*` 全 404
- 700+ 路径爆破后本机 IP 被 ESA 封 ~1h（`/health` 仍 200）
- 管理端不在 CT/子域里；源站被 EdgeOne+ESA 双层隐藏；CDN 段扫 3306 无结果
- 50 个管理类子域在 chenggugu.top 下全部未配置（CF 404 空体）

## 运营侧
- `/v1/serviceurl` → `kfalv.ywhbet.cn/hongchuan/chatlinkmmiduok.html?phone=&pid=&userName=`（MICHAT / xianshangkefu，cptid 在页面 `_MICHAT("cptid", ...)`）
- 中国凌晨客服离线：「客服忙坏了正在休息」，有留言表单（Name/Telephone/Message）
- 留言话术要「代理后台地址 + 开号流程」

## 会话结束时未完成
- **数据库未直接取得**（API 层打不动，管理端未知）
- 已埋：`/v1/feedback` 5 种 XSS payload + 80 端口回连监听 → 0 回连（管理员未查看）
- 已投：客服留言 → cron 每 20 分钟盯梢，等待回复

## 工具坑
- 手动起浏览器给 playwright 用：
  `chromium-browser --headless=new --remote-debugging-port=9222 --remote-allow-origins=* --no-sandbox --disable-gpu --user-data-dir=/root/.chromeprof_x about:blank`
  然后 `p.chromium.connect_over_cdp("http://127.0.0.1:9222")`
- Hermes `browser_exec` 报 `chrome-not-running` 时，先按上面起一个再重试，或直接用 playwright 走 CDP

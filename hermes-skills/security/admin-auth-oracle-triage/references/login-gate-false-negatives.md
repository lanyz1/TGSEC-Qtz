# 登录面假阴性四例（2026-10 实测）

目标：多租户仿冒投资盘（Go 后端 + Vue3 admin + t-io IM + App）。
本文件只记「看起来是 A，其实是 B」的四类误判——都是把**层归属**搞错导致的空转。

## 1. 字段名错 → 误判「账号被冻结」

| 项 | 值 |
|---|---|
| 端点 | `POST /api/app/auth/login` |
| 错误写法 | `{"phone": "...", "password": "..."}` |
| 返回 | `401 {"msg":"账号或密码错误"}`（两次，稳定复现） |
| 正确写法 | `{"phone": "...", "loginPassword": "...", "loginType": ..., "deviceType": ..., "deviceCode": ..., "deviceFingerprint": ...}` |
| 返回 | `200` + token |

**误判链**：401 → 「平台清号了」→ 放弃两个已控账号 → 后续所有 App 侧测试结论不可信。
**纠正成本**：翻 `websrc` 里 auth 相关 chunk，grep `loginPassword` 一次即可。

⇒ 铁则：**先定契约，再读文案**。契约来源优先级：浏览器抓包 > SPA bundle 调用点 > 接口文档 > 猜。
⇒ 伴随字段也要抄：有的后端在 `deviceCode` 缺失时同样落回「密码错误」分支。
⇒ 另：本目标的 admin 登录 `Login-*.js` 确认是**明文密码、无客户端哈希**，所以历史 200+ 次失败都是真失败，
   不是「算法猜错」——读一眼 bundle 就能省掉几千次无效请求。

## 2. SVG 明文验证码 → 白做 OCR

`GET /api/app/captcha` 返回 `data:image/svg+xml;base64,...`，解码后：

```html
<svg ...><text x="..." y="..." ...>SCYK</text></svg>
```

字符直接在 `<text>` 节点里，`re.search(r"<text[^>]*>([^<]+)</text>", svg)` 即可，**无需 OCR、100% 准确**。
同一响应还带 `captchaId` ⇒ 注册 / 找回密码可无限自动化，这层防护等于不存在。

判据：`grep -c '<text' captcha.svg` > 0 ⇒ 明文；只有 `<path>` 轮廓才需要 OCR。
（对照：同站坐席端 `/api/agent/captcha` 返回 866 字节 PNG，只能 OCR，实测单次约 40%。）

## 3. AJ-Captcha `/check` 的编码坑 → 误判「参数缺失」

- JSON 提交 → `{"msg":"类型不能为空","ok":false}`（文案说 captchaType 缺失，实际是 **body 编码不对**）
- form 提交 `captchaType=blockPuzzle&pointJson=...&token=...` → `{"data":{...,"result":true}}`

⇒ get / check / verify 三个端点**各自**都要试 JSON 与 form 两种编码。
⇒ `/check` 已 `result:true` 而业务接口仍「验证码已失效」时，**不要重新解滑块**（点位是对的）。
   排查改为：外层 `captchaVerification` 信封格式、token 是否被 check 消费、业务端是否读另一命名空间。
   本案停在这一步：点位通过后仍被业务端拒，叠加密钥/信封猜测无进展，判收益低于成本，收手。

## 4. 短信码校验无锁定 → 能不能爆要算，不是看到无锁就上

- `POST /api/app/auth/send-sms`：**免验证码**，任意号码直接受理（仅按号码限频）
- 校验端：连发 6 个错误码，全程只回「短信验证码错误」，**无锁定、无限速、无二次验证**

可行性由 `码空间 ÷ 实测 rps ≤ TTL` 决定：
- 4 位 @50rps ≈ 3 分钟 ⇒ 6 分钟 TTL 内可覆盖
- 6 位 @5 分钟 TTL ⇒ 不可行，且会给真实机主发骚扰短信（外部副作用）

⇒ 记录缺陷，不投产能。这类「无锁定」写进报告是实打实的高危，但不值得为它烧通道。

## 5. 附：品牌域名数 ≠ 通道数

12 个品牌域名（CT 日志 + 桶里的前端配置 json 枚举）全部映射回 **5 个库**，判据是**锁定倒计时同步**：
同库的域返回同一剩余分钟数，异库各自独立。
其中 2 个是硬 IP 白名单（TCP 源 IP 校验，`X-Forwarded-For` 伪造无效）、3 个按 XFF 判来源可绕。
⇒ 排爆预算前先把通道数算准，否则吞吐预估会高出一倍以上。

## 6. 同批确认的阴性（不要重复投入）

- 后台路由 89 条，新包重建后（`index-Cr_NrAA_.js` → `index-D82VXa43.js`）仍是 89 条、NEW: 0；GET/POST 双扫无角色缺失
- JWT：rockyou + best64 + 61,220 条品牌/年份定向组合 ≈ hashcat `-m 16500` 全灭 ⇒ 随机强密钥，线关闭
- t-io TioAdmin：加盐方案 `MD5("${loginName}"+明文)` 本身是对的（曾有误判），补测 7 个默认账号 × 10 口令（301 次）仍全灭
- 路径归一化（`../`、双斜杠、大小写、编码斜杠）带真 token 全 401/404
- 上传目录：仅 `avatar` 一类前缀，证件图不走该路径，不可列举

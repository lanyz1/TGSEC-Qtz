# 主域打不动时：本地凭据 + 第三方 SaaS 横切

条件：**无 APK、静态 grep 全 0、源站进不去、后台全 IP 墙**。此时唯一还有量的方向是客户端本地状态与嵌入的第三方系统。

## 1. localStorage 明文口令（最快、最稳）

- `loginInfo` = AES-ECB 密文，`login_aes_key` = **同域明文 hex 密钥**（uni-app「记住密码/自动登录」常见实现）。
- 读法：CDP 连**已登录的现有 tab**（`Target.createTarget` 新 tab 无登录态，必读空）→ `Runtime.evaluate` 读 localStorage → pycryptodome `AES.MODE_ECB` + unpad；key 按 hex / utf8、128 / 256 四种组合试。
- 实测解出**手机号 + 明文密码**——可直接复登，也能拿去撞同运营方其他系统。
- 顺序：先 `Object.keys(localStorage)` grep `key|aes|secret|crypt|login|pwd`，再逐个试。别只盯 token。

## 2. chunk 全混淆靠运行时抓第三方入口

- 现象：`grep -E 'https://|/apid/|kefu|chatUrl|serviceUrl|webView' assets/*.js` 全 0（字符串被拆分/编码）。
- 解法：`location.hash = '#/pages/<x>/index'` 逐页导航，每页取：
  - `[...document.querySelectorAll('iframe')].map(f => f.src)`
  - `performance.getEntriesByType('resource').map(e => e.name)` 后按 host 过滤自身域
- 实测产出：客服 iframe（`chat.<主域>/<tenant>/chatlink.html`）+ 一个**被动/主动子域枚举全没抓到**的静态资源域。
- 坑：CDP websocket 被页面导航打断 → 每次导航重连；uni-app 页面无 `<button>` 节点，`querySelectorAll('button')` 恒空，提交靠 `uni-button, .uni-btn` 或页面实例方法。

## 3. 同 bundle hash = 同后端

- `m.13579p.vip` 与 `m.pppay.im` 两个不同收银台域，`/assets/index-8dd73ab9.js` **文件名哈希完全一致** → 同一构建 → 同一后端 `POST /api/base/login`。
- 确认法：两域下同名 hash 文件比 `sha256`；一致即合并字典/端点清单。
- 登录参数事实（同一族）：`{account, password, ct}`，ct = unix 秒；账号 **5–20 位字母数字**；非存在账号统一 `{"code":5,"msg":"数据不存在"}` 无差分；**多传 `captcha` 反而报「验证码只能是6位」** —— 用 `grep -o 'Login({[^}]*}'` 读 login chunk 的真实字段再打。
- 教训：订单里的商户号（`m_id=8008`）**不是登录名**。

## 4. 第三方客服 SaaS = 第二个 PII 库

```
chat.<主域>/<tenant>/chatlink.html → _MICHAT 配置
  → 宿主 mddlink.zixunkefu.cn，cptid = 16 位 hex 租户号
访客窗口 GET /Web/link?cptid=<hex>&d=0 → ~151KB 渲染后 HTML（无 JSON 配置）
坐席后台 web.zixunkefu.net/client/login.html
```

- 坐席登录：**6 位企业号 + 登录名 + 6 位数字验证码**；客户端登录 JS 只传 `{...form, ct}` —— **未绑定 2FA 前 captcha 不校验**。
- 卡点：6 位企业号不在任何前端产物（cptid 是 16 hex，对不上）；`/Web/link` 只回渲染 HTML，grep `accountid|companyid|qyid|[0-9]{6}` 全 0。
- 拿到企业号 + 弱口令 = 整个租户的**客服会话全文**（会员主动发来的身份证、银行卡、验证码）——这是这类平台唯一存 PII 的第三方系统。
- 厂商指纹：`zixunkefu.cn` → IIS 8.5「大连米云科技」（仅 80 营销页）；`mddlink.zixunkefu.cn` → IIS 10 + ASP.NET + 腾讯 EdgeOne。
- 通用化：米多客/53KF/智齿/Udesk/美洽等嵌入客服都是「访客端全开放 + 坐席端强门」，**租户号不在客户端**是普遍设计；别在 loader 混淆码里死磕，转从工单、邮件签名、客服本人、备案信息找企业号。

## 5. CDN 边缘 vs 真源站：看响应头，不看 IP

- CF 后回 `Server: nginx/1.18.0 (Ubuntu)` + 上游风格错误页（403/405）= 请求**已穿透 CF 到真源站**，只是目录不可列。
- 回 `Server: PWS/8.3.1.0.8` + `x-oss-request-id`，或 CNAME `*.kunlunaq.com` = **阿里云 CDN 边缘**，解出多少 IP 都不是源站。
- 纪律：拿到「裸 IP」先 `curl --resolve <host>:443:<ip>` + `/dev/tcp` 双验证；全 timeout 就别当源站用。

## 6. 网关白名单探测：404 状态 + 401 body 的差分

- 未知路径回 **HTTP 404 + body `{"code":401,...}`**（框架 auth filter 在网关之后执行）⇒ 网关**全量转发**到后端的 admin 服务，不是路径白名单；真白名单路径回 200。
- 实测放行：`system/config/list`（200 但 `total=0`）、`system/config/{id}`（`NumberFormatException` → 证明 RuoYi 挂在 `/apid/`）。
- `common/download/resource?resource=/profile/../../../../etc/passwd` 及多级 `../` 变体全 404 ⇒ 网关层挡了。
- 口径：**没有 404 差分 ≠ 有穿透面**，只证明反代到底。

## 7. 脱敏不一致 → 逐级向上 ATO

- `team/teamInfo` 返 `parentUsername` = **上级明文手机**；`team/teamSubordinate?level=<代数>` 返手机**打码**，且不认 `memberId`。
- 利用：任一会话 → `teamInfo` 拿上级明文号 → 常见口令（`123456`）登录 → 再查 `teamInfo` → 再上一层。
- 口令分布：**最上两层独立强口令**，**第三层往下 `123456` 极常见**（leadership 32/32 全中），新上级批命中率 ~20%。
- 限速：约每 2 秒 1 次；连打触发「安全检测 访问频繁3」→ 命中一批就停 30–60 分钟。
- 计数：树节点按 id 全局去重（同一节点从多条上级路径重复回，不去重会虚高约 3 倍）。

## 8. 批量按 id 拉子树必须分批后台

- 185 个命中 id 一次跑 → 420s 超时被杀。
- 正解：4 批 × 50 id，`background=true` + `notify=true`，每批 `timeout 1500` 串行；每批独立输出文件，收尾按 id 去重合并。

## 9. 纯 H5 壳就别找 APK

- 7 条常见 APK 路径全空 + 搜索引擎搜不到 = 纯 H5 套壳。
- 此时 `assets/*.js` 里 `LTAI[A-Za-z0-9]{12,20}|accessKeyId|secretAccessKey|oss-cn|aliyuncs.com` 全 0 命中 ⇒ 云厂商 AK/SK 这条路直接断，别耗。

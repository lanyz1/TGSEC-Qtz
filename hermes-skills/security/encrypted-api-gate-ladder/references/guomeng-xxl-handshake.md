# 国梦资产 X-XL 加密 API 握手（2026-11）

## 面
- 站：`gmxkoci.pdoob.com`（Expo SPA + EdgeOne）
- API：`https://guomeng.zglw-ops.top`
- 头族：`X-XL-*`（具体名以当期 chunk 为准）

## 协议骨架
1. **RSA 公钥**硬编码在 JS；客户端生成 AES session key，RSA 加密上送完成握手
2. **业务 body**：AES-CBC（PKCS 类填充）+ Base64；IV 与 key 派生方式以 chunk 为准
3. **HMAC 签名**：对 path + ts + body 摘要的一类材料；缺签/错签多落 L2/L4 含糊文案
4. **时间戳**：毫秒；窗口紧 → 与 L1 防重放同治：单 Session 单出口

## 客户端落地
- 一个 `Client`：握手一次、复用 ticket；`register/login/user/team/...` 统一走 `call(path, obj)`
- 密钥/常量从 `extract_crypto.py` / `extract_sig.py` 类脚本从 entry+异步 chunk 抽出，**禁止手抄过期常量进技能正文**
- 探针优先：未授权 health/home/config，再 register

## 业务侧注意
- **register 成功常直接带 JWT**；`login` 可能稳定 500「系统处理异常」→ 用注册 token，不要判定「协议挂了」
- 滑块验证码可自动化；邀请码闸见 `invite-code-gate-bypass` 国梦公式参考
- 解包后业务码以 JSON `code/message` 为准，HTTP 200 无信息

## 与 dzzznr 栈对比
| | dzzznr/front-api | 国梦 X-XL |
|---|---|---|
| 包层 | RSA→b64→32B AES，encrypt-key 双向 | 显式握手 ticket + 请求侧 AES + HMAC |
| 框架味 | Spring/Sa-Token 文案 | 自研/中台味 `10007`/`20020` |
| 注册 | 要验证码+邀请码 | 滑块+邀请码，JWT 直出 |

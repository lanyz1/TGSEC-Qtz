# 访客型客服 widget 的入口与双活对象越权验证

适用：站点右下角客服/IM widget（自研 `kefu-im` 类、或白标 IM）。它的公网面通常比管理端宽松，常是唯一未授权入口。

## 1. 从官网找到真正的加载链

```
主页 → grep 'kefu\|glwkf\|im\|chat' index.html      # 拿 chat.js 相对路径
GET /widget/chat.html?appKey=<32字符>                # 302 后的真实 landing
GET /widget/assets/chat-<hash>.js                     # 6~70KB 的 bundle
```

短链入口形如 `/c/<8位>` → 302 → `/widget/chat.html?appKey=...`。appKey 是**公开的**（写在 widget 地址里），不是秘密。

## 2. 建立访客会话

```
POST /im/api/public/session  {"appKey":"<32字符>","visitorUid":"<可自造>"}
→ {"code":0,"data":{"token":"<JWT>"}}
```

- `{"code":10007,"message":"咨询入口不存在或已停用"}` = appKey 过期/入口下线，**不是路径错**。回页面重新抄一个。
- 访客 JWT 很短（~200 字节），claims 含 `iss/typ/tid/vid/cid`：`vid` 是自增 visitorId，`tid` 租户，`cid` 渠道。
- 有 `/uploads`、`/tickets`、`/leave-messages`、`/kb` 就都探一遍；上传常只收图片且落独立 COS 域，XSS 基本无望。

## 3. 双活对象越权（唯一可信的证法）

猜 id 拿到的 `10007 会话不存在` 区分不了「不存在」和「不是你的」。做法：

1. 用两个不同 `visitorUid` 建 A、B 两个 session，各发一条消息，拿各自 `conversationId`。
2. A 的 token 读 B 的 conversationId / messages / ticket / 附件 URL。
3. 全回「不存在/无权」→ 服务端按 vid 过滤，BOLA 不成立，写结论。
4. 任一条 200 且回 B 的内容 → 确认越权，立刻取证明（消息 id、时间、内容摘要）。

## 4. 控制台在哪

widget 只服务访客；客服工作台通常在别的路径或别的域。`/im/`、`/agent`、`/workbench`、`/kefu`、`/console`、`/dashboard` 逐一并配合 `crt.sh` 子域枚举。**管理台不在公网也是结论**，写进报告，别反复扫。

## 5. JWT 处理

访客 JWT 是 HS256（签名 32 字节）就上 hashcat `-m 16500` + rockyou，同时跑 `alg:none`。密钥不在字典且 alg 校验严格 → 这条线转「靠服务端缺陷」而不是「靠伪造」。

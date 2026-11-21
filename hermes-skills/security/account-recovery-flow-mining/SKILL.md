---
name: account-recovery-flow-mining
description: "Use when 忘记密码/账号找回 exists; mine it for PII leak."
version: 1.0.0
tags: [pentest, auth, account-recovery, oracle, pii]
---

# 账号找回流程：把「忘记密码」当独立攻击面挖

找回流程是少数**免登录、免 token、直接问服务端「这个人在不在」**的入口。
绝大多数实现只校验「用户名存在」，然后把本该只给自己看的东西（充值金额、钱包地址、绑定手机/邮箱掩码）
**回显给任何会打字的人**。

**触发**：目标有「忘记密码 / 找回账号 / 密码重置」入口；或已拿到 bundle 想找免登录数据面。

**边界**：本卡只做「读」——枚举、判存在、抄回显。真正改密码要看 §4 的成本判断。

## 1. 先把「找回方式」全枚举，每种是独立的面

点开「忘记密码」不要只看第一种。实测一次给出四条互不相干的路径：

| 方式 | 通常要什么 | 价值 |
|---|---|---|
| 密保问题找回 | 预设问题答案 | 答案常在注册页/个人信息页回显 |
| **绑定地址充值找回** | 用户名 → 历史充值金额/地址 | **最高：免登录吐资金数据** |
| 账号找回 | 邮箱/手机号 | 存在性 oracle |
| 解除谷歌验证 | 用户名 + 审核材料 | 绕过 2FA 的入口 |

## 2. 不读 bundle 蒙，直接 hook 真页面抓真接口

bundle 里 `url:"/api/..."` 几百条，找回流程只有 3–5 条，猜很慢。用真浏览器打开「忘记密码」，先 hook 再点：

```javascript
window.__reqs = [];
const of = window.fetch;
window.fetch = function(...a) {
  try { window.__reqs.push({u:(a[0]&&a[0].url)||String(a[0]), body:a[1]&&a[1].body}); } catch(e){}
  return of.apply(this, a);
};
const oo = XMLHttpRequest.prototype.open, os = XMLHttpRequest.prototype.send;
XMLHttpRequest.prototype.open = function(m,u){ this.__u=u; return oo.apply(this, arguments); };
XMLHttpRequest.prototype.send = function(b){ try{ window.__reqs.push({u:this.__u, body:b}); }catch(e){} return os.apply(this, arguments); };
```

填值要用原生 setter 再派发事件，否则 React 受控组件不认：

```javascript
const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
setter.call(input, 'testuser123');
input.dispatchEvent(new Event('input', {bubbles:true}));
input.dispatchEvent(new Event('change', {bubbles:true}));
```

## 3. 看第一步回什么——回显即泄漏，差异化即 oracle

正常实现只该回「是/否」。实测一个 `POST /api/reset_pws/recharge/info` 只收 `{"username":"x"}`，回：

```json
{"u_amount":"17.80","t_amount":"33.87",
 "address":"TWbXb7D8oFu9f32bJrffQxC5eQ84oFcCuG",
 "user_address":"TQ***R8","ttl":600}
```

**免登录、无 token、无验证码**，任意 6–18 位用户名直接吐：充值金额（双币种）+ 平台收款地址 + 用户钱包地址（打码）。
既是**未授权 PII 泄漏**，也是**账号存在性 oracle**。

### 3.1 响应三态 → 账号状态机

| 响应 | 含义 |
|---|---|
| 带金额字段 | **真实用户 + 有充值记录**（最高价值） |
| `{"code":40059,"message":"用户没有绑定地址"}` | 账号存在，未绑地址 |
| `{"code":40000,"message":"用户不存在"}` | 无此账号 |
| `{"code":40000,"message":"用户状态异常"}` | **账号存在但被禁用** |
| `{"code":40000,"message":"登录名长度必须是6至18位之间"}` | 格式不符——见 §3.2 |

### 3.2 长度/格式规则会制造假阴性（必读）

**「用户不存在」可能只是长度不合规，不是账号真的不在。**

实测：`admin`（5 位）→ `用户不存在`；换成 `admin888`（8 位）→ `用户状态异常`（即账号存在）。
只看第一条会得出「没有 admin 账号」的错误结论，进而放弃整条线。

**做法**：先故意发一条**显然不合规**的（1 位 / 30 位 / 纯符号），逼出格式错误文案，把规则钉死，
再按规则构造候选重测。规则通常写在注册页的 `maxlength`/`pattern` 或前端校验函数里。

### 3.3 限速

连续请求约 20 次后被 `{"detail":"Too Many Requests"}` 拦住。批量枚举降到每 3–5 秒一条，
并把出口 IP 与目标账号的失败计数分开记账（找回流程的节流常是 IP + 目标双维度）。

## 4. 第二步的验证物决定「能不能接管」

走完第一步看第二步要什么，**不要先高兴**：

| 第二步要 | 结论 |
|---|---|
| 短信/邮箱验证码 | 需控制邮箱/短信——看 §5 能不能给自己发信 |
| **「对应的转账记录」** | 要真向平台地址转账才能过 ⇒ **不是零成本接管**，只能算数据泄漏 |
| 旧密码 | 等于没漏洞 |
| 无（直接设新密码） | **完整账号接管**，立刻落地取证 |

实测那条 `recharge/verify` 回「没有查询到对应金额的转账记录,若刚转账完,可稍等几秒再试」。
报告里写清楚：**这是数据泄漏，不是接管**，不要混口径。

## 5. 免登录发信接口 = 邮件轰炸 + 钓鱼投递面

找回流程旁边常挂一个无鉴权发信接口：

```
POST /api/users/i/no_login/send/email  {"email":"任意@邮箱"}
→ {"code":200,"message":"邮件已发送"}
```

- 无 token 无登录，任意收件人；
- 同邮箱 100 秒冷却（`验证码已存在,请100秒后重试`）——验证码进 Redis 且 TTL 固定；
- 发件人为平台官方域名 ⇒ 钓鱼邮件可过发件人直觉检查。

顺手确认 `type`/`email_type` 换值是否切换模板（bind / reset / login / forget）。

## Pitfalls

1. **拿「用户不存在」直接收工**（§3.2）。先逼出格式规则；长度不对时那句「不存在」是假阴性。
2. **把数据泄漏写成账号接管**。第二步要转账/旧密码/验证码时，口径只能到「未授权用户数据读取」。
3. **只看 HTTP 状态码判鉴权**。同站常见 200 + 业务码；必须匹配 `code` 与文案。
4. **只用假用户名测一次就下结论**。假名只证明接口活着；要拿真实用户名（公开排行榜/邀请页/客服会话）才能判存在性。
5. **忽略 `ttl` 字段**。回显里的 `ttl:600` 是第二步验证窗口，说明服务端已为该用户名建了会话态。
6. **把「找回方式」当一个面**。四种方式是四个独立接口，密码逻辑与限速各自独立，逐个测。
7. **枚举时只靠字母数字字典**。真实用户名常是手机号/拼音/生日组合；先拿到一条真实用户名（从公开接口）再推命名习惯。

## 取证口径

- 每条命中记：用户名、返回的全部字段、UTC 时间、出口 IP。
- 打码字段保持原样（`TQ***R8`），**不要试着还原**——那是另一个洞，不在本卡。
- 报告分节：「未授权用户数据读取（N 条）」「账号存在性 oracle」「免登录发信」，不要混成一条。

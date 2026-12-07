# 输入形态证伪 + 白标舰队构建差分（2026-10 实测）

两个问题共用一套方法：**同一个请求，只改一个维度，看服务端行为是否变化**。
变 = 该维度进了契约；不变 = 该维度被忽略，可以永久从测试面里划掉。

---

## 1. 输入形态矩阵：服务端到底 honour 哪些输入

### 1a. 反序列化/旁路矩阵（针对「服务端硬遮罩」类断言）

场景：列表接口恒回 `137****2028`，而同一条响应里又有 `showUsername` 明文（仅本人可见）。
最容易上头的两个方向：伪造成内部/可信 IP、换客户端平台。**两个都试，但只试一轮、矩阵化、跑完结案。**

| 轴 | 取值 |
|---|---|
| `platform` 类参数 | `h5 app android ios web pc applet mini wx admin module saas native 空` |
| 信任 IP 头 | `X-Forwarded-For: 127.0.0.1` / `10.0.0.1` / 三段链、`X-Real-IP`、`X-Client-IP`、`True-Client-IP`、`Forwarded: for=127.0.0.1`、`CF-Connecting-IP`、`X-Originating-IP`、`X-Remote-IP`+`X-Remote-Addr`、内网 `192.168.1.1`、`Host: localhost`、okhttp UA |

判定用**金丝雀**：拿头号账号/已知遮罩值那一条，任一格出现 `^1\d{10}$` 或真名无 `*` 即命中。
实测 182 组合 **0 命中** ⇒ 遮罩是序列化函数无条件套的，与调用方 IP/平台/UA 无关。
**报告措辞写「已证伪」而不是「没找到」**；此后任何「换个头再试试」都是重复劳动。

可直接跑：`scripts/input_shape_matrix.py`。

### 1b. ID 型参数被忽略 ⇒ 端点只认 token

`?id=1`、`?userId=1`、`?uid=1000`、`?friendUserId=<别人>` 全部恒回调用者本人数据（或恒回空表）。
三条推论，一次拿到：

1. 没有 BOLA —— 不是「鉴权没做好」而是「参数根本没进查询」；
2. **注入面为 0** —— 参数不落 SQL，不用再试引号；
3. 这类端点不可能是数据导出渠道，别再围着它转。

### 1c. 强类型网关的 CODEC 报错 = 注入判死（最快判据）

gRPC-gateway / protobuf 生成的 Go 服务，路径参数在**绑定层**就被 `strconv.ParseInt` 解掉：

```
GET /v1/x?friendUserId=1' and '1'='2
{"code":400,"reason":"CODEC","message":"parsing field \"friendUserId\":
  strconv.ParseInt: parsing \"1' and '1'='2\": invalid syntax"}
```

看到 `reason:"CODEC"` + `strconv.ParseInt|ParseFloat|ParseBool` ⇒ **任何字符型 payload 都到不了业务逻辑**，
SQLi/命令拼接/模板注入在参数上全部判死，直接换面。不要再花时间试 `\u` 变体、宽字节、二次编码。

---

## 2. 白标舰队构建差分：同一套代码的不同编译

白标/杀猪盘家族一台机器上常跑几十个租户 API（各自独立域名、同一套代码）。
**判断哪家是旧构建 = 找到没打补丁的那家**。四个不用登录就能拿到的指纹：

### 2a. 错误文案指纹（最廉价）

同一端点，不同租户回的字符串不一样：

| 现象 | 含义 |
|---|---|
| `{"message":"token異常"}` | Go 自研中间件，繁体错字 = 主构建 |
| `{"message":"token异常"}` | 同上，简体分支 |
| `{"message":"Couldn't handle this token: ParseToken"}` | **Echo/golang-jwt 标准中间件** ⇒ 另一个代码分支，优先单独测 |
| `{"message":"請輸入密碼"}` vs `请输入密码` | 繁体/简体两套语言包，常对应不同部署批次 |

四家回四种文案 = 四条独立构建线，逐条测而不是当同一目标。

### 2b. 加密 key 差分：用「报错阶段」判断 key 对不对

注册/登录密码走 AES-CBC 信封（`#PWD_BROWSER:<ts>:<b64(iv+ct)>`）时，
**同一份密文打到不同租户，报错位置就泄露了 key 是否一致**：

| 回包 | 含义 |
|---|---|
| `REGISTER_PASSWORD_EMPTY` / `请输入密码` | 字段没绑上（多为漏了必填伴侣字段，如 `payPassword`） |
| `PASSWORD_VALID_ERROR / 密码中必须出现数字、大写字母、小写字母` | **key 不对** —— 解出乱码，过不了强度校验 |
| `CAPTCHA_ERROR / 验证码错误` | **key 对** —— 密码已解出并通过校验，卡在下一道 |
| `REGISTER_ACCOUNT_INVITE_CODE_ERROR` | key 对 + 验证码对，卡在邀请码 |

所以「密码报格式错」不是自己写错了加密，而是**这家租户换了 key**。

### 2c. 邀请码 / 租户隔离

- 邀请码**按租户独立**：A 家的码在 B 家一律 `邀请码不存在`。别拿一个码横扫全舰队。
- 校验顺序实测：`验证码 → 邀请码 → 账号是否存在`。想用邀请码当无副作用 oracle，必须先过每张验证码。
- 同一手机号在 A 家 `账号已存在`、在 B 家继续往下走 = **用户表不共用**，跨租户登录不通。

### 2d. 主机是不是真 API：S3 桶伪装成租户域名

同一个 apex 下几十个子域，一部分根本不是 API 而是对象存储的自定义域。判据：

```
GET https://x.ywhbet.cn/v1/user
400 <?xml version="1.0"?><Error><Code>InvalidArgument</Code>
    <Message>Unsupported Argument</Message>
```

返回 **S3 XML 错误**（`InvalidArgument` / `UnsupportedArgument` / `NoSuchKey` / `AccessDenied`）
而不是 JSON ⇒ 这是一只桶。接下来只有一件事值得做：试匿名列目录
`/?list-type=2&max-keys=20`，看 `AccessDenied` 还是 `LIST200 + <Key>`。
实测一舰队 11 只桶全 `AccessDenied`，只有图床那只公开 —— 当批次如实写「存储面已证伪」。

---

## 3. 舰队扩面：被动 DNS 要多源

`crt.sh` 只覆盖**签过公开证书**的名字，管理后台常不在里面。
同一 apex 三家被动 DNS 的产出可以差一个数量级：

```
rapiddns       0
OTX (alienvault) 0
hackertarget   41   <- 只有它出结果
```

所以「某源返回 0」不等于「这个 apex 只有主域」。顺序：`crt.sh` → `hackertarget`
(`api.hackertarget.com/hostsearch/?q=<apex>`) → `rapiddns` → `OTX`，
任一源出结果就用结果去**反推更多 apex**（新 apex 再跑一轮），两轮常能从 45 台扩到 80+ 台。

把全量结果落盘成 `hosts.txt`，再统一跑「首页标题 + 一个鉴权端点」两列矩阵，
一眼就能分出：API / 桶 / 静态前端 / 宝塔默认页（`恭喜，站点创建成功！`）/ EdgeOne 拦截（567）。

---

## Pitfalls

- 矩阵跑完就结案，**不要拆成零散请求**重复跑同一维度。
- `reason:"CODEC"` 是绑定层，不是业务层报错——别把它当「参数格式提示」去修 payload。
- 白标舰队里「同一份 JS hash + 同一字节数」= 同一前端构建；但**后端 key/邀请码仍可能按租户不同**，前端同构不能推后端同构。
- 默认页 `恭喜，站点创建成功！`（宝塔）出现在根路径时，不代表站点空——API 在 `/v1/*` 上通常还活着。

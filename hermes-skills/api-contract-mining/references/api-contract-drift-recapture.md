# 契约漂移重取证（API Contract Drift Recapture）

## 症状表

| 旧请求 | 新风控的实际行为 | 误判 |
|---|---|---|
| `{captchaId, captchaCode}` | 字段名已换成 `{uuid, code}`，未知字段静默丢弃 → `401 CAPTCHA_EMPTY` | "验证码服务挂了" / "我们被墙了" |
| `{username, password}` | 新增必填 `callingCodeId` → `401 CALLING_CODE_EMPTY` | "登录接口改了鉴权" |
| 旧签名参数 | 签名参与字段变了 → `SIGN_ERROR` | "密钥轮换了" |

共同点：**报错是 `*_EMPTY` 或 `*_MISSING`，不是 `*_INVALID`** —— 服务端根本没收到的字段，只能用「名不对」解释。

## 快速判版：主包 hash 变没变

```bash
curl -s https://TARGET/ | grep -oE '/assets/index-[A-Za-z0-9_.-]+\.js'
# 记下 hash 与字节数。半小时后再取一次：
curl -s -o /tmp/i.js -w '%{size_download}\n' https://TARGET/assets/index-<hash>.js
```

hash 变 = 改版，**停下所有脚本**，先重取合约再重跑。hash 没变 = 服务端行为变化（风控/灰度），转头查 header/UA/版本号参数。

## 从 bundle 抽精确合约

Vite/webpack 生产包里，每个端点通常是一行模块定义，形如：

```js
An = e => $(\'/v1/refresh-token\', { params: e })
const Sn = e => $({ url: \'/v1/login\', method: \'post\', data: e })
```

定位手法（2MB 单行 JS，`grep -o` 会回溯爆炸，必须用 python 定点）：

```python
s = open('assets/index-<hash>.js', encoding='utf-8', errors='ignore').read()
for path in ['/v1/login', '/v1/captcha']:
    i = s.find(path)
    while i != -1:
        print(repr(s[max(0, i-300):i+300]))   # 往前往后各 300 字符看调用形态
        i = s.find(path, i+1)
```

再看字段名：搜 `name:"` / `label:"` / `placeholder:"` 附近的 `key`，或者直接搜旧字段名的邻居 —— 换名往往是**顺序不变、名字全换**，旧字段在新包里的位置能反推出新名字。

```python
import re
for m in re.finditer(r'name:\s*"(\w+)"', s):
    print(m.group(1))
```

## 验证

- 旧字段 → `*_EMPTY`
- 新字段 → `200 {code:0/200, data:{token...}}`
- 同一个账号密码不变，只改字段名 ⇒ 结论成立：**漂移，不是凭据错**

## 附带影响（别漏）

- 验证码对象结构换了 ⇒ OCR 脚本的取图路径也要改（`b64s` → `base64`，或 `captcha_img` 里的 `data:` 前缀截取）
- 登录成功后 token 的 header 名可能换（`token` → `Authorization` → `user-auth`），用新包里的 interceptor 确认
- 改版当口旧接口可能仍灰存一段时间（`404` vs 新的 `200`），别把灰度当结论
- 运营方热更通常是**白天在线时**，也是取证窗口：主包 hash + 修改时间可佐证"实时运维"

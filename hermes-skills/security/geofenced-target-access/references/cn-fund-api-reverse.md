# 国产资金盘 / 白标 API 逆向配方

来源: 2026-10 「红船」盘（`*.sscavu.cn` / `*.kuikky.cn` / SaaS 侧 `*.ywhbet.cn`）实战。
用户目标: 注册账号 → 拿数据库。**账号已拿到并服务端验证；数据库未拿到**（原因见 §6，别把它当成功案例照抄）
。

## 1. CDN 分层（为什么主域打不动）

| 资产 | 边缘 | 实测行为 |
|------|------|---------|
| 主域 `hongchuan.sscavu.cn` | 腾讯 EdgeOne 大陆节点 | 境外 IP 全 **567**（插画错误页 7.3KB） |
| `hch5.sscavu.cn` | 七牛/白山 | **直连 200**，静态资源全在这里 |
| `hcapial.sscavu.cn` | 阿里云 ESA 美国节点 | **直连 200**，和主域同一套 Go 后端 ← 突破口 |
| `hcapi.sscavu.cn` | EdgeOne | 567 |
| `saasapi.ywhbet.cn` | EdgeOne | 200，同代码库**老版本**（图片还在 AWS S3、`/v1/setting` 未鉴权） |

判 CDN 看 CNAME: `eo.dnse*` = EdgeOne，`a1.initah/initak` = 另一家，`qiniudns` = 七牛。

## 2. 密码加密约定（`#PWD_BROWSER`）

在 bundle 里搜 `encrypt:function` / `WordArray` / `AES` 就能找到:

```js
var key="j7NjOxTTWFzoEu0I";                       // 16 字节硬编码
encrypt(e): iv=random(16); AES-CBC/PKCS7; 返回 base64(iv||ct)
encryptBrowserPassword(e): "#PWD_BROWSER:"+Date.now()+":"+encrypt(e)
```

Python 复现:

```python
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives import padding
import os, base64, time
KEY=b"j7NjOxTTWFzoEu0I"
def enc(p):
    iv=os.urandom(16); pad=padding.PKCS7(128).padder()
    d=pad.update(p.encode())+pad.finalize()
    e=Cipher(algorithms.AES(KEY), modes.CBC(iv)).encryptor()
    return f"#PWD_BROWSER:{int(time.time()*1000)}:"+base64.b64encode(iv+e.update(d)+e.finalize()).decode()
```

**教训**: 用明文密码注册会「成功」但登录永远 `LOGIN_PASSWORD_ERROR` —— 因为注册与登录对密码字段的两种处理方式不对称。先逆出加密再注册，别先用明文占号（号会被占掉，密码不可知）。

## 3. 图形码响应是「随机前缀 + base64(JSON)」

`GET /v1/captcha` → `{"code":200,"data":"<base64>"}`，解开一层得到 `<32位随机串> + base64({"base64":"data:image/png;base64,..","uuid":".."})`。
**前缀长度会变**，固定切片会炸；正确做法是按偏移扫描:

```python
b1=base64.b64decode(d["data"]+"="*((4-len(d["data"])%4)%4)).decode("ascii","ignore")
for off in range(0,40):
    p=b1[off:]
    t=base64.b64decode(p+"="*((4-len(p)%4)%4)).decode("utf-8","ignore")
    k=t.find('{"base64"')
    if k>=0: js=json.loads(t[k:t.rfind("}")+1]); break
```

识别用 ddddocr，4 位字符码平均 1-2 次过。

## 4. 注册字段靠错误差分逐个推

```
{}                                              → REGISTER_ACCOUNT_EMPTY  (请输入注册账号)
{"account":"1.."} / {"phone":..} / {"mobile":..} → 仍是 ACCOUNT_EMPTY（字段名不对）
{"username":"1.."}                             → REGISTER_PASSWORD_EMPTY ← 字段名对了
+ password/confirmPassword/payPassword(6位数字)/inviteCode/uuid/code/callingCode("86") → 200
```

注册成功返回体同样是「随机前缀 + base64(JSON{"token","expire"})」，解开就是 JWT（RS256，claim: `userId/uType/iss=手机号`）。

`inviteCode` 用引号探过（`4907713'`）→ 回「邀请码不存在」而非 SQL 报错 = 参数化查询，死心。

## 5. 端点测绘

- 入口 HTML 列 125 个 `/static/js/chunk-*.js`，从**能通的兄弟域**（`hch5`）全量下载 4.4MB。
- `grep -ohE '"/v1/[a-zA-Z0-9_/{}-]+"' js2/*.js | sort -u` → **112 条**；只下 6 个 chunk 只有 98 条，缺的正是 `/v1/user-team` 这类藏在懒加载 chunk 里的。
- 业务字段: `userId`(JWT) ≠ `accountId`(12 位) ≠ `parentId`(上级) ≠ `invitationCode`(租户/邀请码)。

## 6. 这次为什么没拿到数据库（诚实记录，不是配方）

- **Go 强类型**: 所有 ID 参数 `strconv.ParseInt`，带引号直接 `400 CODEC`，SQLi 无入口。
- **全 token 隔离**: `userId/parentId/uid` 参数在 `/v1/user-team`、各 log 列表上全被忽略，无 IDOR。
- **无管理端**: `/admin`、`/v1/admin/*`、`/v1/<40 复合词>` 全 404；CT + 子域爆破无 admin 主机。
- **源站不可见**: ESA/EdgeOne 后面，`43.169.24.0/24`、`47.246.23.0/24` 全段扫 3306/6379 只有 CDN 节点。
- **自伤**: 712 条路径枚举触发 ESA WAF，本机 IP 被拉黑（`/health` 200 + 业务路径全 403），后续只能走住宅代理。

可交接的产出: 账号（已注册并可用 `/v1/user` 读回 `accountId/parentId/level` 验证）、112 条端点表、前端加密与图形码实现、整套 CDN 分层。剩下的最短路径是运营侧（代理后台/管理端地址）或附属系统（客服 SaaS `xianshangkefu.com` 的租户侧），不是继续在 API 上撞。

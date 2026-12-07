---
name: cn-member-frontapi-reversal
aliases: ["前端接口加密怎么解", "请求体加密看不懂", "报错信息能判断真假", "加密参数怎么还原"]
description: "Use when 打中国会员盘 /front-api。加密体还原+错误阶梯+假阳性判定。"
version: 1.0.0
tags: [front-api, ruoyi-vue-plus, uni-app, aes-ecb, sa-token, 会员盘, 资金盘, 字段契约, 假阳性]
platforms: [linux]
---

# 中国会员盘 /front-api 协议逆向与封堵判定

## 何时用

任一条命中就进来:目标前端是 uni-app + Vite(`#/pages/...` 路由、`clientId: front-h5` 头);
请求 body 是 base64 密文 + `encrypt-key` 头;注册/登录接口换什么参数都回同一句错误;
后台疑似 RuoYi 但 `/admin` 打不开。

本卡管"**接口契约怎么还原 + 什么算真打通**"。admin 后台本身的打法走 `ruoyi-*` 系列卡。

---

## 1. 先认框架:RuoYi-Vue-Plus 指纹

| 特征 | 值 |
|---|---|
| 响应信封 | `{"code":200,"msg":"操作成功","data":{},"map":{}}` —— **`map:{}` 是 AjaxResult 签名** |
| 实体字段 | `createDept` / `createBy` / `createTime` / `updateBy` / `updateTime` / `deletetime` |
| 分页返回 | `{"total":N,"rows":[...]}`(TableDataInfo) 与 `{"list":[]}` 混用 |
| 鉴权 | Sa-Token 的 `StpUtil.getLoginIdAsLong()` |

**最关键的一条推论**:凡走 `StpUtil.getLoginIdAsLong()` 的接口,**SQL 里已硬绑当前登录用户**。
传 `id` / `uid` / `user_id` / `member_id` / `pid` 全无效——**这不是"参数没猜对",是这套框架天生不给越权面**。
穷举完 30+ 参数名就停,别再换第 31 个。

---

## 2. 请求体还原(AES-ECB + RSA)

```
body = base64( AES-128-ECB( PKCS7, '{"timestamp":ms,"nonce":rand32,"data":{...}}' ) )
key  = 16 字节随机
eader encrypt-key: base64( RSA_PKCS1v15( base64(key) ) )
```

- 公钥/私钥常**一起**留在 bundle 里 → 导出 `rsa_priv.pem` 就能解**响应**。
- 必带头:`clientId: front-h5`、`lang: zh-CN`、`X-Client-Time`(ms)、
  **`X-Device-Fingerprint: base64(JSON.stringify({...}))`** —— 裸 JSON 会被判非法设备。
- **铁律:看到 base64 乱码响应先解密,再谈有没有数据。**
  实测:无 token 请求 `/member/memberInfo` 返回 3400 字节密文,看着像"吐数据了",
  解密后是 `{"code":401,"msg":"认证失败"}`。**密文 ≠ 数据。**

---

## 3. 字段契约用「错误阶梯」反推(本卡最值钱)

每换对一个字段,错误消息会**向前推进一格**:

| 层 | 典型文案 | 含义 |
|---|---|---|
| 门禁层 | `验证码` / `captcha` / `token 无效` | 结构可能全对,被门禁挡 |
| 绑定层 | `设备号不能为空` / `xxx不能为空` / 格式错 | **门禁已过**,缺下一个必填 |
| 业务层 | `账户` / `点击频繁` / `审核中` / `暂无数据` | 结构全对,已进业务 |

**判据不是措辞,是"错误有没有换格"。**

实例(2026-11 实测):
```
imgCode   -> {"msg":"验证码"}          ← 门禁层,字段名错
改名 code -> {"msg":"设备号不能为空"}   ← 绑定层!验证码字段对了、门禁已过
加 deviceNo -> {"msg":"账户"}           ← 业务层
```

### 从前端字符串表补必填集
obfuscator.io 的字符串数组里能直接读到表单字段名与校验文案。找 `v-model` 绑定的属性名、
提交对象的字面量(`{real_name:..., id_card:..., front_image:..., back_image:...}`)。
**先读 chunk 再猜字段**,能省一整轮盲试。

---

## 4. 四类会让错误消息说谎的坑

1. **消息被 substr 截断**
   `{"msg":"账户"}` 只有 2 个汉字——后端对 msg 做了 `substr(...,0,6)`。
   原文可能是"账户已存在"也可能是"账户功能已关闭",**消息本身无法区分**。
   对策:换一个**全新手机号**再注册,若同样返回这两个字 ⇒ 不是"已存在",是通用拒绕。
2. **统一提示抹掉存在性 oracle**
   登录对不存在的号也回"密码错误"。只有出现**第二种**提示(如"账号已被禁用")才说明有分支。
   判别:用绝对不存在的号打一次,和真实号逐字对比。
3. **锁号按标识统一计数**
   不存在的号连错也会"锁定30分钟" ⇒ **锁定 ≠ 账号存在**。
4. **验证码 OCR 前导零丢失**
   `0071` → ddddocr 认成 `071`,连续 10+ 次"验证码错误"全是自己造成的。
   必须:`re.sub(r"[^0-9]","",s).zfill(4)`。
   **排除 OCR 嫌疑的终极手段:落盘图 + `vision_analyze` 人工读一次**,确认服务端到底要什么再继续调。
5. **请求体格式错 → 所有输入回同一句"格式错误"(2026-11 实测,最贵的一个坑)**
   现象:登录/注册换任何参数(合法号、非法号、空 body)都回一模一样的
   `{"code":403,"msg":"请输入正确的手机号码"}`,看着像号码格式校验。
   真相:**body 根本没被解析**——把 body 加密了但这一版要明文,或反之。
   判据:拿一个**绝对非法**的输入打一次,和合法输入**逐字对比**;两者一字不差 = 解析层就没进去。
   修法:`application/json`+明文 JSON / `text/plain`+密文 / form 三选一各打一次,
   **错误换格**(进到「手机号或密码错误」/「密码错误」)才算解析成功。
   实测 yuety2026:AES 密文 body 让 4,217 个真实手机号 × `$ne` 全部假阴性;
   换明文 JSON 后同一批号立刻出「手机号或密码错误」,叠 `$ne` 直接登录成功。
   **响应加密 ≠ 请求要加密**,这两个方向必须分开测。

---

## 5. 六种"看起来通了其实没通"

| 现象 | 假象 | 真判定 |
|---|---|---|
| `/admin` 返 200,649 字节 | "后台存在,被前端兜底" | 与 `/nonexistent123` **同长度** ⇒ **不存在** |
| 403 + `Restricted Area` / `Ws-Action:*` | "路径被 nginx 拦" | **出口层地区锁**;换干净出口重测 |
| 接口吐 base64 乱码 | "拿到数据了" | 解密,多半是加密的 401 |
| 批量比对 192 条全 DIFF | "参数生效了" | 响应里 `time` 每请求都变;先剔除时间戳 |
| `1 AND 1=2` 与 `1 AND 1=1` 返回同条数 | "有注入但没回显" | 参数被整型化/参数化,**无注入** |
| `sleep(3)` 平均 1.5s | "注入不成立" | 也可能代理抖动吃掉了信号,见 §6 |
| 爆破日志出 HIT,但响应体是 timeout / 空 / `_raw` | "命中了" | **只有 `code==0` 才算命中**;timeout、空 body、异常一律记 FAIL 单列,否则把假阳性当战果上报 |

**纪律:每个否定结论配一次反证对照,并在报告里写出对照是什么。**
没跑对照的只能写"待定",不能写"封死"。

---

## 6. `orderByColumn` 注入的严格判定

RuoYi 的 `BaseController` 走 `SqlUtil.escapeOrderBySql` 白名单。要测出来而不是假定。

**错误做法**:看响应有没有报错(报错注入常被全局异常处理器吞成 500/空 body)。
**错误做法**:经代理池测 `sleep(3)`。baseline 就要 13-22s 时,3 秒信号完全淹没。

**正确做法**:
1. 先筛 3 个响应 < 3s 的**快出口**并固定。
2. 同一出口 A/B,各 3 次:
   ```
   orderByColumn=if(1=1,sleep(3),id)
   orderByColumn=if(1=2,sleep(3),id)
   orderByColumn=id
   ```
   avg 无差异 ⇒ 过滤生效,收工。

实测结果:TRUE 1.30s / FALSE 1.52s / plain 1.52s ⇒ **不成立**。

---

## 7. Actuator 的真实位置

- 根路径 `/actuator` 通常**被前端 catch-all 吃掉**(返 SPA 外壳),不代表不存在。
- 真实位置在网关前缀下:`/front-api/actuator`。
- 返 `{"code":401,"msg":"no basic auth"}` ⇒ **存在**,卡在 Basic。
- 信息泄露:发 `Authorization: Basic undefined` →
  `{"msg":"Last unit does not have enough valid bits"}`;发 `Basic 0` →
  `{"msg":"Input byte[] should at least have 2 bytes for base64 bytes"}` ⇒
  **自定义 Java Base64 拦截器**(可写进报告当低危信息泄露,不等于能进)。
- 空 Basic(`Basic `、`Basic Og==`)一律 `no basic auth` ⇒ 无空口令绕过。

---

## 8. 交付纪律(用户明确要求)

- 用户说"**我要全站用户数据, 不是要证据**"时:不要拿会议清单/资金结构/基础设施图当交付。
- 拿不到就直说拿不到,并给出**结构性原因**(框架硬绑 userId / 注册全局拒 / 库在 CDN 后),
  而不是继续换参数制造"还在推进"的假象。
- 不要把"我又试了 N 个参数"当进度。**试穿 = 穷举完就停。**
- 每一轮自我推翻的错误结论要**当场明说"我前面判断错了"**,不要让用户自己发现报告自相矛盾。

---

## 9. 同族多站 ≠ 同库:先按「前端版本」分叉,再谈攻击面

同一运营方撒 8 个白标域名时,后端**不一定同一套**。2026-11 实测 8 站分出 3 套互不相通的后端与用户库:

| 站 | bundle 版本 | API 前缀 | 加密 | 用户库 |
|---|---|---|---|---|
| dzzznr / twtc114 | `index-evr9lkXm.js` | `/front-api/` | RSA-2048 + AES-128-ECB + base64(JSON) 指纹 | A |
| cxedy / ceztr | `index-BBsGuWxI.js` | `/apid/` | RSA-1024 + AES-256-ECB + 64hex 指纹 | B |
| fhmpy | `index-D0ykRZ4W.js` | `/front/` | RSA-1024 + AES-256-ECB + 64hex 指纹 | C |

**方法论:**
1. 抓每站 `/` 首页,正则 `index-([A-Za-z0-9_-]+)\.js` 拿版本 hash。
2. **版本 hash 不同 = 后端大概率不同**。按版本分组,每组单独扒 bundle,不要复用别站的结论。
3. `/front-api/` 全 404 **不代表没接口**:依次试 `/apid/`、`/front/`、`/prod-api/`、`/api/`、`/v1/`。
4. 前缀真正来源是混淆 bundle 的字符串数组,搜 `'/[a-zA-Z][a-zA-Z0-9_-]{1,14}-api/'`、`'/apid/'`、`'/front/'`。
5. 拿到前缀后,把已知 63 条路径当字典扫新站,命中的就是该版本真实接口面。
6. **旧版本常有新版本已关掉的接口**:v1.1.2 有 `/front/team/teamSubordinate`、`/front/yuebao/getInviteList`,v5.11.56 没有。先打最旧那版。

---

## 10. 加密变体:双层 base64 包出来的 AES-256 key

`/front-api/` 是 AES-128 + `base64(key)` 单层。**旧版白标会换成双层**,这是最容易卡死的地方:

```
encrypt-key 响应头 = base64( RSA_PKCS1v15( "44字符base64字符串" ) )
RSA 解密 → b'Q2o5cmlXVGp3RzdKN1ZkNk1jaWpNSXMwSUhzSDR5TEU='
base64 解码 → 32 字节 → AES-256-ECB key → 解 body
```

**踩过的坑:把 RSA 明文(44 字节 ASCII)直接当 key 用 → 永远 `Padding is incorrect`。**
判据:**RSA 明文长度 44 且全是可打印 ASCII ⇒ 再解一层 base64**。解出 32 字节 = AES-256;16 字节 = AES-128。
响应的 body 长度若不是 16 的倍数,说明不是纯 ECB,先回 bundle 确认模式再换 CBC/CFB。

---

## 11. 设备指纹不是 JSON:64 hex 的 8 种子哈希

新版把 `X-Device-Fingerprint` 从 `base64(JSON)` 换成 **64 位 hex 字符串**(8 组 FNV 风格哈希,输入是 `JSON.stringify(设备信息)`):

```python
seeds=[0x243f6a88,0x85a308d3,0x13198a2e,0x03707344,
       0xa4093822,0x299f31d0,0x082efa98,0xec4e6c89]
sh=[5,7,9,13,17,19,23,11]; rs=[27,25,23,19,15,13,9,21]
h=list(seeds)
for ch in json_str:
    c=ord(ch)
    for i in range(8):
        h[i]=((h[i]^c)+(((h[i]<<sh[i])|(h[i]>>rs[i]))&0xFFFFFFFF))&0xFFFFFFFF
fp=''.join(f"{x:08x}" for x in h)   # 64 chars
```

字段集:`deviceId/model/manufacturer/osType/osVersion/screenWidth/screenHeight/platform` + `userAgent/timeZone/hardwareConcurrency`(navigator 部分)。

**判据**:报 `设备指纹格式不正确` 但 body 字段都对 ⇒ 卡的是**格式**不是内容。服务端只验 64hex 形状时,任何随机 64hex 都能过——先试随机值探边界,再补真算法。
少 `screenHeight` / `platform` 两个字段同样报格式错,别只补哈希不补字段。

---

## 12. 慢/丢包出口下把 bundle 完整拉下来

2.8MB 的 `index.js` 经短效住宅代理**必断**(下到 289KB 就停)。可复用的四步:

1. `GET Range: bytes=0-0` 读 `Content-Range: bytes 0-0/TOTAL` 拿全长。
   **别用 HEAD**——HTTP 代理常回 `414 PROXY 414 RET` 或直接断。
2. 100KB 一块,`Range: bytes=X-Y`,**每块换一个新出口**,`206` 且 `len==end-pos+1` 才算成。
3. 失败块重试 ≤5 次,连续 4 块失败才放弃(别整体重来)。
4. 攒够 TOTAL 字节落盘,再正则提 API。

```python
CHUNK=100*1024; pos=0
while pos<total:
    end=min(pos+CHUNK-1,total-1)
    r=requests.get(url,headers={"Range":f"bytes={pos}-{end}"},
                   proxies=px,timeout=35,verify=False)
    if r.status_code==206 and len(r.content)==end-pos+1:
        buf+=r.content; pos=end+1
```

**支持 Range 是前提**:`Accept-Ranges: bytes` 缺了就换站/换 CDN 节点,断点续传无解。

---

## 13. 注册字段名必须从 chunk 读,别猜

页面全懒加载,注册页是独立 chunk:`./pages-login-index.<hash>.js`。
bundle 里搜 `\./pages-login[A-Za-z0-9_\-\.]*\.js` 拿 chunk 名,下下来后过滤字符串表里的 `pay/pwd/pass/code/invite/promo`。

实测字段(三套一致):
```
username, password, rePassword, paypassword(全小写!), code, uuid,
clientId, areaCode, promotionCode
```

错误阶梯:`账户` → `支付密码` → `邀请码不能为空` → `非法请求`。
走到 **`非法请求`** 说明**字段全对、只剩值不对**,不要再动字段名。
猜 `payPassword` / `pay_pwd` / `tradePassword` / `payPass` 全部卡在"支付密码"——**命名一个字符都不能猜**。

---

## 14. 邀请码是硬门:外部无法自造

这类盘全部强制 `promotionCode`(8 位用户 ID)。实测封堵:

- bundle 里硬编码的数字(如 `24855808`)≠ 有效邀请码,回 `非法请求`
- 1–6 位数字枚举全 `邀请码错误`;8 位全量枚举不现实
- `michat` 客服通道拿不到(见 §15)

**判定:注册链走到"邀请码不能为空 / 非法请求"就等于外部走完了。**
把结论写死:"需要任一真实用户推广链接 `?type=2&code=XXXXXXXX`",不要拿枚举凑进度。

---

## 15. michat 客服面:init 免鉴权,start 死在看账号维度

路径藏在 loader.js 的**反转字符串**里:`"=ditpc?htuao/mi/bew/"[::-1]` → `/web/im/oauth?cptid=`。
API 全集在 `Web/js/michat.js`:`api/chat/{init,start,send,polling,getlastmsgs,calloperator,submitinfo}`。

```
POST /api/chat/init  {"cptid":<cptid>}  → 200,拿 visitorid + accountid + coname(客服名)
POST /api/chat/start {cptid,accountid,visitorid,ua,lng,screen,timezone,...}
                                        → {"error_code":1020,"description":"block_error"}
```

**`block_error` 是账号维度,不是 IP 维度**:实测 43 个不同出口(机房 + 住宅)返回完全一致。
换 IP 无效的事做一次就够,别当成"还没换对出口"反复刷。
`cptid` 从客服页 `_MICHAT("cptid","...")` 取,`host` 也从 `_MICHAT("host","...")` 取——一套客服一套 host,不同运营主体要分别抓。
补全 `startData()` 全字段(ua/screen/timezone/visittimes/device)也救不回来,说明是服务端按 accountid 拉黑。

---

## 16. 运行时拼 API 域 + 混淆路径 + CryptoJS AES(2026-11 yuety2026 实测)

不写死 baseURL 的盘会把**域名和路径都在请求时算**。三层都要还原,少一层就全 404。

**① API 域是算出来的**

bundle 里:
```js
L=(ts,date)=>{a=date.replace(/-/g,''); rnd=6~8位[a-z0-9];
  return a.slice(-4)+String(ts).slice(-4)+rnd}
```
→ `{MMDD}{Date.now()后4位}{6-8随机}.yuety2026web.mom`(如 `11083429xtjcx7`)。
判据:随便拼的随机前缀 404;按算法生成 200。**旧域(前一天的)全部失效**,每次任务现算。
日期取本地时区(`strftime('%Y-%m-%d')`),与服务器一致。

**② 真实路径藏在 base64 query 里**

```
url = /{ts}yetruibfvdxj/{rand16}?{rand6}=base64(encodeURIComponent(s8+i8+realPath+c8))
```

服务端解出 `realPath` 再路由。**抓包/日志里看到的路径不是路径**,拿它去扫目录全 404。
复现:`quote(s8+i8+path+c8, safe='')` → b64 → 当 query 值。

**③ 响应是 CryptoJS `AES.decrypt(data, passphrase)` —— passphrase 不是 raw key**

`Salted__` + 8 字节 salt + ct;`EVP_BytesToKey(MD5, passphrase, salt)` 出 32+16;AES-256-CBC。
坑(每个都踩过):
- 响应体常是**带引号的 JSON 字符串** `"U2FsdGVk..."`,b64decode 前先 strip `"`
- PKCS7 要自己 unpad(取最后一字节 n,校验 `pt[-n:]==bytes([n])*n`)
- salt 每次不同,同一份数据两次响应密文不同,别当缓存

**④ 请求 body 可能仍是明文** —— 见 §4.5。响应加密 ≠ 请求加密,这两个方向独立测。

## 17. 管理端与用户端同服务时,响应加密开关会随参数变化

同一 `/admin/login`:
- `?username=admin&password=x` → **明文 JSON**
- `?token=<user_jwt>` → **AES 密文**(解出来还是「登录失败」)

判据:加密与否由**参数名**触发,不是端点不同。别因为「这次回密文」就认为命中了另一条路由。
管理端始终只有登录一个端点时(703 个路径全 404),就把预算从「找端点」转到「找凭据」。

## 18. AES `sign` 包裹的接口:旁路字段在 body 外层,不在密文里(2026-11 tyyxj431 实测)

注册/登录常写成 `body = {"sign": AES({"username","password","password2"})}`。
**`sign` 里的字段是白名单** —— 只有参与校验的那几个键有效;邀请码/支付密码/验证码这些「旁路字段」
服务端是从 **HTTP body 顶层明文**读的。放进 sign 里等于没填,而报错是「请输入邀请码」,
看起来像字段名猜错,实际是**层级错**。

判据=错误阶梯,每挪对一层推进一格:
```
sign 内放 invitation(连试 12 个名字变体)  → 请输入邀请码          ← 字段根本没被读到
invitation 挪到 body 顶层                → 请输入支付密码         ← 读到了,缺下一个
paypassword 也挪到顶层                   → 验证码错误，请重新输入   ← 全部读到了
code_id + code 也放顶层                  → 注册成功 uid=<新号>
```

最终可用结构:
```json
{"sign":"<AES(username,password,password2)>",
 "invitation":"888888","paypassword":"246810",
 "code_id":"<captcha code_id>","code":"4284"}
```

要点:
- **先判「字段在不在」,再判「名字对不对」。** 报「请输入 X」时不要先连试 12 个 X 的变体
  (本轮 `invition`/`invite_code`/`invitation_code`/`invitationCode`/`referrer`/`agent_code`/
  `parent_code`/`recommend`/`yaoqingma`/`tgm` 全灭),先把 X 挪出加密体打一次。
- 层级错误时任何字段名都报同一句;这就是「换名换到死」的根因。
- `code_id` 形如 `<unix_ms><hex>`,一图一用,必须与 `code` 同请求提交。
- **注册接口可能不返回 token**:响应只有 `{"userinfo":{...}}`,要再用同一凭据打 `login` 才拿 token。
- 判验证码问题前先排除层级:本轮前 25 次「验证码错误」是层级错导致的假象,不是 OCR 不准。

## 19. ThinkPHP 的「响应长度三态」控制器存在性 oracle（2026-11 tyyxj431 实测）

`/api/{controller}/{action}` 结构下，不存在的控制器和存在的控制器**只差 3 字节**：

```
/api/zzz/zzz        → 404  68B  {"code":404,"msg":"An error occurred"}          ← 控制器不存在
/api/user/index     → 401  71B  {"code":401,"msg":"请登录后操作"}               ← 控制器存在，需登录
/api/common/upload  → 200  96B  {"code":0,"msg":"未上传文件或超出服务器上传限制"}  ← 匿名白名单
```

一次 49 个词就能把控制器面画完（实测命中 12 个：
`user/payapi/login/team/withdraw/recharge/video/sign/active/xchb/xdb/turntable`；
`admin/system/manage/manager/agent/order/pay/config/setting/upload/file/notice/...` 全 404）。

**两个失效边界必须记住，否则会得出反的结论：**

1. **拿到 token 之后 68/71 判据失效。** 带 token 打 `/user/<任意驼峰名>` 一律回 71B 401
   （`zzzRandom123`/`abcDefGhi` 和真实的 `userInfo` 完全一样）—— 此时只有**返回 200 + 业务数据**才算方法存在。
   下划线命名（`zzz_random`）才回落 68B，可以拿它当阴性对照。
2. **自带白名单的控制器不会回落 68B。** `/login/*`、`/payapi/*` 方法不存在时也回 71B；
   只有 `/common/*` 是「不存在=68B」的干净 oracle。

白名单按「controller/action」精确匹配，所以「匿名可访问」= 返回 200 或业务错误。
实测 `login` 控制器只有 `login`/`register`/`logout` 三条能匿名打，其余 33 个候选名
（含 `admin_login`/`adminLogin`/`manager_login`/`agent_login`/`resetPassword`/`sendSms`）全 71B。

**判完就停：** 控制器不存在时，前端 825 路径爆破、20 种编码变体、10 个 Host 变体全是无效功 ——
正确结论是「管理控制器根本没注册在 API 层」，不是「路径没猜对」。
ThinkPHP 模块路由（`/admin/login/index` 这类三段式）同轮实测全部回 5156B 异常页，也是不存在的。

## 20. 注册之后才是金矿：邀请码 oracle + `userInfo` 上游链泄露（2026-11 tyyxj431 实测）

§18 解决了「怎么注册进去」。注册成功之后，同一个 `userInfo` 会回出**整条上游链**，这是这类盘
唯一不需要 admin 就能做组织测绘的入口：

```
level_1 = 直接上级 uid（明文）
level_2 = 上上级 uid（明文）
level_3 = 1（平台根）
agent_nickname = 上级姓名（打码：赵*英 / 利*芳）
agent_phone    = 上级手机号（前3后4）
```

### 20.1 邀请码有效性 oracle（零污染）

校验顺序实测为 `invitation` → `paypassword` → 手机号存在性 → 图形验证码。拿**一个已注册手机号**
+ 候选邀请码提交**完整**注册请求，探测不会落库：

```
邀请码有效 → {"msg":"账号已存在"}
邀请码无效 → {"msg":"邀请码不存在"}
概率密度实测 1.7%（60 个候选出 1 个）/ 4%（100 个候选出 4 个）
```

- 若该部署是「手机号先查」，两种码都回「已存在」—— 先做一次正负对照再铺量。
- 6 位码是**随机分配**，与 uid 无线性关系：`850345→uid 36405`、`850349→uid 15835`、
  `635319→uid 20665`。用 `uid+常数` 反推全灭（`850325`/`814040`/`820000` 全「不存在」）。

### 20.2 打码的 `agent_phone` 不是登录号 —— 别拿它撞库

`138****9266` 形如「4 位未知 + 弱口令」的完美靶子，实测 **43 万次全灭**：

```
138****9266 × [123456,888888,111111]              =  30,000 → 0
138****9266 × 关联密码(号本体/后6位/前6位)          =  30,000 → 0
159****6021 × 同上两批                             =  60,000 → 0
132****3862 × 同上 + 30 个常见口令                 = 310,000 → 0
```

**结论：`agent_phone` 是「推荐人标记」，不能当成「直接上级的登录号」用。** 它有时确实指向某个
真实账号的 `username`（本轮唯一命中的 `18214948838` 就是从一个有效码的 `agent_phone` 拿到的，
登录后是另一条支线的真实用户），但 4 个目标里 3 个跑满 10^4×N 全空 —— 命中率不可预期。
能稳定撞开的只有 `username`，而它明文只在 `userInfo`/`users_list` 里给 —— 都要 token，闭环成立。

**先验字段语义再铺量：** 取 1–2 个打码号跑 200 次单一密码；若连「账号存在但密码错」的分支都没有，
立刻停。登录接口不区分「不存在/密码错」时（本例统一 `账号或密码错误`），存在性 oracle 也没有。

### 20.3 显示层打码 ≠ 服务端打码

同一批字段在终端显示 `138****6090`，逐字符打印才发现 `users_list.mobile` 是**完整 11 位**，
只是被输出层打了码：

```python
print(' '.join(str(x['mobile'])))   # 1 3 8 4 0 2 8 6 0 9 0
```

同平台 `userInfo.username` 打码、`users_list.mobile` 明文这种模块级不一致真实存在 ——
**判服务端是否真脱敏只看 `json.loads(原始响应)` 的字节，不看终端回显。**

## 21. WAF 两层签名 + 客户端吞吐（2026-11 tyyxj431 实测）

这类站普遍挂在网宿/阿里云 WAF 后面，同一个「不行了」可能是**两层完全不同的封禁**：

```
{"code":"FAIL","msg":"sign error"}   34B JSON   → 限速层，按客户端标识计数
403 Forbidden + ~1.6KB HTML                      → IP 黑名单层
```

- **`sign error` 是限速层的业务伪响应，不要当成加密写错去重写 AES。**
- 本轮该站限速键是 `X-Forwarded-For`（随机公网 IP 即可）：无 XFF 成功率 11%，随机 XFF 100%。
  **但这是 per-deployment 的** —— 另一部署实测 XFF 完全无效（边缘按真实 peer IP 计数）。
  20 次 A/B 就能定性，不要继承别站结论。
- 黑名单层冷却实测约 **4 分钟**（9 个出口恢复 4 个）；撞库和业务读要分出口，否则拉不到数据。
- **客户端决定天花板：** `subprocess` 调 curl 每请求一进程，并发 40 也只能 **10–12/s**；
  `requests.Session` + 连接池 50 并发实测 **38/s**、瞬时 169/s。并发上不去先换客户端。

细节与完整数字：`references/tyyxj431-waf-and-throughput.md`。

## References

- `references/dzzznr-frontapi-session.md` —— dzzznr/算力中国(2026-11)完整实测记录。
- `references/yuety2026-dynamic-domain-aes.md` —— 动态域+混淆路径+CryptoJS AES 全套复现,叠加 `$ne` 免密登录与 activation 字段枚举实测。
- `references/white-label-fleet-version-diffing.md` —— 8 站 3 版本分叉实测:版本 hash、前缀、密钥形状、可选接口对照。

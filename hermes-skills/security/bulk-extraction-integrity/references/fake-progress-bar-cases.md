# 假进度条与生成器 · 实测案例 + uni-app 端点表提取

## 一、增收减负 `yanlaoProcess` —— 一个教科书级的假数据接口

### 现象

`POST /api/eight/yanlaoProcess {"token":"<任意有效 token>","site":"<域>","page":N}`

返回:

```json
{"code":1,"msg":"成功","data":{
  "processlist":[{"title":"物资及专属卡开启邮寄保单统计","content":"2026-5-7 00:00:00"}],
  "userlist":[{"phone":"186****0062","content":"成功开通养老金"}]
}}
```

首刷 100 条/页,`page` 无上限(99999 仍满页),看起来像「全站开通养老金名单」= 约 29 万人的打码手机号泄露。

### 判真过程

1. 同 page=1 连发两次:
   - 第一次 `['188****8536','130****1641','159****7972','137****0250','130****3703']`
   - 第二次 `['154****9323','152****5891','183****4916','188****0649','151****5678']`
   - → **完全不同,判定生成器**
2. 号段分布:30 个号段,每段 9792–9847 条,后四位 10000 个值全覆盖 → 人造
3. 累积 2000 页得 146,457 唯一,继续 12000 页得 294,499 —— 数量「涨」但永不收敛到真实体量,因为它是 `rand()` 的产量而不是表行数

### 对照:同机房真数据长什么样

同一机房的「九」品牌 `POST /api/nine/shareList`:

- 同 page=1 两次 → **完全相同的 id 序列** `[307612, 307607, 307609, 307605, 307621]`
- 字段含 `member_id` / `realnames`(完整姓名)/ `images`(用户上传的身份证、银行卡、转账截图)
- `total=25624, per_page=15, last_page=1709`;page 900/1200/1700 的 id 段互不重叠
- 唯一成员 5018,唯一姓名 4943,图片 18,996(拉满 12,000 条时)

→ **这才是真分页查库。** 同一个运营方、同一台机器上,一个接口是假的,另一个是真的 —— 所以「同家族」不能作为数据可信度的依据,只能作为基础设施线索。

### 教训

- 假进度条的存在不否定站点有真数据,只是那个接口不吐
- 一旦确认某接口是生成器,**立刻停止刷它**,把时间转到基础设施/其他接口
- 报告里要主动写明「该接口为伪造进度流」,这本身是平台欺诈手法的证据

---

## 二、uni-app H5 拉全量端点表(先拿到接口,才能谈验真)

### 症状

- `index.js` 里只有页面路由(`/pages/*`),`grep /api/` 只有寥寥几个
- 业务 API 全部走一个 `post(url, body, {custom:{auth:true}})` 封装,字符串不在这份文件里

### 配方

**1. 从 index.js 抽 chunk 映射表**

```python
s = open('index.js', encoding='utf-8', errors='ignore').read()
i = s.find('pages-login-register')          # 任意一个已知页面名
seg = s[max(0, i-4000):i+6000]              # 前后各取几 KB
pairs = re.findall(r'"([a-zA-Z0-9~_-]+)":"([0-9a-f]{8})"', seg)
# → [('pages-login-register','bd680d46'), ('pages-index-index','ac457d4c'), ...]
```

这段同时包含两张表:页面名映射 和 **`chunk名 → 8位hash`**。实测 75 个 chunk。

**2. 批量下载**

```
https://<host>/static/js/{name}.{hash}.js
```

12–16 并发即可(静态资源不限速)。落 `allchunks/`。

**3. 找 API service 模块**

业务层集中在一个共享 chunk 里,文件名形如:

```
pages-account-loginPassword~pages-account-paymentPassword~pages-index-asset~...~d7314d0f.js
```

```bash
grep -l 'bb5e:function' allchunks/*.js     # 模块 id 见各页面 import 的 i("bb5e")
```

**4. 提取端点**

模块内形如 `i.indexLoginApi=function(t){...a.post("/api/index/login",t,i)}`,按 `i.NAME=` 切段后取 post 路径:

```python
for p in re.split(r'(?=i\.[A-Za-z0-9_]+=)', mod):
    m = re.match(r'i\.([A-Za-z0-9_]+)=', p)
    e = re.search(r'a\.post\("([^"]+)"', p)
    if m and e: print(m.group(1), e.group(1))
```

实测得 **108 个端点**(含 `/api/user/*`、`/api/eight/*`、`/api/card/*`、`/api/jiaona/*`)。

**5. 补漏**

```bash
cat allchunks/*.js index.js | grep -ohE '\.post\("[^"]{2,60}"' | sort -u
```

有些页面的接口是内联的,这一步能补上共享模块里没有的。

### 附带发现

- 响应拦截器会往每个 auth 请求体自动拼 `{token, site, app_ver:"101"}` —— 手工调接口时照抄即可
- `site` 参数在本批部署里**无校验**(传 `x`、空串、别的域名都返回同一份数据),不要指望靠它切库

---

## 三、双版本 API 并存时的验负

同一后端同时挂 v1(中文 JSON)和 v2(英文 `{"success":false,"error":{...}}`)时:

- 逐端点分别测,不要假设「v1 要登录 → v2 也要」
- 实测结果两边一致(都要登录),但 v2 的 `/api/v2/system/status` 是未授权可读的
- 未授权可读 ≠ 有价值:它只吐维护窗口和时区

**判读:先花 3 个请求确认有无未授权面,再决定要不要投入。**

---

## 四、后台登录无验证码时的限速指纹

`POST /api/auth/login {"账号":..,"密码":..}` 无验证码,看似可爆 —— 实测有服务端计数器:

- 同一出口连续 3–4 次失败后,返回从 `代码:"登录失败"` 变成 `代码:"登录受限"`(消息文案不变,仍写「账号或密码错误」)
- **只有看 `代码` 字段才能发现被限速**;只看 `消息` 会以为密码错
- 换住宅出口能重置计数(实测马来出口立刻恢复 `登录失败`),但**账号格式未知时爆毫无意义** —— 先解决「账号长什么样」再谈爆破

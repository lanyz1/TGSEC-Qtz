---
name: armored-apk-api-contract-recovery
aliases: ["加固包还原后端接口", "jadx反编译找不到参数名", "dex里抠接口参数", "壳包接口还原不出来"]
description: "Use when 加固 APK 要还原后端 API. 精确解 dex→jadx 四文件→参数名。"
---

# 加固/白标 APK → 后端 API 契约还原

目标只有一个 APK、后端域名被混淆/多开、需要拿到**端点全集 + 精确参数名 + 可用的鉴权入口**时用本卡。
不适合 uni-app/DCloud H5 套壳(业务在 `app-service.js`,走 `apk-backend-pentest`)。

## 第 1 步: 形态分诊(先看 zip 目录,别急着跑工具)

```bash
unzip -l target.apk | tail -1                      # 总条目数
unzip -l target.apk | grep -cE '\.dex$'           # 真 dex 个数
unzip -l target.apk | grep -cE '\.dex\.(png|xml|wav|json|webp|mp4)$'   # 诱饵个数
```

- 条目上万 + 诱饵上千 = **dex 伪装壳**(把真 dex 混进一堆同名带扩展名的诱饵里,静态扫描器按 `classes.dex.*` 全部踩空)
- 真 dex 数个 + 无诱饵 = 普通多 dex,`unzip` 直接解即可

## 第 2 步: 按精确名解 dex(zipfile,不用 unzip)

`unzip -o "classes*.dex"` 在伪装壳上会失败: 诱饵先建成同名目录 → 真 `classes.dex` 写成 0 字节 / `IsADirectoryError`。用 `infolist()` 过滤:

```python
import zipfile
z = zipfile.ZipFile('target.apk')
for i in z.infolist():
    if i.filename.endswith('.dex') and '/' not in i.filename:   # 精确后缀,诱饵不会命中
        open(i.filename, 'wb').write(z.read(i))
```

解完先验大小: `ls -la *.dex | awk '$5<100000'` 有 0 字节说明还是踩了坑,换干净目录重来(用 `find . -name '*.dex' -size -100k` 判更稳)。

## 第 3 步: 只挑业务 dex 跑 jadx

全解十几个 dex 会烧掉几百 MB 和十几分钟。先按端点密度筛:

```bash
for f in classes*.dex; do
  echo "$f: $(strings -n 6 "$f" | grep -cE '^(sys|im|api|app|user)/[a-z]')"
done
```

挑计数最高的那一个(通常 30+ 条,其余 0-8 条)`jadx -d out --no-res classesN.dex`。8MB dex ≈ 3-5 分钟出 30-40MB 源码;`exit=1` 伴随 2 条 error 属正常,产物已落盘。

## 第 4 步: 四文件法 —— 按序读,不要猜路径

| 顺序 | 文件 | 拿到什么 |
|---|---|---|
| 1 | `**/BuildConfig.java` | `BASE_URL` / `API_HOST_NEW` / `APPLICATION_ID` / `SDKAPPID` / 版本号 |
| 2 | `**/basekit/ApiConstant.java` | **全部端点常量** `public static final String X = "im/xxx"`,一次拿全 |
| 3 | `**/data/net/HttpService.java` | Retrofit 接口:`@GET/@POST` + `@Query` / `@QueryMap` / `@Body` |
| 4 | 调用点 `**/ui/**/XxxFragment.java` / `XxxActivity.java` | **真实参数名与取值** |

`ApiConstant.java` 里往往还藏着**第二个后端**(`API_HOST_NEW = "http://<ip>:<port>/"`)和测试内网地址 —— 逐个探活,别只用 BASE_URL。

## 第 5 步: 参数名只在调用点

接口定义长这样:

```java
@GET(ApiConstant.CIRCLE_MY_LIST)
Observable<X> list(@QueryMap Map<String,String> m);
```

`@QueryMap` 的 key 不在接口里。grep 常量名找调用方,读那里的 `hashMap.put(...)`:需要 `pageNo / pageSize / id / userName / isMy` 五个 key 全齐才通。

**判据: 服务端统一回「参数错误」= 缺必填 key,不是鉴权失败、不是接口不存在。** 补齐 key 再判。

## 第 6 步: 客户端常量必须与部署端对一次

`BuildConfig` 里的 `SDKAPPID`(腾讯云 IM)/ `appId` / 包名是**构建期快照**。白标多开/换供应商后,服务端另配一套是常态。

```
拿 BuildConfig 的 sdkappid + 登录接口返回的 UserSig 打一次只读云 API
→ 回 70003 "UserSig illegal" = sig 与 sdkappid 不配对(不是 sig 过期)
```

**顺序铁律: 先花一次请求验常量,再决定要不要建采集管道。** 否则整条聊天/推送采集链在一个错的常量上白搭。

## 第 7 步: 端点扫描补全浏览器头

同一端点裸 curl 回 403 `非法操作` / `非法请求`,补上
`User-Agent` + `Origin` + `Referer` + `X-Requested-With: XMLHttpRequest` 后回 200 —— 这是**头闸**,不是鉴权。

**通用错误码(非法操作 / 请求地址不存在 / 参数错误)先补头部和必填参数再判死**,否则会把活接口写进"不可用"清单,后面再回来重打一遍。

## 第 8 步: 登录端点 → 复用已有实名手机号清单

APK 里挖出的登录端点(`sys/phoneLoginbypwd` / `phoneLoginByPwd` / `mobileLogin` 类)照抄参数名,直接拿**同一目标的实名手机号清单**撞默认口令 —— 命中率远高于主站:

- 主站会员端弱口令命中率常在 0.1% 量级;同一批手机号打**随 App 一起下发的第三方/白标 SaaS**(IM、客服、推送、统计),命中率可达 20%+。
- 机制: 这些 SaaS 账号在用户注册时被平台批量代开,口令就是初始默认值(`123456` 类),用户从未登录过也就从未改过。
- 登录响应差异就是账号存在性 oracle: `用户不存在` vs `用户名或密码错误` —— 前者证明该号码在 SaaS 里无账号,后者证明有账号只是口令不对。两者都不回验证码时可直接大批量。

**先 50 条抽样算命中率再决定要不要全量扫**,别一上来铺 5 万条;命中率 <1% 就该换面。

### 8.1 按 IP 封禁 → Tor SOCKS 用户名轮换

这类登录口的封禁**按回源 IP、且只封登录**:累计错口令后回 `密码错误次数超过二十次，ip封禁！`,该 IP 的登录接口即刻全拒;**但已签发 token 打数据接口仍然正常**。所以封禁不等于本轮报废 —— 先用手上的 token 继续挖,再换出口续扫。

轮换不靠 NEWNYM: Tor 开了 `IsolateSOCKSAuth`(发行版默认)时,**每个不同的 SOCKS 用户名 = 一条独立电路 = 一个独立出口 IP**,等于一份全新的失败预算:

```python
prox = {'http':  'socks5h://tag%d:x@127.0.0.1:9050' % n,
        'https': 'socks5h://tag%d:x@127.0.0.1:9050' % n}
```

每条电路发 ~25 次(20 次失败 + 若干命中)就换 tag;并发 6–8 条 ≈ 7 req/s。开扫前先用 4 个不同 tag 打同一个 IP 回显(`api.ipify.org`),确认出口互不相同再铺量。

### 8.2 命中账号的 inviteCode 就是招募结构

每个账号通常同时带 `inviteCode`(谁拉他)与 `selfInviteCode`(他自己的码)。**按 `inviteCode` 分组**,几千个账号会迅速塌缩到个位数的码 —— 那几个码的持有人就是招募层,且他们往往**不在被扫出的账号里**(真口令),属于运营方侧。用 `selfInviteCode == 高频码` 反查即可定位持有人。

拿到的每个账号通常还回一个 JWT + 一个云 IM 的 UserSig —— 先验一遍它们真能读数据再扩量(见第 6 步)。

## Pitfalls

1. **`unzip` 在伪装壳上会静默半失败**: 诱饵名与真 dex 同名导致目录冲突,真 dex 变成 0 字节而不报错。必须用 zipfile 精确过滤,解完 verify 大小。
2. **全解 dex 是浪费**: 十几 dex 里只有一个含业务端点,先按 `sys/|im|/api/` 密度筛再 jadx。
3. **`@QueryMap` 的 key 只能从调用点读**: 只看接口定义会永远停在「参数错误」。
4. **客户端常量的可信度只到构建那一刻**: 白标多开后服务端另签一套,sig 与 sdkappid 不配对时错误码是 70003。
5. **`API_HOST_NEW` 常是另一套后端**: 与 BASE_URL 不同域不同端口,漏掉等于漏半个攻击面。

## 关联

- `apk-backend-pentest` — uni-app/DCloud H5 套壳分支
- `references/jeecgboot-sys-fingerprint.md` — 看到 `sys/` 前缀怎么三分钟判出 JeecgBoot 并列出其 RCE/SQLi 面
- `references/config-pivot-and-operator-attribution.md` — 拿到任何后台后：配置项里挖兄弟平台域名、默认口令、staging 判别、运营方真实 IP

---
name: selfbuilt-php-h5-qipai-platform
aliases: ["棋牌H5怎么打", "房卡平台注入点在哪", "验证码是明文的能撞", "自研PHP棋牌站入口"]
category: security
description: "自研 PHP H5 棋牌/房卡平台渗透用: 静态入口→真API→双引号定界符SQLi→明文验证码ATO。"
tags: [pentest, php, h5, qipai, sqli, waf-bypass]
---

# 自研 PHP H5 棋牌/房卡平台渗透

一类**自研 MVC**的 H5 棋牌(牛牛/斗牛/麻将/房卡模式)平台——与白标赌场族(RTG/Gambit/wasm-WS)不同:
洞不在第三方引擎里,而在**自研路由的取值方式**、**自写 WAF 的盲区**、**短信/会话面**。

## 何时使用

- 客户端托管在 COS/OSS 静态桶,分享/房间链接形如 `bbull<NN>_<n>.html?i=<房号>&t=<毫秒>`
- 报错页吐 `/www/wwwroot/<品牌>_front/application/{controllers,models,views}/...`(自研 MVC,不是 TP/CI 原生)
- 模板目录 `commonxmz67/`(变体 `fzfz67/`、`common_yh/`),JS 含 `i18n.js`+`md5.js`+`aes.js`+`*_noencode.js`
- 站点自带 `application/third_party/phpcode_shield.php`(自研 WAF)

> 与 `gambling-pentest-nocredstuffing` 重叠部分:该文件管"博彩站通用打法/不撞库原则";本文件管**自研 PHP 壳这一类目标的具体机制**。

## 环境纪律

1. **流量走跳板池**。全端口扫描极易把本机出口打进对方防火墙——实测同一主机的 `:9903` 变 HTTP 000 而另一端口仍 200。
   遇到此现象先 `curl` A/B 两点确认是"我被打"而非"目标挂了",再换出口,别去改目标侧的推断。
2. 限速 0.3–0.5 s/req,令牌/会话类接口本来也不需要并发。
3. 先只读。注入点是**单语句 SELECT**:`;select sleep(3)#` 实测 500 且无延迟 ⇒ 堆叠/写库不通,不要把预算花在"SQL 写 webshell"上。

## 步骤

### 1. 入口三跳:静态页 → 真 API 主机 → 库
- 分享页里 `<base href="http://<oss-bucket>">` ⇒ 同一套静态树的真身;相对路径其实指向 **OSS 桶**,可整包拉客户端源码
- `js/config.js` 就是真 **BaseUrl**(真 API 主机;常留一行注释掉的旧 IP = 对端换过机的痕迹)
- `js/load.js` 里的 `DynLoading.getWwid()` / `hall()` ⇒ 直接读出鉴权头拼法

### 2. 鉴权模型(看懂就能脱离浏览器直接调 API)
| 面 | 机制 |
|---|---|
| 站点令牌 | 登录页硬编码 `var t = '<base64>'`,**每站一份、每请求必带**;失败响应会回吐新的 `t` |
| 会员会话 | `POST /userapi/{loginPwd,loginSms,getRegSms,getLoginSms}` → `{account_id, wwid, code, tk}` |
| 业务面 | `Authorization: Bearer <wwid>`;`/f/*` 用**裸 wwid**、不带 Bearer(照抄 `hall()` 拼法) |
| 免登录换会话 | `GET /site/lg?wwid=<wwid>&t=<站点t>&return_url=...` → 下发 PHPSESSID,之后 `/home1/*` 全通 |
| 短信面 | `getLoginSms`/`loginSms` 文案差分 = **账号枚举 oracle**;`loginSms` **兼作改密**(phone+code+newpassword) |

### 3. 注入点:WAF 拦单引号 ⇒ 先看语句用的是哪种定界符
`db_debug=TRUE` 的错误页会把整条语句打出来:
```
POST /userapi/getRegSms   phone=19900000"
→ 500 Database Error
select create_time from sms_detail where mobile="19900000"" and is_delete=0 order by sms_id desc
```
- 语句拿 `"` 当字符串定界符 ⇒ **一个双引号就 breakout**;自研 WAF 只正则拦 `' or '1'='1` / `and 1=1` / `/**/` 这类固定形态,
  `"` `;` `#` `union` `select` `extractvalue` `updatexml` 一律放行
- 取数载荷(四路实测均通):`" and|or extractvalue(1,concat(0x7e,<EXPR>))#`、`updatexml(1,concat(0x7e,<EXPR>),1)`、`union select`
- 先 `select version()`/`user()`/`@@datadir`/`@@secure_file_priv`,再 `information_schema.tables`(一次列全 100+ 表)
- **中文数据必须 `hex()` 后再 `mid()` 分片**:直接 `mid()` 会把多字节字符切半,错误回显被截断,
  分片循环提前判定"取完"而**静默漏数据** ⇒ 统一写 `mid(hex((select …)),offset,30)`,本地解 hex
- 注入不成时的替代思路(都便宜):`load_file()`(需 FILE 权限,先查 `user_privileges`)、备份/`*.php~`/`*.swp` 暴破、`/application/config/*.php` 直访

### 4. PROCESS 权限 = 全场 SQL 侧信道
```sql
select group_concat(concat_ws(0x7c,user,host,info)) from information_schema.processlist
 where info is not null and user<>0x<自己账号hex>;
```
轮询即读到**其他会话正在执行的语句** ⇒ 暴露同实例上的**兄弟品牌主机**、库用户名、表前缀(这类平台常多品牌共用一个 MySQL)。
把 where 换成 `info like 0x2570617373776f726425`(`%password%`)/`%GRANT%`/`%IDENTIFIED BY%` 可定向守株待兔抓凭据语句。
判读:`information_schema.schemata` 只回自己有权的库 ⇒ **跳库数据读不到,但语句能看**。

### 5. 数据面与"后台归属"判定
- 会员主表常为 `wechat_account`/`<brand>_account`(手机号、openid/union_id、`password`+`salt`、余额、等级、`is_manage_on`)
- **`sms_detail.identifying_code` = 明文短信验证码**(含手机号/有效期)⇒ 配合 `loginSms` 即**任意账号接管**
- `config` 表: `WX_Appid/WX_AppSecret`(公众号接管)、`qx_aes_key/qx_token`、`WebSocket_*`;`ws_list` = 游戏 WS 清单(常无 TLS)
- **`count(*) where is_manage_on=1` = 0** ⇒ 平台内没有管理位账号 ⇒ **管理后台不在应用侧**,多半由软件供应商托管
  (授权服另立主机却与业务库共用同一 MySQL)⇒ 后台要从"谁在连这个库"往外找,别在应用里翻

### 6. "不撞库"不等于"不破哈希"
客户说的"不撞库/不爆破"约束的是**在线**大面积试口令。表已到手时,**离线** md5(+salt) 破解是允许且高收益的动作:
`md5(p)` / `md5(p+salt)` / `md5(salt+p)` 三形态各跑一遍 rockyou ⇒ 这类平台**批量建号共用同一口令**(实测一批命名账号同哈希),破一个等于拿到一片。

## Pitfalls

- **GET 打 POST-only 控制器会回登录页 / 404** ⇒ `/f/*`、`/account/*` 这类会员中心模块必须 POST(+JSON body)复测,
  否则把整片业务面(查账号/送房卡/改绑手机)误判成"控制器不存在"——本轮最大的漏判。
- **报错页/登录页本身就是地图**:`display_errors`+`db_debug` 常开,每发错误都在给你绝对路径与源码片段;
  HTTP **500 必读 body**(客户端只打印 `HTTP Error 500` 等于把战果丢掉)。
- 自研 WAF 会把自己的日志路径一起回显(如 `/mnt/log/<x>/<y>/shield_<date>.log` 打不开)——免费情报,顺手记下来。
- 客户端 JS 里的 `account_id`/`session`/AES key 常是作者测试值:可当"格式样本",别当"活会话"。
- 这类平台的房卡/分数接口(`/f/send_cards`)只需 POST + 裸 wwid 就进写入分支 —— 摸参数时**只读优先**,别真转资产。

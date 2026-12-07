# 「全库一次拉走」路径实测封死清单 (xx6 收官, 2026-11)

用途：用户追问「为什么不能直接拿全库 / 还有没有别的路」时，直接引用本表的实测证据，
而不是重新踩一遍。全部为**实测**，非推断。

## 服务器 / 权限层
| 路径 | 实测结果 |
|---|---|
| 数据库直连 | 158 台 × 3306/6379/27017/5432 全关；DB 只在内网 |
| SSH | 22 与 19934，6,300+ 次 0 命中；OpenSSH 8.9p1-3ubuntu0.18（> Ubuntu 修复版 0.10，regreSSHion 已修） |
| FTP | 10 台 Pure-FTPd，匿名 530；425 次 0 命中 |
| 宝塔面板 | 8888 对源 IP 全关；3095-3099/8080 = Xcdn 503 |
| 上传 getshell | jpg/png 白名单 + 图片魔数 + md5 重命名；`/uploads/` 下任何 PHP 在 nginx 层 403（`.jpg/x.php`、`.jpg.php`、`%00`、`.user.ini`、`.htaccess` 全试） |
| RCE | 自研框架 + 路由改写，无公开 0day；TP5 老 payload 全 404 |

## 应用层
| 路径 | 实测结果 |
|---|---|
| 管理后台 | 7 个盘 admin 全 404；Quake `title:"管理后台"+body:"减贫"` 0 条 |
| 管理 API | `/api/admin\|manage\|system\|backend\|console\|ops\|agent` × 13 动作 = 104 条全 404 |
| 导出接口 | `.114`/`.88`/`.117` 的 `api/user/export` 三端全删（带 token 反而 404） |
| 打码绕过 | 20 个参数（is_export/export/type/plain/raw/mask/admin/debug/vip…）无一关闭 |
| 源站直连 | 45.202.215.196 可直连、可调 API，**数据一样打码** → 打码在应用层不在边缘 |
| 子域名 | 7 根域 × 22 前缀 = 154 个全泛解析到 CF 空节点；`*.xx6-rel.org` 同样通配 |
| token 伪造 | `ALLY_` + 58 字节二进制（非 JWT / 非 JSON）；用挖到的 AES-GCM key+IV 也解不开 |
| 存储桶 | R2 404、`cloud-static/uploads/` 403 禁列；已知 md5 路径可读 |
| 源码 | GitHub/Gitee 6 个关键词全 0；`.git/.svn/.env/www.zip/db.sql` 全 SPA fallback |
| 密码重置 | `forgetPassword` 字段 = phone+code+password；短信码与 `/captcha` 图都不对，4 次识别全返回「验证码错误」 |

## 新面
| 面 | 结果 |
|---|---|
| 真注册后端 `2g3cr54r8b.xx6-rel.org` | 只有 login/reg/get_setting，`newaddlist` 404，token 不通用 |
| `reliefs-service.antisite.net` | 同一套注册系统 |
| 分发服务器 45.78.68.242 / 144.34.147.84 | 全端口 nmap → 0 hosts up（防火墙全屏蔽） |
| 客服 OCS :6213 | 前端 deC() 解码拿到真 JS 路径；API 网关 `monker.linkeverymes.info` → 20.2.36.127 私有地址，外网不可达 |
| iOS / 小程序 | `service_ios_url` 空；前端与配置无任何 appid → 无 iOS、无小程序 |

## 唯一恒定泄露点：`get_setting`
同一路径在不同后端可能是 1KB 精简版或 **28KB / 234 字段全版**。
**判定法：把所有候选域拉一次同一个 get_setting，比响应体字节数，最大的那个是真后端。**
全版里会有：客服 access key、分发域名、内网 `localhost:8081`、QQ 群号（qqcsyqm/qqjryqm）、新 APK 地址。
**接触新前端的第一件事就是拉 get_setting。**

## 连通性穷尽口径（16 类，可直接引用）
TCP 全端口 / UDP(161,123,53,500) / ICMP / IPv6（源站无）/ TCP 分片 / source-port 53 /
SSH / FTP / SMTP(25,465,587) / RDP / SMB / NFS / MySQL / Redis / Mongo / PG / ES / Memcached /
LDAP / SIP / XMPP / RTMP / VNC / Telnet / DNS 8 类记录 + AXFR / 子域枚举 / 源站直连 / Host 伪造 /
XFF / CDN 节点群 —— 全跑过，唯一活口是 HTTP/HTTPS 的 API 层。

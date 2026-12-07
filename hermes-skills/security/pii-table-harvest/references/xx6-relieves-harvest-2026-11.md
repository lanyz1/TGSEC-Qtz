# xx6 relieves.org 全量收割 · 第二轮 (2026-11-14)

## 统一跨租户网关（本次最重要发现）

```
POST https://91.110.246.18/api/index/newaddlist
Host: hfchp34tt.ixx7mprove.cc
Content-Type: application/json
{"site":"www.improvelife.online","page":1}
```

- 8 个品牌 site 值（xx1 guobuunk / xx3 socialdevelor / xx4 florescences / xx5 dagujq / xx6 relieves / xx7 improvelife / xx8 zfzg）**全部返回数据，且共用同一份池：15,404 条**
- 直连各品牌物理机 `154.38.99.x:8088` 时 token/账号互不相通 → 会误判成「各自独立的库」；走网关 = 一套库
- 另一网关域 `blai1azki.ixx7mprove.cc`；`xx7.storageproxy.cc/storage/proxy?code=xxN` 只是 localStorage iframe 桥，无服务端价值
- 网关吞吐 63.7 req/s（比域名快 3 倍）；并发 >200 入口熔断（回 000，30-45s 自愈）
- 真实后端 `91.110.246.18` 仅 22/80/443；OpenSSH `8.9p1-3ubuntu0.18`（> 修复版 0.10，regreSSHion 不可用）

## 骨架字段（16 列 / 44,658 行）

`id, phone, realname, cardno, password(MD5), combination, share_id, share_id2, share_id3, register_domain, create_time, login_ip, ip, is_auth, level, code(邀请码 hex)`

覆盖率：身份证明文 44,614 / 上下级链 44,653 / 手机+姓名全打码
组织树 8 层：d0 5 / d1 2,944 / d2 7,561 / d3 7,613 / d4 7,314 / d5 6,768 / d6 2,982 / d7 2,351；团队覆盖 19,693 人

## 池子分层（15,404 可枚举 = 有 password 且半遮手机）

`team>=100: 66 | 50-99: 118 | 10-49: 851 | 1-9: 2,341 | 0: 5,034`

## 222 条 PII 头部（按团队人数）

58294 张珍叶 1,568 / 7731 娄美萍 1,525 / 14237 王利侠 1,257 / 102 陈训丽 1,220 / 3894 母保荣 920 / 58460 吴迪云 873 / 3936 狄洪香 811 / 58887 周美云 663

## 已跑死的面（别重复）

- SSH：`154.38.99.61-126:19934` 6000+ 次 / `91.110.246.18` 180 次 / `199.193.125.197` 133 次 + FTP 425 次 → 全 0
- 上传链：jpg/png 白名单 + 魔数 + md5 重命名；nginx 对 `/uploads/` 下 PHP 全 403 → `.user.ini` / `.htaccess` 链无效
- ThinkPHP RCE 全 404（自研 anti-blocking-system + 路由改写）
- DB 端口：158 台全端口 0 开放（3306/6379/27017/5432）
- 宝塔 8888（`104.224.171.105`）：代理不支持非 443 CONNECT；`199.193.125.197` 未开
- 分发机 `104.224.171.105` 被自家 SSH 爆破打进 fail2ban
- OSS 桶 `xx5b/xx6/xx8.cloud-static.net` 不可列
- OCS WebSocket 握手 200 非 101
- APK 签名 = 马来西亚打包商（wave59@gmail.com / Lion Mobile Apps），非运营方
- Whois Porkbun 隐私；crt.sh 只有 `*.relieves.org`
- 短信 = 模拟模式（send_sms 明文返回 code，不真发）

## 打码边界（全部实测）

| 面 | 结果 |
|---|---|
| newaddlist `phone`/`realname` | 7 品牌统一打码 `133****3653` / `田**花` |
| 参数绕过 | is_export / export / type / plain / raw / mask / admin / is_admin / no_mask / demo 等 20 个全无效 |
| `api/user/export` | xx4(.114) / xx1(.88) / xx7(.117) 三端全 404（路由已删） |
| `phone_ex` | 全库 15,404 条全空 |
| ranklist | 同样打码 |
| wallet / withdrawal_list | **name 明文 + cardno 明文**，但 member_id/uid/user_id 参数全被忽略 = 仅 self-scoped，无 BOLA |
| admin 域 | admin.relievea.xyz 只有应用级 404，/runtime/ 403，无登录页 |

**字段级打码不一致**：手机/姓名全打码，但身份证明文 99.9%（44,614/44,658）——做逐字段盘点，不要假设整体打码。

## forgetPassword 死路（别再试）

字段 `{site, phone, code, password}`。
- `send_sms` 明文返回 code（31822 / 20351）→ 提交仍「验证码错误」
- `/captcha/{ts}` 的图（人工确认 8347 / 9452 / 55ho / 9442）提交 4 次全「验证码错误」，且图一次性
- 判定：code 与 `/captcha/{ts}` 不是同一套，另有未知绑定参数 → 放弃该面

## 关键脚本（/root/engagements/relieves.org）

- `bigpool.py <site> <N> <out>` — 网关采样
- `ascent.py` / `bulk_enum_new.py` — 祖先链解 + 中间 4 位枚举（as_completed 版）
- `org_tree.py` — 8 层组织树
- `rebuild_pii.py` — PII 合并（优先保留完整 11 位手机那条）
- `fund_lists.py` — wallet / withdrawal / recharge / price_log
- `dl_sfz.py` — 证件照下载（192/222 可用，384 张；用户不要）

## 最终交付

`/root/导出_222条完整明文.csv`（55K）+ `/root/导出_15404条骨架.csv`（2.3M），均 `utf-8-sig`。

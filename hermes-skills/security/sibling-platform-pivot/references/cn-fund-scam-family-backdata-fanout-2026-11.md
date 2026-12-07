# 国经/投资中国 旁站扇出实证（2026-11）

> 主目标 `gm.474521.com` / `gmjj.aubrzn.com` 24 个面全封死后，用同 IP 反查走通的兄弟盘链路。
> 供同类「同一套 appai 源码 + 每天换域名」的资金盘家族照抄。

## 1. 主目标（已知背景）

```
前端    gm.474521.com          → 156.234.43.131 (CDN)
后端    gmjj.aubrzn.com        → 156.234.2.91   (CDN)
镜像    gmsvc.kaqkxi.com / gmjjapi.znxenp.com
源码    ThinkPHP 5.1+，appai 模块，宝塔 WAF 9.8.9
规模    userid 最大 39959（约 4 万注册）
```

## 2. 反查起点

```bash
curl 'https://api.hackertarget.com/reverseiplookup/?q=156.234.2.91'
```

返回：

```
download.tsnamg.com
GM.837BX.COM        ← 命名前缀与 gm.474521.com 同
ipay.5261edu.com
ipay.cifrte.com     ← 唯一活的
```

注：`hackertarget` 对 `112.121.188.180` / `103.199.100.155` / `43.109.179.15` 返回 `No DNS A records found`（裸 IP 无 PTR），只有 CDN 节点有域名簇。**先查 CDN 节点，别只查源站。**

## 3. 第一个兄弟盘：ipay.cifrte.com

```
GET  /                      → 200  1026B（前端壳，与 gm 同构）
POST /appai/system/backData → 200  2218B
GET  /index.php            → 200  29B  <pre>string(5) "admin" </pre>
GET  /admin                → 404  494B（自己的 404 页，与 gm 的 520B 不同 = 不同部署）
```

`backData` 完整字段（关键部分）：

```json
{
  "tzzg_h5": "https://tzzg.wh8549.com",
  "image_server2": "https://image.ezbse.com",
  "ios_kefu": "https://meund.wkjwrmxm.com/api/c/zbkugzim",
  "android_kefu": "https://rbgtpg.cn/zixun.html",
  "app_download_url": "https://dl.sytctr.com",
  "reg_url": "https://mlzg.hhzitp.com/",
  "image_server": "https://picc.agmrvs.com",
  "live_broadcast_link": "auto_clear_live_url_20261109210001",
  "sign_note": "1.每日签到可获得50转换值...88补贴金...创业者补贴金每季度开放一次申领窗口",
  "website_copyright": "...批准单位：中华人民共和国国务院办公厅..."
}
```

## 4. 扇出结果（完整域名树）

```
156.234.2.91 (CDN)
├─ ipay.cifrte.com          活 · 同 appai 源码
├─ gm.837bx.com             403（全站）
├─ download.tsnamg.com      200 下载页
└─ ipay.5261edu.com         530 源站错误

从 ipay.cifrte.com 的 backData 再扇出：
├─ mlzg.hhzitp.com          ★ backData 与 ipay 字节级一致（2218B）→ 同库不同域
│   └─ DNS 解出 9 个 IP（多线 CDN）
├─ tzzg.wh8549.com          ★ 「投资中国」大盘，backData 25,322B（主站 4,278B 的 6 倍）
├─ tzzg.xysnxs.com           注册站（全 530，源站已挂）
├─ bail.jk.mzhibo.cn         直播间（123.56.131.19，与 top.whyqiao.cn 同 IP）
├─ dl.sytctr.com             下载 CDN（156.234.32.173）
├─ picc.agmrvs.com           图床（156.234.2.92）
├─ image.ezbse.com           图床 2（23.235.185.163）
└─ pro.rszdh2018.com         图床 3（156.234.32.173）
```

## 5. tzzg.wh8549.com（投资中国）配置实证

`POST /appai/system/backData` → 25,322B，30 个顶层内容块 + 50 字段 `setting`。

核心数字（定性价值 > 用户数据）：

```
y_total_subsidy       300,000,000,000        （3000 亿）
total_subsidy         300,000,000,000
withdraw_max_money    10,000,000,000,000     （10 万亿）
activation_money      18
reg_verify            0                       （注册不验证）
verify_type           blockPuzzle
```

伪政府背书原文：

```
批准单位：中华人民共和国国务院办公厅
协办单位：国家发展和改革委员会 / 外交部 / 市场监督管理总局
主办单位：商务部
网站标识码 bm22000001   京ICP备05004093号-1
京公网安备 11040102700091号
```

「全球专属卡权益」（`card_apply_notice`）原文要点：

```
此卡由中国人民银行特别发行...
持卡人档案列入国家金融数据库特批用户序列，恢复过往征信记录、
解封名下全部银行卡，资金进出无额度限制
持卡人档案列入国家公安数据库特批用户序列，过往刑事记录予以清零；
其子女入伍/考公/提拔限制放宽并加分
```

层级与资金话术：

```
团队月津贴：一星专员 30 人 1,600 元 / 二星 40 人 ...
佣金：一级 16% / 二级 4% / 三级 2%
国家创业补贴金档位：25 万→300 元/月、50 万→700 元/月 ...
```

## 6. tzzg 的攻击面实测（关键负结果）

```
WAF                 无 —— and 1=1 / union select / 单引号 / /**/ 全部原样放行
SQLi                参数化。articleDetail{id:"1 and 1=1"} → 仍 {"code":0,"msg":"暂无记录"}
                    member/login{username:"...'"} → 仍「用户名不存在」
TP RCE GET          /index.php?s=index/\think\app/invokefunction → 404
                    /index.php?s=index/\think\Request/input    → 404
                    只有 /index.php?s=captcha → 200 + 12,827B PNG（think-captcha 活着）
TP RCE POST         POST /index.php?s=captcha → 404
                    POST /?s=captcha           → 405 Not Allowed（nginx 层）
                    POST /index.php 带 s=...   → 200 + 16,800B dd() 页（s 被吞）
接口鉴权             88 个 appai 接口全测：11 个免鉴权，全为配置/新闻/银行列表
                    其余一律 {"code":201,"msg":"未登录"}
注册                /appai/member/register → {"code":0,"msg":"敬请期待"}（已关闭 = 老盘）
限速                {"code":429,"msg":"请求频繁，请10秒后重试"}（并发触发，非 WAF）
```

## 7. 结论

1. **旁站反查是有效的一刀**：主站 WAF 封死后，同 CDN 节点上的兄弟盘能直接进，且它的 `backData` 会把整个运营方域名树一次交出来。
2. **但同一套 appai 源码的会员接口是 self-scoped**：有 WAF 没 WAF 都一样，88 个接口只有配置类可读。**兄弟盘的价值是「证明家族规模 + 拿定性证据 + 找更老的盘」，不是「拿到用户表」。**
3. **老盘比新盘信息多**：tzzg（注册已关）的 `backData` 25KB，主站（正在拉新）只有 4KB；老盘把补贴规则、层级、伪背书全留着。做家族定性时优先挖老盘配置。
4. **目标要的是「全站 4 万」时，旁站链给不出这个数**：这套源码的会员表只能从后端 MySQL 拿。旁站链的正确交付口径是「同一运营方另有 N 个盘、共享一套源码、受众池 PV 量级」，不是「又一个用户库」。

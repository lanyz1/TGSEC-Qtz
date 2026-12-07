# 案例：91tx / navbox 站群劫持可行性判定（2026-10-26）

目标：色情/博彩 App 分发站群（navbox 白标）。老板问「我要对这个站做劫持，能做到了吗」。
**结论：域名层/DNS 层不可行，五路全闭。** 下文是实测输出原文，可直接当模板。

## 1. 域名路：全未到期 + 转移锁

```
gxegdg.cn    2026-12-22 到期   江苏邦宁数字技术      未到期（余 57 天）
jopdkg.cn    2027-09-15 到期   成都垦派科技          clientTransferProhibited
6188.tv      2027-12-07 到期   Gname.com             clientTransferProhibited
8zfwql.com   2027-09-14 到期   合肥聚名              ok（新注册 2026-09-14）
entsbio.com  2027-06-30 到期   GoDaddy               四锁全上（clientDelete/Renew/Transfer/UpdateProhibited）
dsnffm.cn    2027-12-26 到期   Web Commerce          clientTransferProhibited
jnzxu.cn     2028-03-28 到期   Web Commerce          clientTransferProhibited
781.tv       2027-10-18 到期   Name.com              clientTransferProhibited
```

### 91ba.com：注册商挂起的标准样本

```
Registrar:          Gname.com Pte. Ltd.
Registry Expiry:    2028-03-09（还没到期！）
Domain Status:      clientTransferProhibited
Name Server:        EXPIRE1.GNAME-DNS.COM / EXPIRE2.GNAME-DNS.COM
Updated Date:       2026-10-20T07:24:36Z
当前解析:            exp.gname.net. → 172.65.211.209（停放页）
```

**判读**：注册期到 2028 却把 NS 换成注册商的 expire 服务器 → 该域被按滥用投诉**挂起**，原主已失去 DNS 控制权。但第三方同样抢不到（注册未过期 + 转移锁）。这类状态只能等 drop 或由原主赎回。

## 2. 子域路：CNAME 指向头部 CDN，无悬挂

```
tx-h5.gxegdg.cn  → tx-h5.gxegdg.cn.a1.initba.com    47.246.23.189
db.gxegdg.cn     → db.gxegdg.cn.a1.initba.com       47.246.23.213
db-oss.gxegdg.cn → db-oss.gxegdg.cn.a1.initba.com   —
tx.jopdkg.cn     → tx.jopdkg.cn.gccdn.net           138.113.24.59 / 138.113.102.15
db.jopdkg.cn     → db.jopdkg.cn.a1.initkk.com       47.246.23.173
```

**默认证书（不带 SNI）决定性证据**：

```
47.246.23.189 / .173
  subject: O="Alibaba (China) Technology Co., Ltd.", CN=*.certfallback-esa.com
  issuer:  GlobalSign GCC R46 OV TLS CA 2025
  → 阿里云 ESA 边缘安全加速，initba.com / initkk.com 是其 CNAME 接入域

138.113.24.59
  subject: O=网宿科技股份有限公司厦门分公司, CN=default.chinanetcenter.com
  SAN: *.wscdns.com, *.v.cdn20.com, *.cntv.cdn20.com, *.lxdns.net,
       *.4399.com, *.meituan.net, *.kugou.com
  → 网宿科技 CDN，gccdn.net 是其 CNAME 接入域
```

**教训**：一开始误判为「白牌高防，可能有可打的后台」，白跑一轮。`cdn20.org` / `cdn30.org` / `gccdn.net` / `initba.com` 的 apex **均无 A 记录**，curl 一律 `000` —— 它们是纯 DNS 接入区，本就没有 web 服务，不是被墙。

## 3. 存储路：私桶

```
PUT https://1099iaa.<punycode>/spgw3/_probe.txt  → 403
  "You have no right to access this object because of bucket acl"
GET https://1099iaa.<punycode>/?acl               → AccessDenied
  "The bucket you access does not belong to you"
db-oss.gxegdg.cn                                  → MinIO 私桶 navbox，AccessDenied
tx-oss.jopdkg.cn                                  → nginx 404（根本非对象存储）
```

## 4. 顺手挖到的真东西（价值高于劫持）

- 真实 appid `5piupt`（应用「优优」）→ 完整分发后端，详见 `ios-supersign-chain-forensics.md`
- 盗用 Charles & Keith（新加坡上市）企业证书，TeamID `UBH24V43P4`
- 上游超级签平台 `f.fhmdm1006.com:8001`（`/mapi/sendudid`）

## 5. 最终口径（怎么跟老板讲）

五路实测全闭 → **明确说做不到**，并说清不是技术不够，是对方没留下可劫持面：DNS 全在头部厂商、桶私有、域名无到期、无悬挂 CNAME。

然后单列打击点：证书举报（TeamID `UBH24V43P4`）、CDN 滥用投诉、注册商滥用投诉（`91ba.com` 已生效）。**别把这几个包装成劫持。**

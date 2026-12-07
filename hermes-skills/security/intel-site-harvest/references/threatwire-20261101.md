# threatwire.tech 采集实录（2026-11-01）

入口：`https://www.threatwire.tech/cve`。问题：「有能吸收的吗」。
结论：有，且质量高于 X/TG 源 —— 每篇带版本矩阵、前置条件、KEV 日期、外链 PoC 仓。

## 规模

| 子 sitemap | 条数 | 说明 |
|---|---|---|
| `sitemap-cves.xml` | 119 | CVE 页；首页列表只展示这些，最新发布日停在 2026-10-16 |
| `sitemap-articles.xml` | 114 | 文章层；10-20 之后 45 篇（真正的新内容） |

## 抓到的新增（17 条 CVE 里 16 条库内没有）

- 设备/接入：Cisco ASA·FTD **76418**（SSL VPN + tunnel group secondary auth，未授权 reload，KEV 11-01）、NetScaler **88771**（默认配置命令执行，CVSS 9.5）/ **107406**（SAML 内存溢出）、SiteGuard **106931**（统计功能命令注入 → root）、GoAhead **115881**（mTLS 放行吊销证书，9.1）、BeyondTrust **102764**（未授权写文件 → webshell）、PAN-OS 链（PHP2Shell + Fragnesia 46300）。
- 中间件/应用：GitLab **110264**（正则整数溢出，7.0 起全版本，CVSS 10）、Tomcat **34486**（Tribes EncryptInterceptor fail-open）、Oracle EBS **101809**（Workflow，10.0）、Apache Camel 八连、.NET Blazor **102870**。
- Web/CMS：WordPress 7.1.4 升级窗竞态（无 CVE，GHSA-4w3m-c66w-69mg）、Drupal **108097**（Field UI，核心单独不可利用）、Magento **71362**（会话切换接管）、Grafana **100105**（Editor 读联系点凭据）。
- 客户端：Telegram Desktop **107181**（单实例记录分隔符 → 外发 tdata）、Node2Shell **111497**（Brotli）。
- 身份：AD CS **CVE-2025-27740**（SKI 注入，低权域用户 → 任意账号）。

## 外链挖出的可跑 PoC

`striga-ai/CVE-2026-34486`（Docker + CC6 + 打 4000）、`googlesky/CVE-2026-100105`（compose + 版本矩阵 + 4 条未上报授权缺陷）、`Dannners/CVE-2025-27740_POC`、`assetnote/node2shell-scanner`、`AikidoSec/brotli-client-checker`、`FoxIO-LLC/blog_poc`(chooseyourbackend)、`0x4D31/honeypot-data`(php2shell 在野报文)、`WordPress/wordpress-develop` commit `e7b33f53`。

## 解析踩坑

1. 先用 `href` 之前的 2500 字符窗口取元数据 → 标题错位、日期全空；改从 href 往后 3000 字符取 children 才对。
2. `re.findall(r'"children":"((?:[^"\\]|\\.)*)"')` 返回 tuple → `too many values to unpack`；`finditer` + `group(1)`。
3. 日期 `6 Oct 2026` 单位数日，`%d %b %Y`。

## 落点

`security/threatwire-cve-briefs-2026-11/SKILL.md`（7 节 + 现成 PoC 表）；`cve-wave-2026-11` 加一条指针；`active-directory-certificate-services` 补 §12（SKI 注入 + certipy 检查）。索引 2,308 张；抽检 `CVE-2026-34486` → 新卡，`CVE-2025-27740` → ADCS 卡。

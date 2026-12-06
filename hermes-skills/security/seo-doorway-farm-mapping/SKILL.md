---
name: seo-doorway-farm-mapping
aliases: ["站群域名怎么串起来", "关键词域名一大堆", "泛目录站群摸清", "同品牌域名怎么归堆"]
description: "Use when keyword-branded domains form an SEO 站群 farm."
tags: [seo站群, doorway, certspotter, empirecms, 棋牌, 品牌测绘, white-label]
---

# SEO 关键词站群测绘（品牌词 → 整张网 → 真盘口）

## 何时用

- 搜一个游戏/博彩品牌词（高登棋牌、红黑大战、森林舞会、博雅棋牌…），结果出来几十个 `前缀-品牌-后缀.com`，标题清一色「XX官网-亚洲顶级…」
- 要回答「这个品牌背后有多少域名、什么基础设施、真正的赌场是哪家」
- 手上只有一个疑似导流域名，要看它是不是一个站群的成员

配套：`fraud-network-asset-expansion`（网络扩展总卡）、`admin-api-authz-dump`（真盘口拿到后台后的拖库打法）。

## 第一步：一张证书拉出整批域名（最高杠杆）

不要逐个搜。拿站群里任意一个域名查 CT 证书，SAN 列表就是同一批注册：

```bash
curl -s "https://api.certspotter.com/v1/issuances?domain=best-gaodeng.com&include_subdomains=true&expand=dns_names" \
 | python3 -c "import json,sys
s=set()
for x in json.load(sys.stdin): s.update(x.get('dns_names',[]))
print(len(s)); [print(' ', d) for d in sorted(s)]"
```

- 实战：一个域名 → 100 个 SAN 名 → 50 个独立域名，横跨**三个品牌**（高登 / 红黑大战 / 森林舞会）
- 同一张证书覆盖多品牌 = 同一批人在批量注册，这就是归属的铁证
- `www.` 变体要剥掉再计数（100 → 50）
- crt.sh 高频 502，统一用 certspotter

## 第二步：命名文法解码（反推没见过的词）

```
前缀: all best epic apex hyper nova prime pro super the vip play go new
后缀: game go web vip play online live club net cp hub bet win qp
pattern: <前缀>-<品牌>-<后缀>.com
```

拿到一个品牌就能批量生成候选，`dig` 一遍就知道还有多少没进证书：

```bash
for p in all best epic apex hyper nova prime pro super the vip play go new; do
  for s in game go web vip play online live club net cp hub bet win qp; do
    d="$p-gaodeng-$s.com"; ip=$(dig +short A $d @8.8.8.8 | head -1)
    [ -n "$ip" ] && echo "$d -> $ip"
  done
done | sort -u
```

## 第三步：站群测绘（别被反代池骗）

1. 全域名 A 记录 → 按 IP 分组（常见一域一 IP，整段 /24 是同一家）
2. `/24` 扫 80/443，**必须按每个域名的 `Host:` 头分别取 title**
3. 不带 Host 时所有 IP 回同一页 = 反代/停放池，**不能据此说「251 个站」**

```bash
ip=201.5.74.190; curl -sk -m 8 -H 'Host: play-gaodeng.com' "https://$ip/" | grep -oE '<title>[^<]*'
```

4. 记录每域 title，同一标题家族 = 同一批模板

## 第四步：CMS / 模板指纹

| 指纹 | 含义 |
|---|---|
| `<!-- TG: xxx -->` 头部注释 | 站群模板签名（同一套模板复刻） |
| `/e/<skin>/tz/tz.js`、`/e/member/login/`、`<form action="../doaction.php" name="username">` | **帝国CMS（EmpireCMS）** |
| `/e/data/` `/e/tool/` `/e/action/` → 403 | 默认权限正常 |
| `/e/admin/` → 404 | 后台路径已改名（不等于没后台） |
| `/e/member/register/` → 302 | 注册关闭 |

帝国CMS 的会员中心通常仍开放（`/e/member/login/`），这是站群的现实攻击面；后台路径要另找（`/eadmin/` 之类常被解析成「栏目不存在」）。

## 第五步：价值判断——站群是壳，真盘口在别处

**站群域名零外链、不收款、不存用户**，只是关键词占位/导流。真正值钱的是接入该供应商的**白标赌场**：

```
搜「<品牌> 场馆 / 娱乐城 / 游戏供应商」
→ 「XX娱乐城」页面明写「包括 A/B/C 棋牌」的那几家才是真盘口
→ 再对真盘口做资产枚举（子域/源站/后台），打法转 admin-api-authz-dump
```

**棋牌品牌是 B2B 供应商，不是赌场。** 高登/博雅/双赢/GR/PM 这类是游戏厂商，市面上号称「XX棋牌官网」的域名是 SEO 垃圾站或假 APK 下载页。识别特征：

- 标题堆品牌词、正文几十处重复、**全站零外链**
- 没有任何注册/充值入口
- 假官网常配假下载页（`207.x.x.x` 这类裸 IP 的「下载网」）

## 报告口径

- 域名总数 / 独立品牌数 / IP 段 / CMS 类型 / 各自 HTTP 状态（实测）
- 哪些是「站群壳」、哪些是「真盘口」、哪些是「假官网」——三分类写清楚，别混
- 站群 IP 段和证书是归属证据（同一证书 = 同一注册人）

## Pitfalls

- **同段 ≠ 同站**：一域一 IP 的 /24 可能全是反代池，按 Host 取 title 才算数
- **证书 SAN 可能有无关域名**：混进来的 CDN/邮件域先排除再计数
- **帝国CMS 后台改名后 `/eadmin/` 等会回「栏目不存在 #1」** —— 这是 CMS 的 404 模板，不是后台
- **别把 SEO 站群当主要目标打**：没有用户数据，拿到 CMS 也只是跳板；资源应压在真盘口上
- **假下载页/假官网的 APK 别装**：可能是木马，只做静态分析

## 关联

- 网络扩展总卡：`fraud-network-asset-expansion`
- 真盘口后台拖库：`admin-api-authz-dump`
- 同运营方多平台撞库：`cross-platform-credential-reuse`

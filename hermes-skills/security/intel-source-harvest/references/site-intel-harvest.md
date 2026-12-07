# 单站情报吸收（sitemap-first）— 2026-11-01 实战固化

场景：用户甩一个安全情报站（示例 `threatwire.tech`），问"有没有能吸收的"。
目标：**全站枚举 → 按时间窗过滤 → 挖外链 PoC → 蒸馏成卡 → 索引验证**，不是看完首页就下结论。

## 0. 为什么必须走 sitemap

首页/列表页经常是"精选库"，不是全量：

- `threatwire.tech/cve` 首页列出 **119** 条，按 published 排序最大只到 **2026-10-16**，看起来"没有 10-23 之后的东西"；
- 实际 `sitemap-articles.xml` 里 **45 篇文章 lastmod ≥ 10-20**，新内容全在文章里，CVE 页只是后补索引。

只信首页 = 直接漏掉整批新情报。

## 1. 枚举全站

```bash
curl -s -m 20 -A "Mozilla/5.0" https://<site>/sitemap.xml -o sm.xml
# 找子 sitemap 名（sitemap-cves.xml / sitemap-articles.xml / sitemap-posts.xml …）
curl -s -m 30 -A "Mozilla/5.0" https://<site>/sitemap-articles.xml -o sm_art.xml
grep -c "<loc>" sm_art.xml
```

解析 + 时间窗过滤（`<loc>` 与 `<lastmod>` 相邻）：

```python
import re
rows = re.findall(r"<loc>([^<]+)</loc>\s*<lastmod>([^<]+)</lastmod>", open("sm_art.xml").read())
arts = [u for u, lm in rows if lm[:10] >= "2026-10-20"]
```

判据用 **lastmod**：站方常把旧文重写更新，lastmod 才是真节奏。

## 2. 正文抓取

45 篇串行 curl 约 1–2 分钟：

```python
subprocess.run(["curl", "-s", "-m", "25", "-A", UA, u], capture_output=True, text=True)
```

落 `/tmp/<site>/<slug>.html` + 抽出的纯文本；静态/SSR 站不需要 headless 浏览器。

## 3. Next.js App Router 的解析坑

这类站常见 `self.__next_f.push([1,"..."])` 的 RSC 流，**没有 `__NEXT_DATA__`**：

```python
t = open("page.html").read()
print("next_data", "__NEXT_DATA__" in t, "rsc", t.count("self.__next_f"))
```

按记录取字段时**不能**用"href 前后固定字符窗口"——邻居记录会串进来（本次第一版解析器就把标题/日期错配到别的 CVE 上）。正确做法：以 `"href":"/cve/<id>"` 定位，只在该记录自己的片段内顺序扫 `"children":"…"`：

```python
CH = re.compile(r'"children":"((?:[^"\\]|\\.)*)"')
vals = [m.group(1) for m in CH.finditer(segment_after_href)]
# 顺序：severity → CVE id → 标题 → 类型 → "Published " → 日期
```

## 4. 从文章外链挖真 PoC（价值最高的一步）

```python
for m in re.findall(r'href="(https?://[^"]+)"', html):
    if re.search(r'<站点域名>|twitter\.com|x\.com/|linkedin|bsky|mastodon|facebook', m): continue
```

保留 `github.com / gitlab.com / *poc* / *exploit*`，逐个取：

```bash
curl -s https://api.github.com/repos/<owner>/<repo>            # desc/language/stars/pushed_at/default_branch
curl -sL https://raw.githubusercontent.com/<owner>/<repo>/<br>/README.md
curl -s "https://api.github.com/repos/<owner>/<repo>/git/trees/<br>?recursive=1"   # 文件清单
```

判读：README 有 `Requirements` + `Usage` + `run.sh/compose.yml` + 验证标记（如 "verify /tmp/pwned"）= **可跑复现环境**，不是纸面 PoC。本次 44 篇带仓库，8 个属这一类。

坑：仓库可能 404（`description` 为 `None`），取值一律 `d.get("desc") or ""`。

## 5. 落卡前先去重

```bash
for c in 2026-110264 2026-34486 2025-27740; do
  echo "$c -> $(grep -rl "$c" --include=SKILL.md /root/.hermes/skills | wc -l)"
done
```

本次 17 条里 16 条为 0 命中 → 全是真增量；有命中的写进老卡对应段落，不另起新卡。

## 6. 卡形态

一个**时间窗一张卡**（示例 `threatwire-cve-briefs-2026-11`），按面分组（网络设备 / 应用服务器 / Web-CMS / 身份面 / 客户端），每条固定四段：

```
- 影响：版本区间 + 修复版本 + CVSS
- 前置：必须满足的配置（加密拦截器、mTLS、secondary auth…）
- 动作：打哪个端口/路径/参数
- 状态：KEV 日期 / PoC 仓库 / 在野证据
```

末尾单列一张 **现成 PoC 表**（目标 | 仓库 | 给的是什么），并在老卡加一行指针（`cve-wave-2026-11` 之类），避免孤岛。

## 7. 索引验证（必须做）

```bash
# 1) triggers.json 加产品别名（中文 + 英文 + 版本号线索）
# 2) 重建（约 70s）
cd /root/.hermes/arsenal && python3 arsenal_build.py
# 3) 按"实战会怎么问"逐条实测，要求 TOP1
python3 skill_find.py "Cisco ASA VPN 未授权 重载" --fast --top 1
python3 skill_find.py "CVE-2026-34486" --fast --top 1
```

本次 6/6 全 TOP1（score 335–2943）；裸 CVE 号能命中说明 id 与 triggers 都进了索引。

## 8. 汇报口径

- 先报死数（119 CVE 页 / 114 文章 / 45 篇窗口内），再谈内容。
- 只报"多少条是真增量 + 能不能打"，不凑收录量。
- 老于窗口的条目一句话交代（已被既有卡覆盖），不重复搬。

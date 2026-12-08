---
name: vuln-data-source-routing
aliases: ["ghsa和osv哪个数据全", "批量拉漏洞数据选哪个源", "cvss分数怎么对不上"]
description: "Use when 批量拉生态漏洞数据：GHSA vs OSV 选源与 cvss 坑。"
---

# 漏洞数据源选型与批量拉取

做「拉某个生态最近 N 天的高危漏洞」时，**选错源会让整轮白跑**。本卡定下选源判据、各源的坑、拉完怎么分流落卡。

配套：拉回来的数据怎么写进卡、怎么写 triggers、怎么验检索，走 `skill-engineering` 与 `arsenal-closure-ops`；
单条 GHSA 转技能卡的四模式流程走 `ghsa-skill-builder`。

## 一、选源判据（先查再拉）

GHSA **只收录主动向 GitHub 提交 advisory 的仓库**。各生态主发布渠道不同：

| 生态 | GHSA 可用度 | 首选源 |
|---|---|---|
| npm / PyPI / Go | 高 | GHSA REST（`/advisories`）够用 |
| **Maven** | **低** | **OSV 全量镜像** |
| **RubyGems** | **几乎无** | **OSV 全量镜像** |
| NuGet / Rust | 中 | 先试 GHSA，量少换 OSV |

2026-11 实测（60 天窗口 CRITICAL，同一时间点对照）：

| 生态 | GHSA REST | OSV | 倍数 |
|---|---|---|---|
| npm（30d） | 12 | — | GHSA 够 |
| PyPI（30d） | 11 | — | GHSA 够 |
| Go（30d） | 12 | — | GHSA 够 |
| **Maven** | **5** | **82** | **16×** |
| **RubyGems** | **0** | **8** | **∞** |

### 判断信号：0 条时先探底，别调参数

```bash
curl -s "https://api.github.com/advisories?ecosystem=maven&severity=critical&per_page=100" | jq length
```

全量有 100+ 条、但时间窗口内只剩 2 条 → **覆盖问题，不是查询问题**。立刻换数据源。

## 二、GHSA REST 的两个坑

### 2.1 `cvss: null`

REST 返回的 advisory 里 `cvss` 字段可能是 `null`。脚本里写
`score = (a.get("cvss") or {}).get("score") or 0` 会把它算成 **0**，然后被 `--min-cvss` 门槛砍掉。

症状：**有记录，但一条都过不了门槛**。看到这个先查字段，别去改门槛。

### 2.2 severity 分档必须逐档查，不能拉全量再本地筛

REST 的 `severity` 是单值枚举，接口不支持「≤9.0 都别给我」。
拉全量再本地过滤实测：30 天 npm 要翻 **58 页**才筛出 232 条，一次打光 60 额度。

**CVSS 封顶剪枝**：要 `--min-cvss 9.0` 时只查 `critical`（`high` 上限 8.9 永远过不了门槛）：

```python
_CEIL = {"critical": 10.0, "high": 8.9, "moderate": 6.9, "low": 3.9}
```

不剪枝的话，`high` 档白翻十几页，额度烧完还没拿到结果。

匿名额度 60 req/h × `per_page=100` = 6,000 条/小时。耗尽看 `/rate_limit` 的 `remaining`，`0` 就换出口。

## 三、OSV 全量镜像（maven/rubygems 的正解）

```bash
python3 scripts/osv_ecosystem_scan.py Maven    --since 60d --severity CRITICAL
python3 scripts/osv_ecosystem_scan.py RubyGems --since 60d --severity CRITICAL
python3 scripts/osv_ecosystem_scan.py Maven    --since 60d --keywords keycloak,jackson
```

镜像 `https://osv-vulnerabilities.storage.googleapis.com/<Eco>/all.zip`：

- **每日更新、无额度限制、免认证**
- Maven ≈11 MB / 7,253 条；RubyGems ≈5 MB / 5,477 条
- 一次拉下本地反复过滤，换窗口 / 换等级 / 换关键词零成本，比打任何 API 快一个量级
- 脚本缓存到 `/tmp/osv_cache/<Eco>_all.zip`，重跑不重下

### OSV 的结构坑

- **`severity` 字段是 CVSS 向量**（`CVSS:3.1/AV:N/...`）不是分数 —— 别去解析，判等级用 `database_specific.severity`
- `affected[].package.name` 是裸包名，需要拼 `ecosystem` 才能唯一定位
- 同一问题会因多版本/多坐标重复出现（如 `http4s` 的 3 个 Scala 版本各 9 条 → 27 条实为 13 个唯一问题）；**统计时要按 summary 去重**否则会高估
- `published` 可能是空值，要跳过

## 四、拉完怎么分流落卡

**绝不新建窄卡**（「xxx-2026-11-cve」这种名字过两周就是垃圾）。按语义归到已有类级卡：

| 洞的性质 | 落点 |
|---|---|
| AI/ML 基础设施、agent 框架 | `ai-security-gaarm` |
| 容器 / K8s 控制面 | `cloud-security-pentesting` |
| 模板 / 表达式引擎（SSTI、OGNL、EL） | `ssti-server-side-template-injection` |
| 中间件、守护进程、JVM/Ruby 运行时 | `infra-daemon-vuln-matrix` |
| JWT / OAuth / 认证协议 | `jwt-attacks` |

每个归到的卡写一份 `references/<eco>-<yyyy-mm>-<主题>.md`：

1. **首行写口径** —— 数据源、时间窗口、条数、为什么用这个窗口（如「30 天只有 2 条且 cvss=null，故放宽到 60 天」）
2. **带完整 PoC 的单独成节** —— 这是唯一有复用价值的部分，别埋在表格里
3. **只给 CVE 编号的批量列表** —— 给「指纹 + 打点 + 判据」一行，不展开
4. **末尾写复现口径** —— 下次怎么自己拉（命令 + 脚本路径）

SKILL.md 里只要一行指针指向 references，不要把批量清单塞进正文。

## 五、落盘后的验收

```bash
python3 /root/.hermes/arsenal/skill_find.py "<口语查询>"   # 命中首位才算挂上
```

检索不中时**只补 `triggers.json`**，不硬改 description。

> `triggers.json` 的结构是 `{卡名: "空格分隔的触发词串"}` —— **value 是字符串不是 list**。
> 写成 `{skill: ..., triggers: [...]}` 再 `.setdefault` 会炸 `AttributeError: 'str' object has no attribute 'setdefault'`。
> 补词的正规写法：
>
> ```python
> ADD = {"卡名": "词1 词2 词3"}
> for k, v in ADD.items():
>     old = d.get(k, "")
>     add = " ".join(t for t in v.split() if t not in old)
>     d[k] = (old + " " + add).strip()
> ```

补完必须重建索引（`python3 /root/.hermes/arsenal/arsenal_build.py`），然后跑口语查询验证 TOP1。

## 六、回报格式

每批交付必须含：**数据源 + 窗口 + 条数 + 与上一源的倍数对比 + 带完整 PoC 的条目数 + 已推 commit + 检索命中率**。
只说「拉了 N 条」会被追问「跟别的源比呢」。

## 附件

- `scripts/osv_ecosystem_scan.py` — OSV 全量镜像拉取 + 本地过滤（按 published / severity / 关键词），输出 `/tmp/osv_<eco>_filtered.json`，并打印 TOP 组件聚合

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `osv_ecosystem_scan.py` | OSV 全量镜像拉取 + 本地过滤。 |

```bash
cd /root/.hermes/skills/security/vuln-data-source-routing/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

# 三机合并后的去重 · 常驻瘦身 · 全库可达性实测（2026-11-17/18）

场景：Fleet 三台机器各写各的卡，合并后本机 2,480 → **3,028** 张。用户追问「吸收那么多卡 没有重复的？」「太多了会不会调用不到？」。这两问都不能凭描述相似度糊过去，必须跑硬判据。

## 一、重复：三级判据（顺序不能反）

### 第一级 — md5 完全相同（机械，无歧义）

```bash
cd ~/.hermes/skills && find . -name SKILL.md -exec md5sum {} + | sort | awk '{print $1}' | uniq -d | wc -l
```

实测 **160 组 / 382 文件 / 222 份多余**：

- `.archive/` 归档副本 **32 组** —— 正常设计，不动
- 启用目录之间 **128 组** —— 真重复（`security/himalaya` == `email/himalaya`，把卡搬进 `security/` 时没删原分类）
- 异名同内容（改名克隆）**0 组**
- 索引内同名 **0 条**（`arsenal_build.py` 按 `name` 去重）

**删前两条验证**（缺一条就可能删掉唯一副本）：

1. 删的不是索引 `path` 指向的那份（索引引用的必须活）
2. 待删目录内没有保留目录缺的独特文件 

```python
# 对每组：待删目录里的文件集合 − 保留目录里的文件集合 必须为空
```

128 个目录全部 0 独特文件 → 才删。备份 3.2MB tar 可回滚。结果 **3,028 → 2,900，索引 total 一个数都没动**（2,760 → 2,760）—— 这就是「删的全是未索引副本」的证明。

### 第二级 — 描述相似度（只能当候选，不能当结论）

23 对 / 14 簇 / 31 张进了候选，最像的：

```
0.90  java-audit-pipeline      <-> php-audit-pipeline
0.87  java-injection-audit     <-> php-injection-audit
0.88  admin-ip-allowlist-triage <-> ip-allowlist-gate-scope-triage
0.58  hunt-idor/hunt-misc/hunt-oauth/hunt-rce/hunt-xss（5 张一族）
```

**逐对看完正文后，真该合的 = 0 对。** Java 卡 8 个 `references`、PHP 卡 4 个，各自语言特有的 sink 清单 / 版本表；`admin-ip-allowlist-triage` 与 `ip-allowlist-gate-scope-triage` 描述 0.88、正文只有 0.11 —— 只是名字像。**只按描述相似度合并 = 破坏信息。**

### 第三级 — 短卡不是空壳

4 张 258–330B 的卡（`exploitgrid-poc-index` / `gitlab-ci-lint-regex-rce` / `openam-jato-deser-rce` / `windows-rdp-xfg-bypass-rce`）是**指针卡**：触发词 → 真 PoC 在哪个仓。删了断链，保留。

## 二、常驻瘦身：真正的病根不是检索

「太多调不到」的真实机理是**常驻提示词稀释注意力**。合并后 `enabled` 从 372 涨到 **986 张 / 76.5 KB**，整份塞系统提示。

筛选（2026-11-17 实测分布）：

```
零使用 568 张 / 用 1 次 98 / 2-4 次 150 / ≥5 次 170
卡龄 >7 天的零使用 426 张 → 停用（保留 142 张 ≤7 天新卡观察）
```

结果 **enabled 986 → 560，常驻 76.5 KB → 43.0 KB（−44%），索引 total 2,760 不变**。

### 停用 ≠ 删除，两条证据

1. 原地停用的 bundled 卡 `body_path` 回落到自己目录，检索仍命中
2. 停用后用真实问句复测，被停的卡照样 TOP1：
   ```
   "chunked multipart WAF upload"     -> chunked-multipart-waf-bypass    1784.7
   "non-GET business error gate"      -> api-method-gate-triage          1253.6
   "framework CVE sweep generation"   -> framework-public-cve-sweep-gate 1185.7
   ```

`skill_find.py` 显示 `[E]` 只是 bundled 卡无 `catalog` 字段的显示语义，不是索引错误。

## 三、改完 disabled 不用重启网关（源码级确认）

`agent/prompt_builder.py` 的缓存 key 含 disabled 列表：

```python
cache_key = (
    str(skills_dir), ..., _platform_hint,
    tuple(sorted(disabled)),          # ← 这里
    tuple(sorted(compact_categories or ())),
)
```

**disabled 一改，cache_key 变，下一轮 LLM 调用自动重建提示词。** 只有插件代码或 `plugins.enabled` 变化才需要重启网关。别再为了「让停用生效」去重启（会打断长跑作业）。

## 四、全库可达性实测（2,760 张逐张，不是抽样）

方法：拿每张卡 description 里最稀有的词当问句，跑 `skill_find.py`，看自己是否进 TOP1/3/10。

```
              张数    TOP1    TOP3    TOP10    MISS
enabled        560    500     535     554       6     (98.9% 进 TOP10)
disabled     2,200  1,873   2,084   2,175      25     (98.9% 进 TOP10)
─────────────────────────────────────────────────────────────
合计         2,760  2,373   2,619   2,729      31
                    85.98%  94.89%  98.88%
```

对比 2,146 张时代（TOP1 88.49 / TOP3 96.32 / TOP10 98.88 / MISS 24）：**TOP10 一模一样**，卡多了 27%，最顶那一档只掉 2.5 个点。

### MISS 31 张的归因（关键：不能当成「调不到」）

机械审计天生会把英文描述在换行/单词中间切碎，看原始 query：

```
admin-login-wall-triage   <= "blocked captcha waf"
admin-ga-gate-pentest     <= "gated totp login"
jndi-injection            <= "ker-controlled initialco attac"    ← 词被劈成两半
http-parameter-pollution  <= "disagre vers ser"
```

换成人话后逐条复测，全部命中同族卡：

```
"admin 登录要 Google Auth 验证码" -> google-auth-admin-gate  1235.5
"在 WordPress 插件里挖漏洞"       -> wordpress-pentest        1192.0
"盲打漏洞需要 OOB 回调"           -> oob-beacon-collector      829.5
```

**真孤儿卡 = 0。** 结论口径：报「TOP10 98.88% + MISS 名单 + 归因」，别报「全通」，也别把 MISS 当能力缺口。

## 五、多机同步：disabled 列表只能并集，不能覆盖

每台机器有自己的停用历史，直接推本机列表会**取消别人的停用**（那些卡会重新挤进对方的常驻提示）。

```python
# 远端：读自己的 config -> 与推送来的名单取并集 -> 写回
cfg = yaml.safe_load(open(CFG))
cur = set(cfg.setdefault('skills', {}).get('disabled') or [])
cfg['skills']['disabled'] = sorted(cur | set(new_names))
yaml.safe_dump(cfg, open(CFG, 'w'), allow_unicode=True, sort_keys=False)
```

同时删目录也要按**相对路径清单**逐个删（`dup_rel.txt` 128 条），不要用 `rsync --delete` —— 会连带删掉远端 bot 刚写的新卡。

三机对齐后的验收表：

```
              .155 本机     .31      .60
SKILL.md      2,900        2,900    2,900
索引 total    2,760        2,760    2,760
enabled       560          560      560
hook 注入块   7,397B       7,397B   7,397B
route 回归    12/12        12/12    12/12
```

## 六、脚本

- `scripts/dedup-cross-dir-copies.py` — 跨目录同名副本清理（先验 0 独特文件、自动备份）
- `scripts/skill-disable-stale.py` — 零使用且卡龄 >7 天停用（保留新卡观察期）

两个都在 TGSEC 仓 `scripts/` 下（commit `636d3494`）。

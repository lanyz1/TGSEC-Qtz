# nomi-sec/PoC-in-GitHub：一次拉全量 CVE→PoC 映射

2026-11-22 全库补 PoC 实战记录。适用场景：用户说「把所有 CVE 的 PoC 补齐 / 这些 CVE 的 poc 都拉下来」。

## 1. 源头

```bash
curl -sL -m 180 -o /root/nomi_readme.md \
  https://raw.githubusercontent.com/nomi-sec/PoC-in-GitHub/master/README.md
# 7,639,776 B / 1.8s / 33001 行 CVE 号
```

仓库本体 1.04GB（1999–2026 每年一个目录，每个 CVE 一个 json），**不用 clone**——README 已经把「CVE → 仓列表」全量摊开了。

上线前先看新鲜度：`curl -s https://api.github.com/repos/nomi-sec/PoC-in-GitHub | jq .pushed_at`（本次 2026-11-22T01:52Z，基本 T+0）。

## 2. 解析

```python
pat  = re.compile(r'^### (CVE-\d{4}-\d{4,}) \(([\d-]+)\)\s*$', re.M)
desc = re.search(r'<code>(.*?)</code>', body, re.S)          # NVD 描述（可能长达几 KB）
repos= re.findall(r'- \[([^\]]+)\]\((https://github\.com/[^)]+)\)', body)
```

11,444 个 CVE 全部至少 1 个仓。按年分布（可用于判断某年值不值得抓）：

```
2026 3041 · 2025 1560 · 2024 1394 · 2023 1150 · 2022 868 · 2021 792 · 2020 697
2019 519 · 2018 433 · 2017 284 · 2016 167 · 2015 130 · 2014 102 · 2013 64
```

一个 CVE 挂多个仓是常态（CVE-2026-87902 有 10 个），clone 时每 CVE 取前 2 个就够。

## 3. 差分（先算清缺口再动手）

```python
pockinds = {'poc-file','poc-card','poc-dir','local-poc','product-poc'}
# 库内 distinct CVE：只认 re.fullmatch(r'CVE-\d{4}-\d{4,}', cve)
# 「已有 PoC」口径：kind in pockinds 且 (path or dirpath) 非空
```

2026-11-22 实测：

| 指标 | 值 |
|---|---|
| 库内 distinct CVE | 3,557 |
| 已有 PoC 条目 | 1,200 |
| 缺口 | 2,357 |
| 缺口∩nomi | **356**（去重 1,915 仓）|
| 缺口−nomi | 2,001（真·无公开 PoC）|
| 库内 CVE 被 nomi 覆盖总数 | 1,241 |

按年缺口∩nomi：2026=172、2024=40、2025=38、2020=21、2021=20、2023=19，其余零星。

**exploitdb 别当第二源**：`/opt/exploitdb/files_exploits.csv`（不是 `/usr/share/exploitdb`）25,095 个 CVE，对 2001 条缺口只命中 8 条——快照是 2022 年的，新洞零覆盖。

## 4. 落地布局

```
/root/TGSEC-Qtzuu/domains/0day-exploits/
├── _auto-poc/<CVE>/<owner>__<repo>/      # git clone --depth 1
├── _auto-poc/<CVE>/README.md             # 描述 + 仓链接，喂索引 excerpt
└── poc-catalog/nomi-index/CVE-*.md       # 每个 CVE 一张索引卡（库内 3,557 + nomi 独有）
```

排序挑仓：`(0 if CVE 号 in 仓名 else 1, 0 if any(k in 仓名 for k in ('poc','exploit','rce','cve')) else 1, len(仓名))`。

实测产能：2.2s/仓、均值 ≈600KB；356 个 CVE（≈500 仓）≈ 20 分钟、600MB。`poc-catalog/nomi-index` 全量 11,444 张卡 = 55MB / 约 4KB 一张。

## 5. 索引与验收

```bash
python3 /root/.hermes/arsenal/vuln_build.py     # DROP 重建，7.9s，8415 → 22421 条
vuln_find "CVE-2017-5941" --top 2               # 期望：dir: .../_auto-poc/... + read: 行
vuln_find "CVE-2026-78287" --top 2
```

`poc-catalog/**/CVE-*.md` → `poc-file`；`_auto-poc/<CVE>/` → `poc-dir`（walk 只看 base name 是否含 CVE，所以子目录名不必带 CVE）。

## 6. 坑

- **`vuln_build.py` 全量重建**：手工往 `vuln.db` 插的行活不过下一次 build，持久化必须落文件层。
- **heredoc 里出现 `&`（集合求交 `a & b`）会被 terminal 工具的 backgrounding 检查拦掉**，直接 `exit_code=-1`。含 `&`、管道、多层引号的统计脚本一律先 write_file 再 `python3 xxx.py`（跟用户「复杂命令写脚本」铁则同源）。
- **后台起长任务**：`nohup python3 -u x.py > x.out 2>&1 & echo started; sleep 20` 拼成一条会被包装成 `syntax error near unexpected token 'echo'`。拆成：`cd /root; setsid nohup python3 -u x.py > /root/x.out 2>&1 < /dev/null &`（+ `sleep 2; echo launched`）。
- 进程存活核查走 `ps aux | grep x.py`，别信 `echo started`。
- 并发跑 clone/search 多进程没冲突，但**日志文件要分开**（或单 write append），否则 tail 交错难读。
- nomi 收录 ≠ 代码能跑：仓里常见「只有 README 声称 fully weaponized」。建卡可以，写「已可用」前必须读源码/跑 lab。

## 7. 剩余缺口怎么补

nomi 也没有的 2,001 条（1578 个是 2026 的 advisory 级 CVE）只能逐条 `search/repositories?q="CVE-xxx"`：

- 6.5s/条、10/min、2001 条 ≈ 3.5 小时；抽样命中率约 8%（24 条里 2 条）。
- 落 `jsonl`（`{cve,total,items[{repo,size,stars,desc,updated}]}`）+ 按 cve 断点续跑；`size` 字段顺手用于 clone 预过滤。
- 429/403 时读 `X-RateLimit-Reset` 睡到重置，不要盲重试。

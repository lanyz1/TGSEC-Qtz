---
name: proxied-dir-bruteforce
aliases: ["目录爆破挂代理跑", "扫目录IP被封了换出口", "用socks代理扫目录"]
description: "Use when dir brute force needs rotating SOCKS exits."
version: 1.0.0
tags: [pentest, dirbrute, socks, tor, recon, coverage]
---

# 代理池目录爆破（按出口 IP 限速时的工程做法）

目标按出口 IP 限速（登录 5 次/15min、扫描开始回 444/断连）时，单机 ffuf 会在两个方向上失真：
**并发被限速吃掉**，**连接失败被记成“没有这个路径”**。正确做法是自建扫描器：多出口轮转 + 连接错误重试 + 断点续扫 + 全量落 JSONL。

## When to Use

- 目标对同一出口 IP 限速/拉黑，需要多出口分摊
- 需要在 3 个以上端口、多份 SecLists 字典上跑同一套流程并交覆盖率
- 上一轮爆破的中断/超时需要能续跑，而不是从头再来

## 1. 先建判据，再开扫（决定后面全部结论）

**同一路径打两遍，看清 404 是谁答的：**

```bash
curl -sD- -o /dev/null http://T/zzq_random_123
# 头部出现 Set-Cookie: <框架 session> 而 body 是 nginx 默认 146B 404
#   => 404 由应用返回并伪装成 nginx 页：路径不存在 ≠ 目录不存在
```

判定表（PHP 前端控制器 / 全量 try_files 场景最典型）：

| 响应 | 含义 | 能不能当命中 |
|---|---|---|
| `301` → `/name/` | **真实目录**（try_files 命中目录后补斜杠） | 是，唯一可靠的目录 oracle |
| `301` 后 `/name/` 回 `403` | 目录存在、autoindex off | 是（但通常无内容） |
| `403` + 大 body（如 1200B 中文防火墙页） | WAF 规则拦截 | 否，路径存在性未知 |
| `404` | 无此路由/文件 | 否 |
| `000` / `444` | 出口断流、WAF 丢包 | 否，**必须复测**再定性 |
| `200` + 大 body | 可能是反爬挑战页（阿里云 ACW 的「提示」页 ~49KB） | 先看 `<title>`/body 关键词 |

## 2. 扫描器

`scripts/socks_dir_scan.py`（stdlib + requests/PySocks）——本次实战版本，特性：

- 每个 worker 绑定一个 SOCKS 出口（`--socks` 逗号列表，轮转），天然分摊限速
- 连接类异常重试 3 次（`--retries`），**避免把 000 写成 404**
- JSONL 逐条 flush，`--resume` 跳过已记录的非 0 状态词
- 非 404 的 body 落盘（`--savebody`），供后续人工判读
- 记录 status/size/ctype/location/title/body-md5，足以做 catch-all 去重

```bash
python3 scripts/socks_dir_scan.py --base http://T:8081 \
  -w /opt/wordlists/SecLists/Discovery/Web-Content/raft-small-directories.txt \
  --socks 127.0.0.1:9060,127.0.0.1:9061,127.0.0.1:9062 -c 9 -o out_8081.jsonl --savebody
```

吞吐参考：6 个 Tor 出口 + 每出口 4–6 线程 ≈ **8–15 rps**；common.txt(4.7k) 约 7 分钟，raft-small(20k) 约 25 分钟。按 `词数 ÷ rps` 先算 ETA 再决定值不值得跑。

## 3. 覆盖率与交付口径

- **按 (port, url) 去重**再报总数；原始行数会因字典重叠虚高
- 每个端口 × 每份字典单独报 `已完成/总数`，没跑完的写“partial N/M（原因）”，不要合并成一个漂亮的总数
- 命中清单里剔除 `000/444`，并在正文说明“观察到 N 个瞬时 444，复测回落 404”
- 结论三态：**有后台 / 无后台 / 未覆盖**；只有前两者能下，第三态必须写明还差哪些词

## Pitfalls

- **把 `-fs 146` 当万能过滤会同时滤掉真实 403**（nginx 403 与 404 常同为 146B）。按 status 分类，不要只按 size。
- **000 不是“不存在”**。多出口下 1%–25% 的流会断，先重试，再判断。
- **不要用 ffuf 的 `-x` 单代理跑长字典**：没有 resume，断一次全丢；也拿不到 body 做 catch-all 比对。
- **扫描中途被终止（收尾/超时）要立刻在交付里降级覆盖率**，不要沿用启动时写的“全量”。
- **反爬挑战页会以 200 + 大 body 混进结果**：先 grep title（如「提示」/`acw`/`captcha`），再决定是否算命中。
- 大字典按半切分并行（两个进程各 15k）能把长尾时间减半；用 `--resume` 共享同一个输出文件时注意两个进程不要写同一个 JSONL。

## Verification

- 判据可复现：同一未知路径两次请求，404 body 一致且带框架 cookie → 应用层 404
- 目录 oracle 可复现：`/storage` → 301，`/storage/` → 403，`/storage/log` → 404
- 覆盖率可复现：`wc -l out.jsonl` 对上字典词数（含 resume 去重后的差值）

---

## 脚本清单

本卡自带 1 个脚本（`scripts/` 目录），全部可 `-h` / `--help` 查看参数。

| 文件 | 用途 |
|---|---|
| `socks_dir_scan.py` | SOCKS-pool directory scanner. |

```bash
cd /root/.hermes/skills/security/proxied-dir-bruteforce/scripts
for f in *.py *.sh; do [ -e "$f" ] || continue; echo "=== $f"; head -3 "$f" | sed -n "/^#/p" | head -2; done
```

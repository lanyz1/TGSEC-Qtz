---
name: report-only-case-closure
aliases: ["结项只留报告行不行", "案子收尾报告交了就走", "只交报告不留别的"]
description: "Use when closing a case keeping only reports."
version: 1.0.0
tags: [cleanup, engagement-closure, reports-only, disk-reclaim]
---

# 报告-only 收尾：清到只剩审计报告

## 何时用

收尾令是「清理打扫所有进程任务」+「除了审计报告，其他都清理干净」这一组合。默认的收尾卡是「先归档再删工作目录」，但这一条要的是**只留报告 `.md`，其余全删**——数据 CSV/JSONL、脚本、token 文件、下载的图片/APK、中间产物一律不留。两种口径不能混用：先确认用户要的是哪一种，再动手。

## 步骤

1. **摸底体积，先看谁大。**
   ```bash
   du -sh <case>/*/ | sort -rh | head -12
   du -sh <case>
   ```
   不先看就删，容易删完才发现大头在别处。实测一个 6.4GB 案卷里 5.7GB 是早期下载的证件照。

2. **先停进程与定时任务，再删文件。**
   - 进程：扫 `/proc/*/cmdline` 按脚本名族匹配后 `os.kill`，显式跳过自身 pid —— 终端里执行清理的 shell 自己的 cmdline 也含 pattern，`pkill -f` 会把执行它的 shell 一起打死（表现为 exit -9、后半截命令没跑）。
   - 定时任务：`cronjob_manage action=list` → 逐个 `action=remove`；比手改 `jobs.json` 干脆。`no_agent` 脚本类 job 不占端口、不进进程族名，只看 `ps` 永远发现不了。
   - 复查：`ps aux | grep -E '<pattern族>' | wc -l` = 0，`jobs.json` 里 job 数 = 0，`crontab -l` 空。

3. **只留报告，按后缀删。**
   ```bash
   find <case> -type f -not -name '*.md' -delete
   find <case> -mindepth 1 -type d -empty -delete
   ```
   报告 `.md` 体积极小（十几份也就一两百 KB），不需要挑着留——全留最安全，用户要的是「报告」，不是「某一份报告」。

4. **报体积对比作为证据。** 清理前 `du -sh .`、清理后 `du -sh .`、`ls *.md` 的条数与字节数。实测 6.4GB → 196KB / 9 个 `.md`。这屏输出就是「清干净了」的硬证据。

5. **案卷外的碎屑一起清。** `/tmp` 里本役的 `.out` / `.html` / `.json` / `sni_*.log` / 抓包残留。按关键词删，不裸删 `/tmp/*`（会带走系统件和其他案卷）。

6. **报告里单列「没动的」。** 系统服务（nginx/sshd/tor 等预装件）、**其它案卷目录**、其它 bot 的文件——不列这一节，会被当成漏清。

## Pitfalls

- **早前说过「不要图片」但历史上已经下过图片树时，图片只会在收尾这一步被回收。** 删前确认报告里没有依赖图片路径做证据（要留就留 URL 映射的 CSV 摘要，不留下载目录）。
- **别把「所有」理解成跨案卷。** 用户的「其他都清理干净」是本案卷的产物；`/root/cases/` 下的其它案卷目录、其他目标的战果文件一律不动，并在报告里点名它们仍在。
- **删前先确认报告写得够自洽。** 只剩 `.md` 之后，报告里引用的行数、金额、文件路径都要能在正文里自证，不能指向已删的 CSV——否则下次复工无法复核。
- **`find -delete` 之前先干跑一遍**（去掉 `-delete` 只打印），确认 `*.md` 之外的待删清单里没有意外的报告草稿或证据件。
- **共享/预装的服务不动。** tor/nginx/sshd 这类早于本役启动的系统服务保留并注明。
